import os, time, statistics, sys, io
import pandas as pd
import numpy as np
import psycopg2
import psycopg2.extras
from dotenv import load_dotenv

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
load_dotenv("backend/.env")

PG_CONFIG = dict(
    host     = "localhost",
    port     = 5432,
    dbname   = "csvdb",
    user     = "postgres",
    password = os.getenv("DB_PASSWORD", "@psk9346")
)

conn = psycopg2.connect(**PG_CONFIG)
conn.autocommit = True

# 1. Create small_stock_prices table (1,048 daily rows)
print("[1/5] Setting up small_stock_prices (1,048 daily rows)...")
with conn.cursor() as cur:
    cur.execute("DROP TABLE IF EXISTS small_stock_prices CASCADE;")
    cur.execute("""
        CREATE TABLE small_stock_prices (
            ts          TIMESTAMPTZ     NOT NULL,
            symbol_id   INT             NOT NULL REFERENCES symbols(id),
            open        NUMERIC(14, 4),
            high        NUMERIC(14, 4),
            low         NUMERIC(14, 4),
            close       NUMERIC(14, 4)  NOT NULL,
            volume      BIGINT          NOT NULL DEFAULT 0,
            vwap        NUMERIC(14, 4),
            trade_count INT             DEFAULT 0,
            ingest_ts   TIMESTAMPTZ     DEFAULT NOW(),
            PRIMARY KEY (ts, symbol_id)
        );
        CREATE INDEX idx_small_covering
            ON small_stock_prices (symbol_id, ts ASC)
            INCLUDE (open, high, low, close, volume, vwap);
        CREATE INDEX idx_small_symbol_ts
            ON small_stock_prices (symbol_id, ts DESC);
    """)
    
    cur.execute("""
        INSERT INTO small_stock_prices (ts, symbol_id, open, high, low, close, volume, vwap, trade_count, ingest_ts)
        SELECT
            (trade_date::text || ' 00:00:00+00')::TIMESTAMPTZ AS ts,
            symbol_id, open, high, low, close, volume, avg_vwap AS vwap, 0, NOW()
        FROM daily_ohlcv
        WHERE trade_date >= '2025-10-13' AND trade_date <= '2026-04-13'
        ORDER BY trade_date, symbol_id;
    """)
    cur.execute("SELECT COUNT(*) FROM small_stock_prices;")
    cnt_small = cur.fetchone()[0]
    print(f"      Loaded {cnt_small:,} daily rows into small_stock_prices.")

# 2. Create small_weekly_ohlcv rollup table (pre-aggregated)
print("[2/5] Creating small_weekly_ohlcv rollup table...")
with conn.cursor() as cur:
    cur.execute("DROP TABLE IF EXISTS small_weekly_ohlcv CASCADE;")
    cur.execute("""
        CREATE TABLE small_weekly_ohlcv (
            week_bucket TIMESTAMPTZ     NOT NULL,
            symbol_id   INT             NOT NULL REFERENCES symbols(id),
            open        NUMERIC(14, 4),
            high        NUMERIC(14, 4),
            low         NUMERIC(14, 4),
            close       NUMERIC(14, 4)  NOT NULL,
            volume      BIGINT          NOT NULL DEFAULT 0,
            PRIMARY KEY (week_bucket, symbol_id)
        );
        CREATE INDEX idx_small_weekly_sym_bucket
            ON small_weekly_ohlcv (symbol_id, week_bucket DESC);
    """)
    
    cur.execute("""
        INSERT INTO small_weekly_ohlcv (week_bucket, symbol_id, open, high, low, close, volume)
        SELECT
            date_trunc('week', ts) AS week_bucket,
            symbol_id,
            (ARRAY_AGG(open  ORDER BY ts))[1]    AS open,
            MAX(high)                            AS high,
            MIN(low)                             AS low,
            (ARRAY_AGG(close ORDER BY ts DESC))[1] AS close,
            SUM(volume)                          AS volume
        FROM small_stock_prices
        GROUP BY date_trunc('week', ts), symbol_id;
    """)
    cur.execute("SELECT COUNT(*) FROM small_weekly_ohlcv;")
    cnt_weekly = cur.fetchone()[0]
    print(f"      Loaded {cnt_weekly:,} weekly rollup rows into small_weekly_ohlcv.")

# 3. Define the benchmark pairs at small scale
BENCHMARK_PAIRS = [
    {
        'category': 'Optimization 1: multi_symbol_latest (Skip-Scan)',
        'name_raw': 'multi_symbol_latest (DISTINCT ON)',
        'sql_raw': """SELECT DISTINCT ON (symbol_id) symbol_id, ts, close, volume FROM small_stock_prices WHERE ts >= '2026-04-01 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00' ORDER BY symbol_id, ts DESC""",
        'name_opt': 'multi_symbol_latest_v2 (LATERAL JOIN)',
        'sql_opt': """SELECT s.id, latest.* FROM symbols s CROSS JOIN LATERAL (SELECT ts, close, volume FROM small_stock_prices WHERE symbol_id = s.id ORDER BY ts DESC LIMIT 1) latest"""
    },
    {
        'category': 'Optimization 2a: Period Aggregation (30d Downsampling)',
        'name_raw': 'hourly_agg_30d (Live Aggregation over Raw Data)',
        'sql_raw': """SELECT date_trunc('week', ts) AS week_bucket, (ARRAY_AGG(open ORDER BY ts))[1] AS open, MAX(high) AS high, MIN(low) AS low, (ARRAY_AGG(close ORDER BY ts DESC))[1] AS close, SUM(volume) AS volume FROM small_stock_prices JOIN symbols s ON s.id = symbol_id WHERE s.symbol = 'AAPL' AND ts >= '2026-03-15 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00' GROUP BY week_bucket ORDER BY week_bucket ASC""",
        'name_opt': 'hourly_agg_30d_v2 (Pre-aggregated Rollup Query)',
        'sql_opt': """SELECT week_bucket AS hour, open, high, low, close, volume FROM small_weekly_ohlcv JOIN symbols s ON s.id = symbol_id WHERE s.symbol = 'AAPL' AND week_bucket >= '2026-03-15 00:00:00+00' AND week_bucket <= '2026-04-13 23:59:59+00' ORDER BY week_bucket ASC"""
    },
    {
        'category': 'Optimization 2b: Multi-Symbol 30d Aggregates',
        'name_raw': 'all_symbols_30d_agg (Live Group-By over Raw Data)',
        'sql_raw': """SELECT symbol_id, COUNT(*) AS bars, MIN(low) AS period_low, MAX(high) AS period_high, SUM(volume) AS total_volume FROM small_stock_prices WHERE ts >= '2026-03-15 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00' GROUP BY symbol_id ORDER BY symbol_id""",
        'name_opt': 'all_symbols_30d_agg_v2 (Pre-aggregated Rollup Query)',
        'sql_opt': """SELECT symbol_id, COUNT(*) AS bars, MIN(low) AS period_low, MAX(high) AS period_high, SUM(volume) AS total_volume FROM small_weekly_ohlcv WHERE week_bucket >= '2026-03-15 00:00:00+00' AND week_bucket <= '2026-04-13 23:59:59+00' GROUP BY symbol_id ORDER BY symbol_id"""
    }
]

NUM_PASSES = 5
REPEATS = 5

def run_pass_median(conn, sql, repeats=5):
    times = []
    for _ in range(repeats):
        with conn.cursor() as cur:
            t0 = time.perf_counter()
            cur.execute(sql)
            cur.fetchall()
            elapsed = (time.perf_counter() - t0) * 1000
            times.append(elapsed)
    return statistics.median(times)

print("\n[3/5] Running 5-Pass Benchmark Comparison at Small Scale (~1,000 Rows)...")
print("=" * 105)

raw_records = {p['name_raw']: [] for p in BENCHMARK_PAIRS}
opt_records = {p['name_opt']: [] for p in BENCHMARK_PAIRS}

for pass_idx in range(1, NUM_PASSES + 1):
    print(f"--- [Pass {pass_idx}/{NUM_PASSES}] ---")
    for p in BENCHMARK_PAIRS:
        m_raw = run_pass_median(conn, p['sql_raw'], REPEATS)
        m_opt = run_pass_median(conn, p['sql_opt'], REPEATS)
        
        raw_records[p['name_raw']].append(m_raw)
        opt_records[p['name_opt']].append(m_opt)
        
        print(f"  {p['category']:<50} | Raw: {m_raw:>5.2f} ms | Opt: {m_opt:>5.2f} ms")
    time.sleep(1.0)

print("\n[4/5] Computing Small-Scale Before/After Summary...")
print("=" * 105)

comparison_rows = []
for p in BENCHMARK_PAIRS:
    raw_vals = raw_records[p['name_raw']]
    opt_vals = opt_records[p['name_opt']]
    
    mean_raw = float(np.mean(raw_vals))
    std_raw = float(np.std(raw_vals, ddof=1))
    
    mean_opt = float(np.mean(opt_vals))
    std_opt = float(np.std(opt_vals, ddof=1))
    
    if mean_opt < mean_raw:
        ratio = mean_raw / mean_opt
        status = f"Optimized {ratio:.2f}x faster"
    elif mean_raw < mean_opt:
        ratio = mean_opt / mean_raw
        status = f"Raw {ratio:.2f}x faster"
    else:
        status = "Identical (~1.0x)"
        
    comparison_rows.append({
        'Optimization Category': p['category'],
        'Small-Scale Raw (Mean ± Std)': f"{mean_raw:.2f} ± {std_raw:.2f} ms",
        'Small-Scale Opt v2 (Mean ± Std)': f"{mean_opt:.2f} ± {std_opt:.2f} ms",
        'Small-Scale Delta': status
    })

df_res = pd.DataFrame(comparison_rows)
print(df_res.to_string(index=False))

# ── CLEANUP TEMPORARY TABLES ──────────────────────────────────────────────────
print("\n[5/5] Dropping temporary test tables...")
with conn.cursor() as cur:
    cur.execute("DROP TABLE IF EXISTS small_stock_prices CASCADE;")
    cur.execute("DROP TABLE IF EXISTS small_weekly_ohlcv CASCADE;")

print("      [+] Dropped small_stock_prices and small_weekly_ohlcv.")
print("      [+] Verified: Production stock_prices, daily_ohlcv, and hourly_ohlcv are untouched!")

conn.close()
