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

TSDB_CONFIG = dict(
    host     = "localhost",
    port     = 5433,
    dbname   = "csvdb",
    user     = "postgres",
    password = os.getenv("DB_PASSWORD", "@psk9346")
)

conn_pg = psycopg2.connect(**PG_CONFIG)
conn_pg.autocommit = False

conn_tsdb = psycopg2.connect(**TSDB_CONFIG)
conn_tsdb.autocommit = True

REPEATS = 5

def run_timed(conn, sql, repeats=5):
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

# Clear query_benchmark table on port 5432
with conn_pg.cursor() as cur:
    cur.execute("TRUNCATE TABLE query_benchmark RESTART IDENTITY;")
conn_pg.commit()

INSERT_BENCH = """
    INSERT INTO query_benchmark
        (query_name, db_type, symbol, rows_returned,
         exec_ms, plan_ms, exec_only_ms, notes)
    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
"""

# Benchmark queries
QUERIES = [
    {
        'name': 'range_scan_1d',
        'symbol': 'AAPL',
        'rows': 390,
        'sql_pg': """SELECT ts, open, high, low, close, volume FROM stock_prices JOIN symbols s ON s.id = symbol_id WHERE s.symbol = 'AAPL' AND ts >= '2026-04-13 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00' ORDER BY ts ASC""",
        'sql_ts': """SELECT ts, open, high, low, close, volume FROM stock_prices_tsdb JOIN symbols s ON s.id = symbol_id WHERE s.symbol = 'AAPL' AND ts >= '2026-04-13 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00' ORDER BY ts ASC""",
        'sql_v2': None
    },
    {
        'name': 'range_scan_7d',
        'symbol': 'AAPL',
        'rows': 1950,
        'sql_pg': """SELECT ts, open, high, low, close, volume FROM stock_prices JOIN symbols s ON s.id = symbol_id WHERE s.symbol = 'AAPL' AND ts >= '2026-04-07 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00' ORDER BY ts ASC""",
        'sql_ts': """SELECT ts, open, high, low, close, volume FROM stock_prices_tsdb JOIN symbols s ON s.id = symbol_id WHERE s.symbol = 'AAPL' AND ts >= '2026-04-07 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00' ORDER BY ts ASC""",
        'sql_v2': None
    },
    {
        'name': 'range_scan_30d',
        'symbol': 'AAPL',
        'rows': 8190,
        'sql_pg': """SELECT ts, open, high, low, close, volume FROM stock_prices JOIN symbols s ON s.id = symbol_id WHERE s.symbol = 'AAPL' AND ts >= '2026-03-15 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00' ORDER BY ts ASC""",
        'sql_ts': """SELECT ts, open, high, low, close, volume FROM stock_prices_tsdb JOIN symbols s ON s.id = symbol_id WHERE s.symbol = 'AAPL' AND ts >= '2026-03-15 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00' ORDER BY ts ASC""",
        'sql_v2': None
    },
    {
        'name': 'hourly_agg_30d',
        'symbol': 'AAPL',
        'rows': 147,
        'sql_pg': """SELECT date_trunc('hour', ts) AS hour, (ARRAY_AGG(open ORDER BY ts))[1] AS open, MAX(high) AS high, MIN(low) AS low, (ARRAY_AGG(close ORDER BY ts DESC))[1] AS close, SUM(volume) AS volume FROM stock_prices JOIN symbols s ON s.id = symbol_id WHERE s.symbol = 'AAPL' AND ts >= '2026-03-15 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00' GROUP BY hour ORDER BY hour ASC""",
        'sql_ts': """SELECT date_trunc('hour', ts) AS hour, (ARRAY_AGG(open ORDER BY ts))[1] AS open, MAX(high) AS high, MIN(low) AS low, (ARRAY_AGG(close ORDER BY ts DESC))[1] AS close, SUM(volume) AS volume FROM stock_prices_tsdb JOIN symbols s ON s.id = symbol_id WHERE s.symbol = 'AAPL' AND ts >= '2026-03-15 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00' GROUP BY hour ORDER BY hour ASC""",
        'sql_v2': """SELECT hour_bucket AS hour, open, high, low, close, volume FROM hourly_ohlcv JOIN symbols s ON s.id = symbol_id WHERE s.symbol = 'AAPL' AND hour_bucket >= '2026-03-15 00:00:00+00' AND hour_bucket <= '2026-04-13 23:59:59+00' ORDER BY hour_bucket ASC"""
    },
    {
        'name': 'multi_symbol_latest',
        'symbol': None,
        'rows': 8,
        'sql_pg': """SELECT DISTINCT ON (symbol_id) symbol_id, ts, close, volume FROM stock_prices WHERE ts >= '2026-04-01 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00' ORDER BY symbol_id, ts DESC""",
        'sql_ts': """SELECT DISTINCT ON (symbol_id) symbol_id, ts, close, volume FROM stock_prices_tsdb WHERE ts >= '2026-04-01 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00' ORDER BY symbol_id, ts DESC""",
        'sql_v2': """SELECT s.id, latest.* FROM symbols s CROSS JOIN LATERAL (SELECT ts, close, volume FROM stock_prices WHERE symbol_id = s.id ORDER BY ts DESC LIMIT 1) latest"""
    },
    {
        'name': 'all_symbols_30d_agg',
        'symbol': None,
        'rows': 8,
        'sql_pg': """SELECT symbol_id, COUNT(*) AS bars, MIN(low) AS period_low, MAX(high) AS period_high, SUM(volume) AS total_volume FROM stock_prices WHERE ts >= '2026-03-15 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00' GROUP BY symbol_id ORDER BY symbol_id""",
        'sql_ts': """SELECT symbol_id, COUNT(*) AS bars, MIN(low) AS period_low, MAX(high) AS period_high, SUM(volume) AS total_volume FROM stock_prices_tsdb WHERE ts >= '2026-03-15 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00' GROUP BY symbol_id ORDER BY symbol_id""",
        'sql_v2': """SELECT symbol_id, COUNT(*) AS bars, MIN(low) AS period_low, MAX(high) AS period_high, SUM(volume) AS total_volume FROM hourly_ohlcv WHERE hour_bucket >= '2026-03-15 00:00:00+00' AND hour_bucket <= '2026-04-13 23:59:59+00' GROUP BY symbol_id ORDER BY symbol_id"""
    },
    {
        'name': 'rolling_vwap_window',
        'symbol': 'NVDA',
        'rows': 1950,
        'sql_pg': """SELECT ts, symbol_id, close, AVG(close) OVER (PARTITION BY symbol_id ORDER BY ts ROWS BETWEEN 59 PRECEDING AND CURRENT ROW) AS rolling_1h_avg FROM stock_prices JOIN symbols s ON s.id = symbol_id WHERE s.symbol = 'NVDA' AND ts >= '2026-04-07 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00' ORDER BY ts ASC""",
        'sql_ts': """SELECT ts, symbol_id, close, AVG(close) OVER (PARTITION BY symbol_id ORDER BY ts ROWS BETWEEN 59 PRECEDING AND CURRENT ROW) AS rolling_1h_avg FROM stock_prices_tsdb JOIN symbols s ON s.id = symbol_id WHERE s.symbol = 'NVDA' AND ts >= '2026-04-07 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00' ORDER BY ts ASC""",
        'sql_v2': None
    },
]

final_rows = []

print("\n[*] Executing Final Consolidated Benchmark Suite (5 repeats each)...")
print("=" * 105)

for q in QUERIES:
    qname = q['name']
    sym = q['symbol']
    
    # 1. Baseline our_db
    t_pg, r_pg = run_timed(conn_pg, q['sql_pg'], REPEATS)
    with conn_pg.cursor() as cur:
        cur.execute(INSERT_BENCH, (qname, 'our_db', sym, r_pg, round(t_pg, 3), None, None, f"median of {REPEATS} runs"))
    
    # 2. TimescaleDB
    t_ts, r_ts = run_timed(conn_tsdb, q['sql_ts'], REPEATS)
    with conn_pg.cursor() as cur:
        cur.execute(INSERT_BENCH, (qname, 'timescaledb', sym, r_ts, round(t_ts, 3), None, None, f"median of {REPEATS} runs"))
        
    # 3. our_db_v2 (if available)
    if q['sql_v2']:
        t_v2, r_v2 = run_timed(conn_pg, q['sql_v2'], REPEATS)
        with conn_pg.cursor() as cur:
            cur.execute(INSERT_BENCH, (f"{qname}_v2", 'our_db_v2', sym, r_v2, round(t_v2, 3), None, None, "v2 architectural optimization"))
    else:
        t_v2 = None
        
    conn_pg.commit()
    
    # Best our_db variant
    best_our = t_v2 if t_v2 is not None else t_pg
    if best_our < t_ts:
        ratio = t_ts / best_our
        winner = f"our_db ({ratio:.1f}x faster)"
    elif t_ts < best_our:
        ratio = best_our / t_ts
        winner = f"TimescaleDB ({ratio:.1f}x faster)"
    else:
        winner = "Tie (~1.0x)"
        
    final_rows.append({
        'Query Name': qname,
        'Symbol': sym if sym else 'ALL',
        'Rows': q['rows'],
        'Baseline our_db': f"{t_pg:.2f} ms",
        'TimescaleDB': f"{t_ts:.2f} ms",
        'Optimized our_db (v2)': f"{t_v2:.2f} ms" if t_v2 else "—",
        'Final Winner': winner
    })

df_final = pd.DataFrame(final_rows)
print(df_final.to_string(index=False))
print("=" * 105)

conn_pg.close()
conn_tsdb.close()
