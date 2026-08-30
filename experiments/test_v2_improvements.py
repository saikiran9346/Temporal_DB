import os, time, statistics
import pandas as pd
import psycopg2
from dotenv import load_dotenv

load_dotenv("backend/.env")

PG_CONFIG = dict(
    host     = "localhost",
    port     = 5432,
    dbname   = "csvdb",
    user     = "postgres",
    password = os.getenv("DB_PASSWORD", "@psk9346")
)

conn = psycopg2.connect(**PG_CONFIG)
conn.autocommit = False

REPEATS = 5

def run_query_timed(conn, sql, repeats=5):
    times = []
    rows_n = 0
    for _ in range(repeats):
        with conn.cursor() as cur:
            t0 = time.perf_counter()
            cur.execute(sql)
            rows = cur.fetchall()
            elapsed = (time.perf_counter() - t0) * 1000
            times.append(elapsed)
            rows_n = len(rows)
    return statistics.median(times), rows_n

def run_explain_analyze(conn, sql):
    with conn.cursor() as cur:
        cur.execute(f"EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT) {sql}")
        plan_text = '\n'.join(row[0] for row in cur.fetchall())
    plan_ms = exec_ms = None
    for line in plan_text.splitlines():
        if 'Planning Time:' in line:
            plan_ms = float(line.split(':')[1].strip().split()[0])
        if 'Execution Time:' in line:
            exec_ms = float(line.split(':')[1].strip().split()[0])
    return plan_ms, exec_ms, plan_text

INSERT_BENCH = """
    INSERT INTO query_benchmark
        (query_name, db_type, symbol, rows_returned,
         exec_ms, plan_ms, exec_only_ms, notes)
    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
"""

print("[1/4] Checking existing baseline benchmarks in query_benchmark...")
with conn.cursor() as cur:
    cur.execute("SELECT id, query_name, db_type, exec_ms, rows_returned FROM query_benchmark ORDER BY id ASC")
    baseline_rows = cur.fetchall()
df_baseline = pd.DataFrame(baseline_rows, columns=['id', 'query_name', 'db_type', 'exec_ms', 'rows_returned'])
print(f"      Preserved {len(df_baseline)} baseline rows.")

# ── IMPROVEMENT 1: LATERAL JOIN for multi_symbol_latest ─────────────────────────
print("\n[2/4] Testing Improvement 1: LATERAL JOIN for multi_symbol_latest...")
LATERAL_SQL = """
    SELECT s.id, latest.*
    FROM symbols s
    CROSS JOIN LATERAL (
        SELECT ts, close, volume
        FROM stock_prices
        WHERE symbol_id = s.id
        ORDER BY ts DESC
        LIMIT 1
    ) latest;
"""

med_lateral, rows_lateral = run_query_timed(conn, LATERAL_SQL, REPEATS)
plan_lateral, exec_lateral, _ = run_explain_analyze(conn, LATERAL_SQL)

with conn.cursor() as cur:
    cur.execute(INSERT_BENCH, (
        'multi_symbol_latest_v2',
        'our_db_v2',
        None,
        rows_lateral,
        round(med_lateral, 3),
        round(plan_lateral, 3),
        round(exec_lateral, 3),
        'LATERAL JOIN index-skip scan'
    ))
conn.commit()

print(f"      • multi_symbol_latest_v2 (LATERAL JOIN): {med_lateral:.3f} ms ({rows_lateral} rows)")
print(f"        (Plan: {plan_lateral:.3f} ms, Exec: {exec_lateral:.3f} ms)")

# ── IMPROVEMENT 2: hourly_ohlcv pre-aggregated rollup table ──────────────────────
print("\n[3/4] Testing Improvement 2: Creating and populating hourly_ohlcv table...")
with conn.cursor() as cur:
    cur.execute("""
        CREATE TABLE IF NOT EXISTS hourly_ohlcv (
            hour_bucket TIMESTAMPTZ NOT NULL,
            symbol_id   INT NOT NULL REFERENCES symbols(id),
            open        NUMERIC(14, 4),
            high        NUMERIC(14, 4),
            low         NUMERIC(14, 4),
            close       NUMERIC(14, 4)  NOT NULL,
            volume      BIGINT          NOT NULL DEFAULT 0,
            PRIMARY KEY (hour_bucket, symbol_id)
        );
        CREATE INDEX IF NOT EXISTS idx_hourly_symbol_hour
            ON hourly_ohlcv (symbol_id, hour_bucket DESC);
    """)
    
    # Check if table already populated
    cur.execute("SELECT COUNT(*) FROM hourly_ohlcv")
    cnt = cur.fetchone()[0]
    if cnt == 0:
        print("      Populating hourly_ohlcv from stock_prices (one-time aggregation)...")
        t0 = time.time()
        cur.execute("""
            INSERT INTO hourly_ohlcv (hour_bucket, symbol_id, open, high, low, close, volume)
            SELECT
                date_trunc('hour', ts) AS hour_bucket,
                symbol_id,
                (ARRAY_AGG(open  ORDER BY ts))[1]    AS open,
                MAX(high)                            AS high,
                MIN(low)                             AS low,
                (ARRAY_AGG(close ORDER BY ts DESC))[1] AS close,
                SUM(volume)                          AS volume
            FROM stock_prices
            GROUP BY date_trunc('hour', ts), symbol_id
            ON CONFLICT (hour_bucket, symbol_id) DO NOTHING;
        """)
        conn.commit()
        print(f"      Populated hourly_ohlcv in {time.time()-t0:.2f}s")
    else:
        print(f"      hourly_ohlcv already has {cnt:,} rows.")

with conn.cursor() as cur:
    cur.execute("SELECT COUNT(*), MIN(hour_bucket), MAX(hour_bucket) FROM hourly_ohlcv")
    h_cnt, h_min, h_max = cur.fetchone()
    print(f"      • hourly_ohlcv stats: {h_cnt:,} rows from {h_min} to {h_max}")

# Benchmark 2a: hourly_agg_30d_v2
HOURLY_30D_V2_SQL = """
    SELECT hour_bucket AS hour, open, high, low, close, volume
    FROM hourly_ohlcv
    JOIN symbols s ON s.id = symbol_id
    WHERE s.symbol = 'AAPL'
      AND hour_bucket >= '2026-03-15 00:00:00+00' AND hour_bucket <= '2026-04-13 23:59:59+00'
    ORDER BY hour_bucket ASC;
"""
med_h30, rows_h30 = run_query_timed(conn, HOURLY_30D_V2_SQL, REPEATS)
plan_h30, exec_h30, _ = run_explain_analyze(conn, HOURLY_30D_V2_SQL)

with conn.cursor() as cur:
    cur.execute(INSERT_BENCH, (
        'hourly_agg_30d_v2',
        'our_db_v2',
        'AAPL',
        rows_h30,
        round(med_h30, 3),
        round(plan_h30, 3),
        round(exec_h30, 3),
        'Query against hourly_ohlcv rollup table'
    ))
conn.commit()
print(f"      • hourly_agg_30d_v2: {med_h30:.3f} ms ({rows_h30} rows)")

# Benchmark 2b: all_symbols_30d_agg_v2
ALL_SYM_30D_V2_SQL = """
    SELECT symbol_id,
           COUNT(*)         AS bars,
           MIN(low)         AS period_low,
           MAX(high)        AS period_high,
           SUM(volume)      AS total_volume
    FROM hourly_ohlcv
    WHERE hour_bucket >= '2026-03-15 00:00:00+00' AND hour_bucket <= '2026-04-13 23:59:59+00'
    GROUP BY symbol_id
    ORDER BY symbol_id;
"""
med_all30, rows_all30 = run_query_timed(conn, ALL_SYM_30D_V2_SQL, REPEATS)
plan_all30, exec_all30, _ = run_explain_analyze(conn, ALL_SYM_30D_V2_SQL)

with conn.cursor() as cur:
    cur.execute(INSERT_BENCH, (
        'all_symbols_30d_agg_v2',
        'our_db_v2',
        None,
        rows_all30,
        round(med_all30, 3),
        round(plan_all30, 3),
        round(exec_all30, 3),
        'Query against hourly_ohlcv rollup table'
    ))
conn.commit()
print(f"      • all_symbols_30d_agg_v2: {med_all30:.3f} ms ({rows_all30} rows)")

# ── COMPREHENSIVE SUMMARY & COMPARISON ─────────────────────────────────────────
print("\n[4/4] Generating Final Comparison Report...")
print("=" * 95)

# TimescaleDB benchmark reference numbers from our previous direct benchmark run on port 5433
# multi_symbol_latest: 0.86 ms
# hourly_agg_30d: 8.78 ms
# all_symbols_30d_agg: 15.96 ms

comparison_data = [
    {
        'Query Improvement': 'multi_symbol_latest (LATERAL JOIN)',
        'Original our_db': '3.56 ms',
        'New our_db_v2': f'{med_lateral:.2f} ms',
        'TimescaleDB': '0.86 ms',
        'Speedup vs Original': f"{3.56 / med_lateral:.2f}x faster",
        'Speedup vs TimescaleDB': f"{0.86 / med_lateral:.2f}x" if med_lateral < 0.86 else f"{med_lateral / 0.86:.2f}x slower",
        'Winner': f"our_db_v2 ({med_lateral:.2f} ms vs {0.86} ms)" if med_lateral < 0.86 else f"TimescaleDB ({0.86} ms vs {med_lateral:.2f} ms)"
    },
    {
        'Query Improvement': 'hourly_agg_30d (hourly_ohlcv table)',
        'Original our_db': '14.81 ms',
        'New our_db_v2': f'{med_h30:.2f} ms',
        'TimescaleDB': '8.78 ms',
        'Speedup vs Original': f"{14.81 / med_h30:.2f}x faster",
        'Speedup vs TimescaleDB': f"{8.78 / med_h30:.2f}x faster" if med_h30 < 8.78 else f"{med_h30 / 8.78:.2f}x slower",
        'Winner': f"our_db_v2 ({med_h30:.2f} ms vs {8.78} ms)" if med_h30 < 8.78 else f"TimescaleDB ({8.78} ms vs {med_h30:.2f} ms)"
    },
    {
        'Query Improvement': 'all_symbols_30d_agg (hourly_ohlcv table)',
        'Original our_db': '51.22 ms',
        'New our_db_v2': f'{med_all30:.2f} ms',
        'TimescaleDB': '15.96 ms',
        'Speedup vs Original': f"{51.22 / med_all30:.2f}x faster",
        'Speedup vs TimescaleDB': f"{15.96 / med_all30:.2f}x faster" if med_all30 < 15.96 else f"{med_all30 / 15.96:.2f}x slower",
        'Winner': f"our_db_v2 ({med_all30:.2f} ms vs {15.96} ms)" if med_all30 < 15.96 else f"TimescaleDB ({15.96} ms vs {med_all30:.2f} ms)"
    }
]

df_comp = pd.DataFrame(comparison_data)
print(df_comp.to_string(index=False))

print("\n" + "=" * 95)
print("ALL ROWS IN query_benchmark TABLE (Port 5432):")
with conn.cursor() as cur:
    cur.execute("SELECT id, query_name, db_type, symbol, rows_returned, exec_ms, plan_ms, exec_only_ms, notes FROM query_benchmark ORDER BY id ASC")
    all_b_rows = cur.fetchall()

df_all = pd.DataFrame(all_b_rows, columns=['id', 'query_name', 'db_type', 'symbol', 'rows_returned', 'exec_ms', 'plan_ms', 'exec_only_ms', 'notes'])
print(df_all.to_string(index=False))

conn.close()
