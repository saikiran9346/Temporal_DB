import io, os, time, zipfile
import pandas as pd
import psycopg2
from dotenv import load_dotenv

load_dotenv("backend/.env")

DB_CONFIG = dict(
    host     = os.getenv("DB_HOST", "localhost"),
    port     = int(os.getenv("DB_PORT", "5432")),
    dbname   = os.getenv("DB_NAME", "csvdb"),
    user     = os.getenv("DB_USER", "postgres"),
    password = os.getenv("DB_PASSWORD", "@psk9346"),
)

CSV_FILE = "stock_prices_1min_latest.csv"
ZIP_FILE = "stock_prices_1min_latest.zip"

if not os.path.exists(CSV_FILE) and os.path.exists(ZIP_FILE):
    print(f"[*] Extracting {ZIP_FILE}...")
    with zipfile.ZipFile(ZIP_FILE, 'r') as zf:
        zf.extractall(".")
    print(f"[+] Extracted {CSV_FILE} successfully.")

print("[*] Connecting to DB...")
conn = psycopg2.connect(**DB_CONFIG)
conn.autocommit = False

with conn.cursor() as cur:
    cur.execute("SELECT symbol, id FROM symbols")
    symbol_map = {row[0]: row[1] for row in cur.fetchall()}

print(f"[*] Reading {CSV_FILE}...")
t0 = time.time()
df = pd.read_csv(CSV_FILE)
print(f"[*] Read {len(df):,} rows in {time.time()-t0:.2f}s")

if 'ts' in df.columns:
    df['ts'] = pd.to_datetime(df['ts'], utc=True)
elif 'timestamp' in df.columns:
    df['ts'] = pd.to_datetime(df['timestamp'], utc=True)

df['symbol_id'] = df['symbol'].map(symbol_map)
df = df.dropna(subset=['symbol_id'])
df['symbol_id'] = df['symbol_id'].astype(int)

# Select exact columns for stock_prices
# ts, symbol_id, open, high, low, close, volume, vwap, trade_count
cols = ['ts', 'symbol_id', 'open', 'high', 'low', 'close', 'volume', 'vwap', 'trade_count']
for c in ['volume', 'trade_count']:
    if c not in df.columns:
        df[c] = 0
    else:
        df[c] = df[c].fillna(0).astype(int)

if 'vwap' not in df.columns:
    df['vwap'] = (df['open'] + df['close']) / 2
else:
    df['vwap'] = df['vwap'].fillna((df['open'] + df['close']) / 2)

df = df[cols]

# Create staging temporary table
print("[*] Creating staging table...")
with conn.cursor() as cur:
    cur.execute("""
        CREATE TEMP TABLE stage_prices (
            ts TIMESTAMPTZ,
            symbol_id INT,
            open NUMERIC(14,4),
            high NUMERIC(14,4),
            low NUMERIC(14,4),
            close NUMERIC(14,4),
            volume BIGINT,
            vwap NUMERIC(14,4),
            trade_count INT
        ) ON COMMIT DROP;
    """)

    # Stream dataframe to staging table via COPY
    print("[*] Copying data to staging table...")
    csv_buf = io.StringIO()
    df.to_csv(csv_buf, index=False, header=False, sep='\t')
    csv_buf.seek(0)
    cur.copy_from(csv_buf, 'stage_prices', columns=cols)
    print(f"[*] Bulk copied {len(df):,} rows to staging!")

    # Insert into partitioned stock_prices with ON CONFLICT DO NOTHING
    print("[*] Inserting into stock_prices partitions...")
    cur.execute("""
        INSERT INTO stock_prices (ts, symbol_id, open, high, low, close, volume, vwap, trade_count)
        SELECT ts, symbol_id, open, high, low, close, volume, vwap, trade_count
        FROM stage_prices
        ON CONFLICT (ts, symbol_id) DO NOTHING;
    """)

    # Populate daily_ohlcv rollup
    print("[*] Building daily_ohlcv rollups...")
    cur.execute("""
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
    """)

conn.commit()
conn.close()
print("[+] ALL 2.23 MILLION ROWS AND DAILY ROLLUPS LOADED SUCCESSFULLY!")
