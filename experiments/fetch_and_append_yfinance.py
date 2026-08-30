import os, sys, time
from datetime import datetime, timezone
import pandas as pd
import yfinance as yf
import psycopg2
import psycopg2.extras
from dotenv import load_dotenv

load_dotenv("backend/.env")

DB_CONFIG = dict(
    host     = os.getenv("DB_HOST", "localhost"),
    port     = int(os.getenv("DB_PORT", 5432)),
    dbname   = os.getenv("DB_NAME", "csvdb"),
    user     = os.getenv("DB_USER", "postgres"),
    password = os.getenv("DB_PASSWORD", "@psk9346")
)

SYMBOLS = ['AAPL', 'NVDA', 'TSLA', 'MSFT', 'GOOGL', 'AMZN', 'META', 'SPY']
CSV_FILE = "stock_prices_1min_latest.csv"

# 1. Connect to DB and check initial counts
conn = psycopg2.connect(**DB_CONFIG)
conn.autocommit = False

with conn.cursor() as cur:
    cur.execute("SELECT symbol, id FROM symbols")
    symbol_map = {row[0]: row[1] for row in cur.fetchall()}
    
    cur.execute("SELECT COUNT(*) FROM stock_prices")
    initial_sp_count = cur.fetchone()[0]
    
    cur.execute("SELECT COUNT(*) FROM stock_prices_tsdb")
    initial_tsdb_count = cur.fetchone()[0]
    
    cur.execute("SELECT MAX(ts), MIN(ts) FROM stock_prices")
    initial_min_ts, initial_max_ts = cur.fetchone()

print(f"[*] Initial stock_prices row count: {initial_sp_count:,}")
print(f"[*] Initial date range: {initial_min_ts} to {initial_max_ts}")

# 2. Fetch missing data from yfinance from 2026-04-14 to 2026-08-30
print("\n[*] Fetching missing data from yfinance (2026-04-14 to 2026-08-30)...")
all_new_rows = []

for sym in SYMBOLS:
    print(f"  --> Downloading {sym}...")
    ticker = yf.Ticker(sym)
    
    # 2a. Fetch daily bars from 2026-04-14 to 2026-08-30
    df_daily = ticker.history(start="2026-04-14", end="2026-08-30", interval="1d", auto_adjust=True)
    if not df_daily.empty:
        df_daily.reset_index(inplace=True)
        for _, row in df_daily.iterrows():
            if pd.isna(row['Open']) or pd.isna(row['Close']):
                continue
            ts = row['Date'].to_pydatetime()
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
            else:
                ts = ts.astimezone(timezone.utc)
            
            o = float(row['Open'])
            h = float(row['High'])
            l = float(row['Low'])
            c = float(row['Close'])
            v = int(row['Volume']) if not pd.isna(row['Volume']) else 0
            vw = (o + h + l + c) / 4.0
            
            all_new_rows.append({
                'ts': ts.isoformat(),
                'symbol': sym,
                'open': round(o, 4),
                'high': round(h, 4),
                'low': round(l, 4),
                'close': round(c, 4),
                'volume': v,
                'vwap': round(vw, 4),
                'trade_count': 0
            })
            
    # 2b. Fetch recent 1m intraday data (last 7 days)
    try:
        df_1m = ticker.history(period="7d", interval="1m", auto_adjust=True)
        if not df_1m.empty:
            df_1m.reset_index(inplace=True)
            for _, row in df_1m.iterrows():
                if pd.isna(row['Open']) or pd.isna(row['Close']):
                    continue
                # Date or Datetime column
                date_col = 'Datetime' if 'Datetime' in row else 'Date'
                ts = row[date_col].to_pydatetime()
                if ts.tzinfo is None:
                    ts = ts.replace(tzinfo=timezone.utc)
                else:
                    ts = ts.astimezone(timezone.utc)
                
                o = float(row['Open'])
                h = float(row['High'])
                l = float(row['Low'])
                c = float(row['Close'])
                v = int(row['Volume']) if not pd.isna(row['Volume']) else 0
                vw = (o + h + l + c) / 4.0
                
                all_new_rows.append({
                    'ts': ts.isoformat(),
                    'symbol': sym,
                    'open': round(o, 4),
                    'high': round(h, 4),
                    'low': round(l, 4),
                    'close': round(c, 4),
                    'volume': v,
                    'vwap': round(vw, 4),
                    'trade_count': 0
                })
    except Exception as e:
        print(f"      Note on {sym} 1m fetch: {e}")

df_new = pd.DataFrame(all_new_rows)
df_new.drop_duplicates(subset=['ts', 'symbol'], inplace=True)
print(f"\n[+] Successfully fetched {len(df_new):,} new rows from yfinance across all 8 symbols!")

# 3. Append to CSV file (without duplicating existing rows)
print(f"[*] Appending new rows to {CSV_FILE}...")
df_existing = pd.read_csv(CSV_FILE)
df_combined = pd.concat([df_existing, df_new], ignore_index=True)
df_combined.drop_duplicates(subset=['ts', 'symbol'], inplace=True)
df_combined.sort_values(by=['ts', 'symbol'], inplace=True)
df_combined.to_csv(CSV_FILE, index=False)
print(f"[+] {CSV_FILE} updated: total rows now = {len(df_combined):,}")

# 4. Insert into stock_prices and stock_prices_tsdb
INSERT_SP_SQL = """
    INSERT INTO stock_prices
        (ts, symbol_id, open, high, low, close, volume, vwap, trade_count, ingest_ts)
    VALUES %s
    ON CONFLICT (ts, symbol_id) DO NOTHING
"""

INSERT_TSDB_SQL = """
    INSERT INTO stock_prices_tsdb
        (ts, symbol_id, open, high, low, close, volume, vwap, trade_count, ingest_ts)
    VALUES %s
"""

ROLLUP_SQL = """
INSERT INTO daily_ohlcv
    (trade_date, symbol_id, open, high, low, close, volume, avg_vwap)
SELECT
    DATE(ts AT TIME ZONE 'UTC')         AS trade_date,
    symbol_id,
    (ARRAY_AGG(open  ORDER BY ts))[1]   AS open,
    MAX(high)                           AS high,
    MIN(low)                            AS low,
    (ARRAY_AGG(close ORDER BY ts DESC))[1] AS close,
    SUM(volume)                         AS volume,
    ROUND(
        SUM(vwap * volume)::NUMERIC / NULLIF(SUM(volume), 0), 4
    )                                   AS avg_vwap
FROM  stock_prices
GROUP BY DATE(ts AT TIME ZONE 'UTC'), symbol_id
ON CONFLICT (trade_date, symbol_id)
DO UPDATE SET
    open     = EXCLUDED.open,
    high     = EXCLUDED.high,
    low      = EXCLUDED.low,
    close    = EXCLUDED.close,
    volume   = EXCLUDED.volume,
    avg_vwap = EXCLUDED.avg_vwap;
"""

db_rows = []
for _, row in df_new.iterrows():
    sym = row['symbol']
    if sym in symbol_map:
        db_rows.append((
            row['ts'],
            symbol_map[sym],
            float(row['open']),
            float(row['high']),
            float(row['low']),
            float(row['close']),
            int(row['volume']),
            float(row['vwap']),
            int(row['trade_count']),
            datetime.now(timezone.utc).isoformat()
        ))

print(f"[*] Inserting {len(db_rows):,} rows into PostgreSQL stock_prices...")
with conn.cursor() as cur:
    psycopg2.extras.execute_values(cur, INSERT_SP_SQL, db_rows, page_size=2000)
    # Also populate stock_prices_tsdb
    cur.execute("TRUNCATE TABLE stock_prices_tsdb;")
    cur.execute("""
        INSERT INTO stock_prices_tsdb (ts, symbol_id, open, high, low, close, volume, vwap, trade_count, ingest_ts)
        SELECT ts, symbol_id, open, high, low, close, volume, vwap, trade_count, ingest_ts
        FROM stock_prices;
    """)
    print("[*] Updating daily_ohlcv rollup tables...")
    cur.execute(ROLLUP_SQL)

conn.commit()

# 5. Confirm counts after
with conn.cursor() as cur:
    cur.execute("SELECT COUNT(*) FROM stock_prices")
    final_sp_count = cur.fetchone()[0]
    
    cur.execute("SELECT COUNT(*) FROM stock_prices_tsdb")
    final_tsdb_count = cur.fetchone()[0]
    
    cur.execute("SELECT MAX(ts), MIN(ts) FROM stock_prices")
    final_min_ts, final_max_ts = cur.fetchone()

print("\n" + "=" * 70)
print(f"[+] Database Ingestion Complete:")
print(f"    • stock_prices row count:      {initial_sp_count:,} --> {final_sp_count:,} (+{final_sp_count - initial_sp_count:,} rows)")
print(f"    • stock_prices_tsdb row count: {initial_tsdb_count:,} --> {final_tsdb_count:,} rows")
print(f"    • Latest timestamp in DB:      {final_max_ts}")
print("=" * 70)

conn.close()
