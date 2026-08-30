import os, time, statistics
import pandas as pd
import psycopg2
from dotenv import load_dotenv

load_dotenv("backend/.env")

DB_CONFIG = dict(
    host     = os.getenv("DB_HOST", "localhost"),
    port     = int(os.getenv("DB_PORT", 5432)),
    dbname   = os.getenv("DB_NAME", "csvdb"),
    user     = os.getenv("DB_USER", "postgres"),
    password = os.getenv("DB_PASSWORD", "@psk9346")
)

conn = psycopg2.connect(**DB_CONFIG)
conn.autocommit = False

# Check if TimescaleDB extension is available
with conn.cursor() as cur:
    cur.execute("SELECT extname FROM pg_extension WHERE extname = 'timescaledb'")
    HAS_TIMESCALEDB = cur.fetchone() is not None

# The 7 Benchmark queries from csv_ingester_benchmark.ipynb
BENCHMARK_QUERIES = [
    (
        'range_scan_1d',
        """SELECT ts, open, high, low, close, volume
           FROM {table}
           JOIN symbols s ON s.id = symbol_id
           WHERE s.symbol = 'AAPL'
             AND ts >= NOW() - INTERVAL '1 day'
           ORDER BY ts ASC""",
        {'symbol': 'AAPL', 'days': 1}
    ),
    (
        'range_scan_7d',
        """SELECT ts, open, high, low, close, volume
           FROM {table}
           JOIN symbols s ON s.id = symbol_id
           WHERE s.symbol = 'AAPL'
             AND ts >= NOW() - INTERVAL '7 days'
           ORDER BY ts ASC""",
        {'symbol': 'AAPL', 'days': 7}
    ),
    (
        'range_scan_30d',
        """SELECT ts, open, high, low, close, volume
           FROM {table}
           JOIN symbols s ON s.id = symbol_id
           WHERE s.symbol = 'AAPL'
             AND ts >= NOW() - INTERVAL '30 days'
           ORDER BY ts ASC""",
        {'symbol': 'AAPL', 'days': 30}
    ),
    (
        'hourly_agg_30d',
        """SELECT
               date_trunc('hour', ts) AS hour,
               (ARRAY_AGG(open  ORDER BY ts))[1]    AS open,
               MAX(high)                            AS high,
               MIN(low)                             AS low,
               (ARRAY_AGG(close ORDER BY ts DESC))[1] AS close,
               SUM(volume)                          AS volume
           FROM {table}
           JOIN symbols s ON s.id = symbol_id
           WHERE s.symbol = 'AAPL'
             AND ts >= NOW() - INTERVAL '30 days'
           GROUP BY hour
           ORDER BY hour ASC""",
        {'symbol': 'AAPL', 'days': 30}
    ),
    (
        'multi_symbol_latest',
        """SELECT DISTINCT ON (symbol_id)
               symbol_id, ts, close, volume
           FROM {table}
           ORDER BY symbol_id, ts DESC""",
        {}
    ),
    (
        'all_symbols_30d_agg',
        """SELECT
               symbol_id,
               COUNT(*)         AS bars,
               MIN(low)         AS period_low,
               MAX(high)        AS period_high,
               SUM(volume)      AS total_volume
           FROM {table}
           WHERE ts >= NOW() - INTERVAL '30 days'
           GROUP BY symbol_id
           ORDER BY symbol_id""",
        {}
    ),
    (
        'rolling_vwap_window',
        """SELECT ts,
               symbol_id,
               close,
               AVG(close) OVER (
                   PARTITION BY symbol_id
                   ORDER BY ts
                   ROWS BETWEEN 59 PRECEDING AND CURRENT ROW
               ) AS rolling_1h_avg
           FROM {table}
           JOIN symbols s ON s.id = symbol_id
           WHERE s.symbol = 'NVDA'
             AND ts >= NOW() - INTERVAL '7 days'
           ORDER BY ts ASC""",
        {'symbol': 'NVDA', 'days': 7}
    ),
]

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

print(f"Running {len(BENCHMARK_QUERIES)} queries x {REPEATS} repeats")
print(f"TimescaleDB available: {HAS_TIMESCALEDB}")
print("=" * 70)

results = []
tables = [('our_db', 'stock_prices')]
if HAS_TIMESCALEDB:
    tables.append(('timescaledb', 'stock_prices_tsdb'))

for db_label, table_name in tables:
    print(f"\n-- {db_label} ({table_name}) --")
    for qname, sql_tmpl, params in BENCHMARK_QUERIES:
        sql = sql_tmpl.format(table=table_name)
        median_ms, n_rows = run_query_timed(conn, sql, REPEATS)
        plan_ms, exec_ms, _ = run_explain_analyze(conn, sql)
        symbol = params.get('symbol', None)

        print(f"  {qname:<25} | Wall: {median_ms:>6.2f} ms | Plan: {plan_ms:>5.2f} ms | Exec: {exec_ms:>5.2f} ms | Rows: {n_rows:>5}")

        with conn.cursor() as cur:
            cur.execute(INSERT_BENCH, (
                qname, db_label, symbol, n_rows,
                round(median_ms, 3),
                round(plan_ms, 3) if plan_ms else None,
                round(exec_ms, 3) if exec_ms else None,
                f"median of {REPEATS} runs"
            ))
        conn.commit()

        results.append({
            'Query': qname,
            'DB Type': db_label,
            'Wall ms': round(median_ms, 2),
            'Plan ms': plan_ms,
            'Exec ms': exec_ms,
            'Rows': n_rows
        })

print("\n" + "=" * 70)
print("BENCHMARK SUMMARY TABLE:")
df_res = pd.DataFrame(results)
print(df_res.to_string(index=False))

conn.close()
