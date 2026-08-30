import os, time, statistics
import pandas as pd
import numpy as np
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

NUM_PASSES = 5
REPEATS_PER_PASS = 5
PAUSE_BETWEEN_PASSES = 2.5 # seconds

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

BENCHMARK_ITEMS = [
    # 1. range_scan_1d
    {
        'key': ('range_scan_1d', 'our_db'),
        'qname': 'range_scan_1d',
        'db_type': 'our_db',
        'symbol': 'AAPL',
        'conn': conn_pg,
        'sql': """SELECT ts, open, high, low, close, volume FROM stock_prices JOIN symbols s ON s.id = symbol_id WHERE s.symbol = 'AAPL' AND ts >= '2026-04-13 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00' ORDER BY ts ASC"""
    },
    {
        'key': ('range_scan_1d', 'timescaledb'),
        'qname': 'range_scan_1d',
        'db_type': 'timescaledb',
        'symbol': 'AAPL',
        'conn': conn_tsdb,
        'sql': """SELECT ts, open, high, low, close, volume FROM stock_prices_tsdb JOIN symbols s ON s.id = symbol_id WHERE s.symbol = 'AAPL' AND ts >= '2026-04-13 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00' ORDER BY ts ASC"""
    },
    # 2. range_scan_7d
    {
        'key': ('range_scan_7d', 'our_db'),
        'qname': 'range_scan_7d',
        'db_type': 'our_db',
        'symbol': 'AAPL',
        'conn': conn_pg,
        'sql': """SELECT ts, open, high, low, close, volume FROM stock_prices JOIN symbols s ON s.id = symbol_id WHERE s.symbol = 'AAPL' AND ts >= '2026-04-07 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00' ORDER BY ts ASC"""
    },
    {
        'key': ('range_scan_7d', 'timescaledb'),
        'qname': 'range_scan_7d',
        'db_type': 'timescaledb',
        'symbol': 'AAPL',
        'conn': conn_tsdb,
        'sql': """SELECT ts, open, high, low, close, volume FROM stock_prices_tsdb JOIN symbols s ON s.id = symbol_id WHERE s.symbol = 'AAPL' AND ts >= '2026-04-07 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00' ORDER BY ts ASC"""
    },
    # 3. range_scan_30d
    {
        'key': ('range_scan_30d', 'our_db'),
        'qname': 'range_scan_30d',
        'db_type': 'our_db',
        'symbol': 'AAPL',
        'conn': conn_pg,
        'sql': """SELECT ts, open, high, low, close, volume FROM stock_prices JOIN symbols s ON s.id = symbol_id WHERE s.symbol = 'AAPL' AND ts >= '2026-03-15 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00' ORDER BY ts ASC"""
    },
    {
        'key': ('range_scan_30d', 'timescaledb'),
        'qname': 'range_scan_30d',
        'db_type': 'timescaledb',
        'symbol': 'AAPL',
        'conn': conn_tsdb,
        'sql': """SELECT ts, open, high, low, close, volume FROM stock_prices_tsdb JOIN symbols s ON s.id = symbol_id WHERE s.symbol = 'AAPL' AND ts >= '2026-03-15 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00' ORDER BY ts ASC"""
    },
    # 4. hourly_agg_30d
    {
        'key': ('hourly_agg_30d', 'our_db'),
        'qname': 'hourly_agg_30d',
        'db_type': 'our_db',
        'symbol': 'AAPL',
        'conn': conn_pg,
        'sql': """SELECT date_trunc('hour', ts) AS hour, (ARRAY_AGG(open ORDER BY ts))[1] AS open, MAX(high) AS high, MIN(low) AS low, (ARRAY_AGG(close ORDER BY ts DESC))[1] AS close, SUM(volume) AS volume FROM stock_prices JOIN symbols s ON s.id = symbol_id WHERE s.symbol = 'AAPL' AND ts >= '2026-03-15 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00' GROUP BY hour ORDER BY hour ASC"""
    },
    {
        'key': ('hourly_agg_30d', 'timescaledb'),
        'qname': 'hourly_agg_30d',
        'db_type': 'timescaledb',
        'symbol': 'AAPL',
        'conn': conn_tsdb,
        'sql': """SELECT date_trunc('hour', ts) AS hour, (ARRAY_AGG(open ORDER BY ts))[1] AS open, MAX(high) AS high, MIN(low) AS low, (ARRAY_AGG(close ORDER BY ts DESC))[1] AS close, SUM(volume) AS volume FROM stock_prices_tsdb JOIN symbols s ON s.id = symbol_id WHERE s.symbol = 'AAPL' AND ts >= '2026-03-15 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00' GROUP BY hour ORDER BY hour ASC"""
    },
    {
        'key': ('hourly_agg_30d_v2', 'our_db_v2'),
        'qname': 'hourly_agg_30d_v2',
        'db_type': 'our_db_v2',
        'symbol': 'AAPL',
        'conn': conn_pg,
        'sql': """SELECT hour_bucket AS hour, open, high, low, close, volume FROM hourly_ohlcv JOIN symbols s ON s.id = symbol_id WHERE s.symbol = 'AAPL' AND hour_bucket >= '2026-03-15 00:00:00+00' AND hour_bucket <= '2026-04-13 23:59:59+00' ORDER BY hour_bucket ASC"""
    },
    # 5. multi_symbol_latest
    {
        'key': ('multi_symbol_latest', 'our_db'),
        'qname': 'multi_symbol_latest',
        'db_type': 'our_db',
        'symbol': None,
        'conn': conn_pg,
        'sql': """SELECT DISTINCT ON (symbol_id) symbol_id, ts, close, volume FROM stock_prices WHERE ts >= '2026-04-01 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00' ORDER BY symbol_id, ts DESC"""
    },
    {
        'key': ('multi_symbol_latest', 'timescaledb'),
        'qname': 'multi_symbol_latest',
        'db_type': 'timescaledb',
        'symbol': None,
        'conn': conn_tsdb,
        'sql': """SELECT DISTINCT ON (symbol_id) symbol_id, ts, close, volume FROM stock_prices_tsdb WHERE ts >= '2026-04-01 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00' ORDER BY symbol_id, ts DESC"""
    },
    {
        'key': ('multi_symbol_latest_v2', 'our_db_v2'),
        'qname': 'multi_symbol_latest_v2',
        'db_type': 'our_db_v2',
        'symbol': None,
        'conn': conn_pg,
        'sql': """SELECT s.id, latest.* FROM symbols s CROSS JOIN LATERAL (SELECT ts, close, volume FROM stock_prices WHERE symbol_id = s.id ORDER BY ts DESC LIMIT 1) latest"""
    },
    # 6. all_symbols_30d_agg
    {
        'key': ('all_symbols_30d_agg', 'our_db'),
        'qname': 'all_symbols_30d_agg',
        'db_type': 'our_db',
        'symbol': None,
        'conn': conn_pg,
        'sql': """SELECT symbol_id, COUNT(*) AS bars, MIN(low) AS period_low, MAX(high) AS period_high, SUM(volume) AS total_volume FROM stock_prices WHERE ts >= '2026-03-15 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00' GROUP BY symbol_id ORDER BY symbol_id"""
    },
    {
        'key': ('all_symbols_30d_agg', 'timescaledb'),
        'qname': 'all_symbols_30d_agg',
        'db_type': 'timescaledb',
        'symbol': None,
        'conn': conn_tsdb,
        'sql': """SELECT symbol_id, COUNT(*) AS bars, MIN(low) AS period_low, MAX(high) AS period_high, SUM(volume) AS total_volume FROM stock_prices_tsdb WHERE ts >= '2026-03-15 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00' GROUP BY symbol_id ORDER BY symbol_id"""
    },
    {
        'key': ('all_symbols_30d_agg_v2', 'our_db_v2'),
        'qname': 'all_symbols_30d_agg_v2',
        'db_type': 'our_db_v2',
        'symbol': None,
        'conn': conn_pg,
        'sql': """SELECT symbol_id, COUNT(*) AS bars, MIN(low) AS period_low, MAX(high) AS period_high, SUM(volume) AS total_volume FROM hourly_ohlcv WHERE hour_bucket >= '2026-03-15 00:00:00+00' AND hour_bucket <= '2026-04-13 23:59:59+00' GROUP BY symbol_id ORDER BY symbol_id"""
    },
    # 7. rolling_vwap_window
    {
        'key': ('rolling_vwap_window', 'our_db'),
        'qname': 'rolling_vwap_window',
        'db_type': 'our_db',
        'symbol': 'NVDA',
        'conn': conn_pg,
        'sql': """SELECT ts, symbol_id, close, AVG(close) OVER (PARTITION BY symbol_id ORDER BY ts ROWS BETWEEN 59 PRECEDING AND CURRENT ROW) AS rolling_1h_avg FROM stock_prices JOIN symbols s ON s.id = symbol_id WHERE s.symbol = 'NVDA' AND ts >= '2026-04-07 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00' ORDER BY ts ASC"""
    },
    {
        'key': ('rolling_vwap_window', 'timescaledb'),
        'qname': 'rolling_vwap_window',
        'db_type': 'timescaledb',
        'symbol': 'NVDA',
        'conn': conn_tsdb,
        'sql': """SELECT ts, symbol_id, close, AVG(close) OVER (PARTITION BY symbol_id ORDER BY ts ROWS BETWEEN 59 PRECEDING AND CURRENT ROW) AS rolling_1h_avg FROM stock_prices_tsdb JOIN symbols s ON s.id = symbol_id WHERE s.symbol = 'NVDA' AND ts >= '2026-04-07 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00' ORDER BY ts ASC"""
    },
]

print(f"[*] Launching 5-Pass Benchmark Suite ({NUM_PASSES} independent passes x {REPEATS_PER_PASS} repeats = 25 runs/query)...")
print("=" * 110)

pass_records = {item['key']: [] for item in BENCHMARK_ITEMS}
rows_returned_map = {}

for pass_idx in range(1, NUM_PASSES + 1):
    print(f"\n--- [PASS {pass_idx}/{NUM_PASSES}] Executing 17 query benchmarks ---")
    for item in BENCHMARK_ITEMS:
        key = item['key']
        conn = item['conn']
        sql = item['sql']
        
        med_ms, r_cnt = run_pass_median(conn, sql, REPEATS_PER_PASS)
        pass_records[key].append(med_ms)
        rows_returned_map[key] = r_cnt
        print(f"  {key[0]:<23} ({key[1]:<11}): {med_ms:>6.2f} ms")
        
    if pass_idx < NUM_PASSES:
        print(f"  --> Pausing {PAUSE_BETWEEN_PASSES}s between passes...")
        time.sleep(PAUSE_BETWEEN_PASSES)

print("\n" + "=" * 110)
print("[*] Computing Statistical Aggregations (Mean, StdDev, CV%)...")

# Reset query_benchmark to store ONLY authoritative final averaged rows
with conn_pg.cursor() as cur:
    cur.execute("TRUNCATE TABLE query_benchmark RESTART IDENTITY;")

INSERT_BENCH = """
    INSERT INTO query_benchmark
        (query_name, db_type, symbol, rows_returned,
         exec_ms, plan_ms, exec_only_ms, notes)
    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
"""

detailed_stats = []
for item in BENCHMARK_ITEMS:
    key = item['key']
    qname = item['qname']
    db_type = item['db_type']
    sym = item['symbol']
    vals = pass_records[key]
    
    mean_v = float(np.mean(vals))
    std_v = float(np.std(vals, ddof=1)) if len(vals) > 1 else 0.0
    cv_v = (std_v / mean_v * 100.0) if mean_v > 0 else 0.0
    
    if cv_v < 15.0:
        stability = "🟢 Stable"
    elif cv_v <= 30.0:
        stability = "🟡 Moderate Var"
    else:
        stability = "🔴 High Var"
        
    note_str = f"avg of 5 passes (mean: {mean_v:.2f}ms, std: {std_v:.2f}ms, cv: {cv_v:.1f}%)"
    with conn_pg.cursor() as cur:
        cur.execute(INSERT_BENCH, (
            qname, db_type, sym, rows_returned_map[key],
            round(mean_v, 3), None, None, note_str
        ))
        
    detailed_stats.append({
        'Query Name': qname,
        'DB Target': db_type,
        'P1 (ms)': round(vals[0], 2),
        'P2 (ms)': round(vals[1], 2),
        'P3 (ms)': round(vals[2], 2),
        'P4 (ms)': round(vals[3], 2),
        'P5 (ms)': round(vals[4], 2),
        'Mean (ms)': round(mean_v, 2),
        'StdDev (ms)': round(std_v, 2),
        'CV (%)': f"{cv_v:.1f}%",
        'Stability': stability
    })

conn_pg.commit()

df_detailed = pd.DataFrame(detailed_stats)
print("\nDETAILED INDIVIDUAL PASS RESULTS & VARIANCE:")
print(df_detailed.to_string(index=False))

# Build Consolidated Final Table
print("\n" + "=" * 110)
print("FINAL CONSOLIDATED COMPARISON TABLE (Mean ± StdDev across 5 independent passes):")

summary_by_query = {}
for stat in detailed_stats:
    q = stat['Query Name'].replace('_v2', '')
    target = stat['DB Target']
    val_str = f"{stat['Mean (ms)']:.2f} ± {stat['StdDev (ms)']:.2f} ms"
    mean_val = stat['Mean (ms)']
    
    if q not in summary_by_query:
        summary_by_query[q] = {}
    summary_by_query[q][target] = (val_str, mean_val)

summary_rows = []
query_order = [
    'range_scan_1d', 'range_scan_7d', 'range_scan_30d',
    'hourly_agg_30d', 'multi_symbol_latest', 'all_symbols_30d_agg', 'rolling_vwap_window'
]

for q in query_order:
    d = summary_by_query.get(q, {})
    our_str, our_m = d.get('our_db', ('—', 0))
    ts_str, ts_m = d.get('timescaledb', ('—', 0))
    v2_str, v2_m = d.get('our_db_v2', ('—', None))
    
    best_our_m = v2_m if v2_m is not None else our_m
    
    if best_our_m < ts_m:
        ratio = ts_m / best_our_m
        winner = f"our_db ({ratio:.1f}x faster)"
    elif ts_m < best_our_m:
        ratio = best_our_m / ts_m
        winner = f"TimescaleDB ({ratio:.1f}x faster)"
    else:
        winner = "Tie (~1.0x)"
        
    summary_rows.append({
        'Query Name': q,
        'Baseline our_db': our_str,
        'TimescaleDB': ts_str,
        'Optimized our_db_v2': v2_str,
        'Final Winner': winner
    })

df_summary = pd.DataFrame(summary_rows)
print(df_summary.to_string(index=False))
print("=" * 110)

conn_pg.close()
conn_tsdb.close()
