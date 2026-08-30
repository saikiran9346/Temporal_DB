import time, os, sys
from datetime import datetime, timezone
import pandas as pd
import psycopg2
import psycopg2.extras
from tqdm import tqdm
from dotenv import load_dotenv

# Load config from backend/.env if available
load_dotenv(dotenv_path="backend/.env")

DB_CONFIG = dict(
    host     = os.getenv("DB_HOST", "localhost"),
    port     = int(os.getenv("DB_PORT", "5432")),
    dbname   = os.getenv("DB_NAME", "csvdb"),
    user     = os.getenv("DB_USER", "postgres"),
    password = os.getenv("DB_PASSWORD", "@psk9346"),
)

CSV_FILE = "stock_prices_1min_latest.csv"
if not os.path.exists(CSV_FILE):
    CSV_FILE = "stock_prices_1min.csv"

print("[*] Connecting to PostgreSQL ({})...".format(DB_CONFIG['dbname']))
conn = psycopg2.connect(**DB_CONFIG)
conn.autocommit = False

with conn.cursor() as cur:
    cur.execute("SELECT symbol, id FROM symbols")
    SYMBOL_MAP = {row[0]: row[1] for row in cur.fetchall()}

print("[*] Tracked Symbols: {}".format(list(SYMBOL_MAP.keys())))

print("[*] Loading CSV: {}...".format(CSV_FILE))
df = pd.read_csv(CSV_FILE)
print("[*] Loaded {:,} rows from CSV".format(len(df)))

# Parse timestamp and sort
if 'ts' in df.columns:
    df['ts'] = pd.to_datetime(df['ts'], utc=True)
elif 'timestamp' in df.columns:
    df['ts'] = pd.to_datetime(df['timestamp'], utc=True)
    df.rename(columns={'timestamp': 'ts'}, inplace=True)

df.sort_values(['ts', 'symbol'], inplace=True)

INSERT_SQL = """
    INSERT INTO stock_prices
        (ts, symbol_id, open, high, low, close, volume, vwap, trade_count, ingest_ts)
    VALUES %s
    ON CONFLICT (ts, symbol_id) DO NOTHING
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

# Preload initial batch (first 50,000 bars) so charts immediately populate!
print("[*] Fast-loading historical candles into database...")
initial_chunk = df.head(50000)
rows = []
for _, row in initial_chunk.iterrows():
    sym = row['symbol']
    if sym in SYMBOL_MAP:
        rows.append((
            row['ts'].isoformat(),
            SYMBOL_MAP[sym],
            float(row['open']),
            float(row['high']),
            float(row['low']),
            float(row['close']),
            int(row.get('volume', 0)),
            float(row.get('vwap', (row['open'] + row['close']) / 2)),
            int(row.get('trade_count', 0)),
            datetime.now(timezone.utc).isoformat()
        ))

with conn.cursor() as cur:
    psycopg2.extras.execute_values(cur, INSERT_SQL, rows, page_size=5000)
    print("[*] Loaded {:,} historical bars into stock_prices".format(len(rows)))
    print("[*] Updating daily_ohlcv rollups...")
    cur.execute(ROLLUP_SQL)
conn.commit()

print("[+] Historical data loaded successfully! Charts will now render full candles.")
print("[+] Starting live streaming mode (each step pushes new 1-minute bars)...")

remaining = df.iloc[50000:].groupby('ts')
inserted_live = 0

try:
    for ts, group in remaining:
        live_rows = []
        for _, row in group.iterrows():
            sym = row['symbol']
            if sym in SYMBOL_MAP:
                live_rows.append((
                    row['ts'].isoformat(),
                    SYMBOL_MAP[sym],
                    float(row['open']),
                    float(row['high']),
                    float(row['low']),
                    float(row['close']),
                    int(row.get('volume', 0)),
                    float(row.get('vwap', (row['open'] + row['close']) / 2)),
                    int(row.get('trade_count', 0)),
                    datetime.now(timezone.utc).isoformat()
                ))
        if live_rows:
            with conn.cursor() as cur:
                psycopg2.extras.execute_values(cur, INSERT_SQL, live_rows)
            conn.commit()
            inserted_live += len(live_rows)
            # Sleep 1.5 seconds so chart updates live smoothly
            time.sleep(1.5)
except KeyboardInterrupt:
    print("\n Stream stopped.")
finally:
    conn.close()
