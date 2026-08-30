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

TSDB_CONFIG = dict(
    host     = "localhost",
    port     = 5433,
    dbname   = "csvdb",
    user     = "postgres",
    password = os.getenv("DB_PASSWORD", "@psk9346")
)

conn_pg = psycopg2.connect(**PG_CONFIG)
conn_pg.autocommit = True

conn_tsdb = psycopg2.connect(**TSDB_CONFIG)
conn_tsdb.autocommit = True

print("[1/5] Creating and populating small_stock_prices (~1,000 daily rows) on port 5432...")
with conn_pg.cursor() as cur:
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
    
    # Populate 6 months of daily data (2025-10-13 to 2026-04-13) from daily_ohlcv
    cur.execute("""
        INSERT INTO small_stock_prices (ts, symbol_id, open, high, low, close, volume, vwap, trade_count, ingest_ts)
        SELECT
            (trade_date::text || ' 00:00:00+00')::TIMESTAMPTZ AS ts,
            symbol_id, open, high, low, close, volume, avg_vwap AS vwap, 0, NOW()
        FROM daily_ohlcv
        WHERE trade_date >= '2025-10-13' AND trade_date <= '2026-04-13'
        ORDER BY trade_date, symbol_id;
    """)
    
    cur.execute("SELECT COUNT(*), MIN(ts), MAX(ts) FROM small_stock_prices;")
    cnt_pg, min_pg, max_pg = cur.fetchone()
    print(f"      • small_stock_prices: {cnt_pg:,} daily rows from {min_pg} to {max_pg}")

print("\n[2/5] Creating small_stock_prices_tsdb hypertable on TimescaleDB (port 5433)...")
with conn_tsdb.cursor() as cur:
    cur.execute("DROP TABLE IF EXISTS small_stock_prices_tsdb CASCADE;")
    cur.execute("""
        CREATE TABLE small_stock_prices_tsdb (
            ts          TIMESTAMPTZ     NOT NULL,
            symbol_id   INT             NOT NULL REFERENCES symbols(id),
            open        NUMERIC(14, 4),
            high        NUMERIC(14, 4),
            low         NUMERIC(14, 4),
            close       NUMERIC(14, 4)  NOT NULL,
            volume      BIGINT          NOT NULL DEFAULT 0,
            vwap        NUMERIC(14, 4),
            trade_count INT             DEFAULT 0,
            ingest_ts   TIMESTAMPTZ     DEFAULT NOW()
        );
        SELECT create_hypertable(
            'small_stock_prices_tsdb',
            'ts',
            chunk_time_interval => INTERVAL '1 month',
            if_not_exists => TRUE
        );
        CREATE INDEX idx_tsdb_small_symbol_ts
            ON small_stock_prices_tsdb (symbol_id, ts DESC);
    """)

# Migrate data from port 5432 small_stock_prices -> port 5433 small_stock_prices_tsdb
with conn_pg.cursor() as cur_pg, conn_tsdb.cursor() as cur_ts:
    cur_pg.execute("SELECT ts, symbol_id, open, high, low, close, volume, vwap, trade_count, ingest_ts FROM small_stock_prices;")
    small_rows = cur_pg.fetchall()
    psycopg2.extras.execute_values(
        cur_ts,
        "INSERT INTO small_stock_prices_tsdb (ts, symbol_id, open, high, low, close, volume, vwap, trade_count, ingest_ts) VALUES %s",
        small_rows
    )
    cur_ts.execute("SELECT COUNT(*) FROM small_stock_prices_tsdb;")
    cnt_ts = cur_ts.fetchone()[0]
    print(f"      • small_stock_prices_tsdb: {cnt_ts:,} rows loaded into hypertable.")

# ── BENCHMARK QUERIES ADAPTED FOR DAILY GRANULARITY ────────────────────────────
SMALL_QUERIES = [
    {
        'name': 'range_scan_1d',
        'symbol': 'AAPL',
        'sql_pg': """SELECT ts, open, high, low, close, volume FROM small_stock_prices JOIN symbols s ON s.id = symbol_id WHERE s.symbol = 'AAPL' AND ts >= '2026-04-13 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00' ORDER BY ts ASC""",
        'sql_ts': """SELECT ts, open, high, low, close, volume FROM small_stock_prices_tsdb JOIN symbols s ON s.id = symbol_id WHERE s.symbol = 'AAPL' AND ts >= '2026-04-13 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00' ORDER BY ts ASC"""
    },
    {
        'name': 'range_scan_7d',
        'symbol': 'AAPL',
        'sql_pg': """SELECT ts, open, high, low, close, volume FROM small_stock_prices JOIN symbols s ON s.id = symbol_id WHERE s.symbol = 'AAPL' AND ts >= '2026-04-07 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00' ORDER BY ts ASC""",
        'sql_ts': """SELECT ts, open, high, low, close, volume FROM small_stock_prices_tsdb JOIN symbols s ON s.id = symbol_id WHERE s.symbol = 'AAPL' AND ts >= '2026-04-07 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00' ORDER BY ts ASC"""
    },
    {
        'name': 'range_scan_30d',
        'symbol': 'AAPL',
        'sql_pg': """SELECT ts, open, high, low, close, volume FROM small_stock_prices JOIN symbols s ON s.id = symbol_id WHERE s.symbol = 'AAPL' AND ts >= '2026-03-15 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00' ORDER BY ts ASC""",
        'sql_ts': """SELECT ts, open, high, low, close, volume FROM small_stock_prices_tsdb JOIN symbols s ON s.id = symbol_id WHERE s.symbol = 'AAPL' AND ts >= '2026-03-15 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00' ORDER BY ts ASC"""
    },
    {
        'name': 'hourly_agg_30d',
        'symbol': 'AAPL',
        'sql_pg': """SELECT date_trunc('week', ts) AS week_bucket, (ARRAY_AGG(open ORDER BY ts))[1] AS open, MAX(high) AS high, MIN(low) AS low, (ARRAY_AGG(close ORDER BY ts DESC))[1] AS close, SUM(volume) AS volume FROM small_stock_prices JOIN symbols s ON s.id = symbol_id WHERE s.symbol = 'AAPL' AND ts >= '2026-03-15 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00' GROUP BY week_bucket ORDER BY week_bucket ASC""",
        'sql_ts': """SELECT date_trunc('week', ts) AS week_bucket, (ARRAY_AGG(open ORDER BY ts))[1] AS open, MAX(high) AS high, MIN(low) AS low, (ARRAY_AGG(close ORDER BY ts DESC))[1] AS close, SUM(volume) AS volume FROM small_stock_prices_tsdb JOIN symbols s ON s.id = symbol_id WHERE s.symbol = 'AAPL' AND ts >= '2026-03-15 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00' GROUP BY week_bucket ORDER BY week_bucket ASC"""
    },
    {
        'name': 'multi_symbol_latest',
        'symbol': 'ALL',
        'sql_pg': """SELECT DISTINCT ON (symbol_id) symbol_id, ts, close, volume FROM small_stock_prices WHERE ts >= '2026-04-01 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00' ORDER BY symbol_id, ts DESC""",
        'sql_ts': """SELECT DISTINCT ON (symbol_id) symbol_id, ts, close, volume FROM small_stock_prices_tsdb WHERE ts >= '2026-04-01 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00' ORDER BY symbol_id, ts DESC"""
    },
    {
        'name': 'all_symbols_30d_agg',
        'symbol': 'ALL',
        'sql_pg': """SELECT symbol_id, COUNT(*) AS bars, MIN(low) AS period_low, MAX(high) AS period_high, SUM(volume) AS total_volume FROM small_stock_prices WHERE ts >= '2026-03-15 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00' GROUP BY symbol_id ORDER BY symbol_id""",
        'sql_ts': """SELECT symbol_id, COUNT(*) AS bars, MIN(low) AS period_low, MAX(high) AS period_high, SUM(volume) AS total_volume FROM small_stock_prices_tsdb WHERE ts >= '2026-03-15 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00' GROUP BY symbol_id ORDER BY symbol_id"""
    },
    {
        'name': 'rolling_vwap_window',
        'symbol': 'NVDA',
        'sql_pg': """SELECT ts, symbol_id, close, AVG(close) OVER (PARTITION BY symbol_id ORDER BY ts ROWS BETWEEN 4 PRECEDING AND CURRENT ROW) AS rolling_5d_avg FROM small_stock_prices JOIN symbols s ON s.id = symbol_id WHERE s.symbol = 'NVDA' AND ts >= '2026-03-15 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00' ORDER BY ts ASC""",
        'sql_ts': """SELECT ts, symbol_id, close, AVG(close) OVER (PARTITION BY symbol_id ORDER BY ts ROWS BETWEEN 4 PRECEDING AND CURRENT ROW) AS rolling_5d_avg FROM small_stock_prices_tsdb JOIN symbols s ON s.id = symbol_id WHERE s.symbol = 'NVDA' AND ts >= '2026-03-15 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00' ORDER BY ts ASC"""
    },
]

NUM_PASSES = 5
REPEATS_PER_PASS = 5

def run_pass_median(conn, sql, repeats=5):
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

print(f"\n[3/5] Executing 5-Pass Benchmark on Small-Scale Dataset ({cnt_pg:,} rows)...")
print("=" * 95)

records_pg = {q['name']: [] for q in SMALL_QUERIES}
records_ts = {q['name']: [] for q in SMALL_QUERIES}
rows_map = {}

for pass_idx in range(1, NUM_PASSES + 1):
    print(f"--- [Pass {pass_idx}/{NUM_PASSES}] ---")
    for q in SMALL_QUERIES:
        qname = q['name']
        
        # PostgreSQL
        med_pg, r_pg = run_pass_median(conn_pg, q['sql_pg'], REPEATS_PER_PASS)
        records_pg[qname].append(med_pg)
        rows_map[qname] = r_pg
        
        # TimescaleDB
        med_ts, r_ts = run_pass_median(conn_tsdb, q['sql_ts'], REPEATS_PER_PASS)
        records_ts[qname].append(med_ts)
        
        print(f"  {qname:<22} | small_stock_prices: {med_pg:>5.2f} ms | small_tsdb: {med_ts:>5.2f} ms")
    time.sleep(1.0)

# Statistical computation
small_results = []
for q in SMALL_QUERIES:
    qname = q['name']
    vals_pg = records_pg[qname]
    vals_ts = records_ts[qname]
    
    m_pg = float(np.mean(vals_pg))
    s_pg = float(np.std(vals_pg, ddof=1))
    
    m_ts = float(np.mean(vals_ts))
    s_ts = float(np.std(vals_ts, ddof=1))
    
    if m_pg < m_ts:
        speedup = m_ts / m_pg
        winner = f"our_db ({speedup:.1f}x faster)"
    elif m_ts < m_pg:
        speedup = m_pg / m_ts
        winner = f"TimescaleDB ({speedup:.1f}x faster)"
    else:
        winner = "Tie (~1.0x)"
        
    small_results.append({
        'Query Name': qname,
        'Symbol': q['symbol'],
        'Rows': rows_map[qname],
        'small_our_db': f"{m_pg:.2f} ± {s_pg:.2f} ms",
        'small_tsdb': f"{m_ts:.2f} ± {s_ts:.2f} ms",
        'm_pg': m_pg,
        'm_ts': m_ts,
        'Small Winner': winner
    })

# ── SIDE-BY-SIDE SCALE COMPARISON ─────────────────────────────────────────────
# Large-scale baseline numbers from our authoritative 2.23M row benchmark:
# range_scan_1d:       2.40ms (our) vs 4.03ms (tsdb) -> our_db 1.7x faster
# range_scan_7d:       5.23ms (our) vs 6.08ms (tsdb) -> our_db 1.2x faster
# range_scan_30d:     18.62ms (our) vs 20.70ms (tsdb) -> our_db 1.1x faster
# hourly_agg_30d:      9.75ms (our raw) vs 11.13ms (tsdb) -> our_db 1.1x faster
# multi_symbol_latest: 3.47ms (our raw) vs 1.10ms (tsdb) -> TimescaleDB 3.2x faster
# all_symbols_30d_agg:43.29ms (our raw) vs 12.32ms (tsdb) -> TimescaleDB 3.5x faster
# rolling_vwap_window: 4.97ms (our) vs 6.63ms (tsdb) -> our_db 1.3x faster

large_scale_ref = {
    'range_scan_1d':       ('2.40 ± 0.82 ms', '4.03 ± 1.56 ms', 'our_db (1.7x faster)'),
    'range_scan_7d':       ('5.23 ± 0.84 ms', '6.08 ± 0.68 ms', 'our_db (1.2x faster)'),
    'range_scan_30d':     ('18.62 ± 0.72 ms', '20.70 ± 2.58 ms', 'our_db (1.1x faster)'),
    'hourly_agg_30d':      ('9.75 ± 0.97 ms', '11.13 ± 4.23 ms', 'our_db (1.1x faster)'),
    'multi_symbol_latest': ('3.47 ± 0.56 ms',  '1.10 ± 0.22 ms', 'TimescaleDB (3.2x faster)'),
    'all_symbols_30d_agg':('43.29 ± 15.01 ms', '12.32 ± 0.91 ms', 'TimescaleDB (3.5x faster)'),
    'rolling_vwap_window': ('4.97 ± 0.26 ms',  '6.63 ± 0.83 ms', 'our_db (1.3x faster)'),
}

scale_comp_rows = []
for item in small_results:
    q = item['Query Name']
    lg_our, lg_ts, lg_win = large_scale_ref[q]
    
    scale_comp_rows.append({
        'Query Name': q,
        'Small our_db (~1K rows)': item['small_our_db'],
        'Small TSDB (~1K rows)': item['small_tsdb'],
        'Small Scale Winner': item['Small Winner'],
        'Large our_db (2.23M rows)': lg_our,
        'Large TSDB (2.23M rows)': lg_ts,
        'Large Scale Winner': lg_win
    })

print("\n[4/5] Results Summary Computed!")
print("=" * 115)
df_small_table = pd.DataFrame(small_results)[['Query Name', 'Symbol', 'Rows', 'small_our_db', 'small_tsdb', 'Small Winner']]
print("SMALL-SCALE BENCHMARK RESULTS (~1,000 Rows):")
print(df_small_table.to_string(index=False))

print("\n" + "=" * 115)
df_scale_comp = pd.DataFrame(scale_comp_rows)
print("SCALE COMPARISON TABLE (Small-Scale ~1K rows vs Large-Scale 2.23M rows):")
print(df_scale_comp.to_string(index=False))

# ── CLEANUP TEMPORARY TABLES ──────────────────────────────────────────────────
print("\n[5/5] Dropping temporary small benchmark tables...")
with conn_pg.cursor() as cur:
    cur.execute("DROP TABLE IF EXISTS small_stock_prices CASCADE;")
with conn_tsdb.cursor() as cur:
    cur.execute("DROP TABLE IF EXISTS small_stock_prices_tsdb CASCADE;")

print("      [+] Dropped small_stock_prices on port 5432.")
print("      [+] Dropped small_stock_prices_tsdb on port 5433.")
print("      [+] Schema is completely clean!")

conn_pg.close()
conn_tsdb.close()
