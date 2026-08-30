import os
from datetime import datetime, timezone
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

CSV_FILE = "stock_prices_1min_latest.csv"

# 1. Database Connection & Initial Stats
conn = psycopg2.connect(**DB_CONFIG)
conn.autocommit = False

with conn.cursor() as cur:
    cur.execute("SELECT COUNT(*), MIN(ts), MAX(ts) FROM stock_prices")
    sp_before_count, sp_before_min, sp_before_max = cur.fetchone()

    cur.execute("SELECT COUNT(*) FROM stock_prices_tsdb")
    tsdb_before_count = cur.fetchone()[0]

    cur.execute("SELECT COUNT(*) FROM daily_ohlcv WHERE trade_date > '2026-04-13'")
    daily_after_apr13_count = cur.fetchone()[0]

    cur.execute("SELECT COUNT(*) FROM query_benchmark")
    bench_before_count = cur.fetchone()[0]

print("=" * 70)
print("BEFORE CLEANUP STATS:")
print(f"  • stock_prices:      {sp_before_count:,} rows (Range: {sp_before_min} to {sp_before_max})")
print(f"  • stock_prices_tsdb: {tsdb_before_count:,} rows")
print(f"  • daily_ohlcv (>2026-04-13): {daily_after_apr13_count:,} records")
print(f"  • query_benchmark:   {bench_before_count:,} rows")

if os.path.exists(CSV_FILE):
    df_csv = pd.read_csv(CSV_FILE)
    csv_before_count = len(df_csv)
    print(f"  • CSV file rows:     {csv_before_count:,} rows")
print("=" * 70)

# 2. Database Cleanup
print("\n[*] Deleting rows with ts > '2026-04-13 23:59:59+00' from PostgreSQL...")
with conn.cursor() as cur:
    # Delete from stock_prices
    cur.execute("DELETE FROM stock_prices WHERE ts > '2026-04-13 23:59:59+00';")
    
    # Delete from stock_prices_tsdb
    cur.execute("DELETE FROM stock_prices_tsdb WHERE ts > '2026-04-13 23:59:59+00';")
    
    # Delete from daily_ohlcv
    cur.execute("DELETE FROM daily_ohlcv WHERE trade_date > '2026-04-13';")
    
    # Truncate query_benchmark
    cur.execute("TRUNCATE TABLE query_benchmark RESTART IDENTITY;")

conn.commit()
print("[+] PostgreSQL database cleanup committed.")

# 3. CSV Cleanup
if os.path.exists(CSV_FILE):
    print(f"\n[*] Cleaning up {CSV_FILE}...")
    df_csv = pd.read_csv(CSV_FILE)
    if 'ts' in df_csv.columns:
        ts_col = 'ts'
    elif 'timestamp' in df_csv.columns:
        ts_col = 'timestamp'
    else:
        ts_col = df_csv.columns[0]
        
    df_csv['parsed_ts'] = pd.to_datetime(df_csv[ts_col], utc=True)
    cutoff = pd.to_datetime('2026-04-13 23:59:59+00:00', utc=True)
    df_cleaned = df_csv[df_csv['parsed_ts'] <= cutoff].copy()
    df_cleaned.drop(columns=['parsed_ts'], inplace=True)
    df_cleaned.sort_values(by=[ts_col, 'symbol'], inplace=True)
    df_cleaned.to_csv(CSV_FILE, index=False)
    csv_after_count = len(df_cleaned)
    print(f"[+] {CSV_FILE} saved: {csv_before_count:,} --> {csv_after_count:,} rows (-{csv_before_count - csv_after_count:,} rows)")

# 4. Final Database Verification
with conn.cursor() as cur:
    cur.execute("SELECT COUNT(*), MIN(ts), MAX(ts) FROM stock_prices")
    sp_after_count, sp_after_min, sp_after_max = cur.fetchone()

    cur.execute("SELECT COUNT(*), MIN(ts), MAX(ts) FROM stock_prices_tsdb")
    tsdb_after_count, tsdb_after_min, tsdb_after_max = cur.fetchone()

    cur.execute("SELECT COUNT(*), MIN(trade_date), MAX(trade_date) FROM daily_ohlcv")
    daily_after_count, daily_min_d, daily_max_d = cur.fetchone()

    cur.execute("SELECT COUNT(*) FROM query_benchmark")
    bench_after_count = cur.fetchone()[0]

conn.close()

print("\n" + "=" * 70)
print("AFTER CLEANUP STATS (100% PURE 1-MINUTE DATASET):")
print(f"  • stock_prices:      {sp_after_count:,} rows")
print(f"    - Date Range:      {sp_after_min} to {sp_after_max}")
print(f"  • stock_prices_tsdb: {tsdb_after_count:,} rows")
print(f"    - Date Range:      {tsdb_after_min} to {tsdb_after_max}")
print(f"  • daily_ohlcv:       {daily_after_count:,} days (Max Date: {daily_max_d})")
print(f"  • query_benchmark:   {bench_after_count} rows (Clean)")
print(f"  • CSV file:          {csv_after_count:,} rows")
print("=" * 70)
