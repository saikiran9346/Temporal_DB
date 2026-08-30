import io, os, time, statistics
from datetime import datetime, timezone
import pandas as pd
import psycopg2
import psycopg2.extras
from dotenv import load_dotenv

load_dotenv("backend/.env")

PG_CONFIG = dict(
    host     = "localhost",
    port     = 5432,
    dbname   = "csvdb",
    user     = "postgres",
    password = os.getenv("DB_PASSWORD", "@psk9346")
)

TSDB_DEFAULT_CONFIG = dict(
    host     = "localhost",
    port     = 5433,
    dbname   = "postgres",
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

print("[1/6] Connecting to TimescaleDB container on port 5433...")
conn_default = psycopg2.connect(**TSDB_DEFAULT_CONFIG)
conn_default.autocommit = True
with conn_default.cursor() as cur:
    cur.execute("SELECT 1 FROM pg_database WHERE datname = 'csvdb'")
    if not cur.fetchone():
        cur.execute("CREATE DATABASE csvdb;")
        print("      Created database 'csvdb' on TimescaleDB instance.")
conn_default.close()

print("[2/6] Setting up schema and hypertable on TimescaleDB (port 5433)...")
conn_tsdb = psycopg2.connect(**TSDB_CONFIG)
conn_tsdb.autocommit = True

with conn_tsdb.cursor() as cur:
    cur.execute("CREATE EXTENSION IF NOT EXISTS timescaledb;")
    
    # Recreate symbols table
    cur.execute("""
        CREATE TABLE IF NOT EXISTS symbols (
            id          SERIAL PRIMARY KEY,
            symbol      VARCHAR(16) NOT NULL,
            name        TEXT,
            exchange    VARCHAR(8),
            asset_type  VARCHAR(16) DEFAULT 'stock',
            created_at  TIMESTAMPTZ DEFAULT NOW(),
            CONSTRAINT uq_symbol_exchange UNIQUE (symbol, exchange)
        );
        CREATE INDEX IF NOT EXISTS idx_symbols_symbol ON symbols (symbol);
    """)
    
    # Recreate stock_prices_tsdb table
    cur.execute("""
        CREATE TABLE IF NOT EXISTS stock_prices_tsdb (
            ts          TIMESTAMPTZ     NOT NULL,
            symbol_id   INT             NOT NULL REFERENCES symbols(id),
            open        NUMERIC(14, 4),
            high        NUMERIC(14, 4),
            low         NUMERIC(14, 4),
            close       NUMERIC(14, 4)  NOT NULL,
            volume      BIGINT          NOT NULL DEFAULT 0,
            vwap        NUMERIC(14, 4),
            trade_count INT,
            ingest_ts   TIMESTAMPTZ     DEFAULT NOW()
        );
    """)
    
    # Convert to hypertable
    cur.execute("""
        SELECT create_hypertable(
            'stock_prices_tsdb',
            'ts',
            chunk_time_interval => INTERVAL '1 week',
            if_not_exists => TRUE
        );
    """)
    
    # Fair comparison index
    cur.execute("""
        CREATE INDEX IF NOT EXISTS idx_tsdb_symbol_ts
            ON stock_prices_tsdb (symbol_id, ts DESC);
    """)

print("      TimescaleDB hypertable 'stock_prices_tsdb' ready with 1-week chunk interval.")

print("[3/6] Migrating data from PostgreSQL (port 5432) to TimescaleDB (port 5433)...")
conn_pg = psycopg2.connect(**PG_CONFIG)
conn_pg.autocommit = False

# Copy symbols
with conn_pg.cursor() as cur_pg, conn_tsdb.cursor() as cur_ts:
    cur_pg.execute("SELECT id, symbol, name, exchange, asset_type, created_at FROM symbols ORDER BY id")
    syms = cur_pg.fetchall()
    psycopg2.extras.execute_values(
        cur_ts,
        "INSERT INTO symbols (id, symbol, name, exchange, asset_type, created_at) VALUES %s ON CONFLICT DO NOTHING",
        syms
    )

# Bulk copy stock_prices -> stock_prices_tsdb using COPY streaming
print("      Streaming 2.23M rows from stock_prices to TimescaleDB hypertable...")
t0 = time.time()
with conn_pg.cursor() as cur_pg, conn_tsdb.cursor() as cur_ts:
    cur_ts.execute("TRUNCATE TABLE stock_prices_tsdb;")
    
    # Use memory buffer stream via COPY (SELECT ...) TO STDOUT
    copy_buf = io.StringIO()
    cur_pg.copy_expert(
        "COPY (SELECT ts, symbol_id, open, high, low, close, volume, vwap, trade_count, ingest_ts FROM stock_prices) TO STDOUT WITH (FORMAT csv, DELIMITER '\t', NULL '')",
        copy_buf
    )
    copy_buf.seek(0)
    cur_ts.copy_expert(
        "COPY stock_prices_tsdb (ts, symbol_id, open, high, low, close, volume, vwap, trade_count, ingest_ts) FROM STDIN WITH (FORMAT csv, DELIMITER '\t', NULL '')",
        copy_buf
    )

t_mig = time.time() - t0
print(f"      Migrated data in {t_mig:.2f}s!")

print("[4/6] Verifying row counts and chunks...")
with conn_pg.cursor() as cur_pg, conn_tsdb.cursor() as cur_ts:
    cur_pg.execute("SELECT COUNT(*) FROM stock_prices")
    count_pg = cur_pg.fetchone()[0]
    
    cur_ts.execute("SELECT COUNT(*) FROM stock_prices_tsdb")
    count_tsdb = cur_ts.fetchone()[0]
    
    cur_ts.execute("SELECT hypertable_name, num_chunks FROM timescaledb_information.hypertables WHERE hypertable_name = 'stock_prices_tsdb'")
    hyper_info = cur_ts.fetchone()

print(f"      • PostgreSQL 5432 stock_prices rows:      {count_pg:,}")
print(f"      • TimescaleDB 5433 stock_prices_tsdb rows: {count_tsdb:,}")
print(f"      • TimescaleDB Chunks Created:              {hyper_info[1] if hyper_info else 'N/A'}")

print("\n[5/6] Running full 7-query benchmark suite (5 repeats per query)...")
print("=" * 80)

BENCHMARK_QUERIES = [
    (
        'range_scan_1d',
        """SELECT ts, open, high, low, close, volume
           FROM {table}
           JOIN symbols s ON s.id = symbol_id
           WHERE s.symbol = 'AAPL'
             AND ts >= '2026-04-13 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00'
           ORDER BY ts ASC""",
        {'symbol': 'AAPL', 'days': 1}
    ),
    (
        'range_scan_7d',
        """SELECT ts, open, high, low, close, volume
           FROM {table}
           JOIN symbols s ON s.id = symbol_id
           WHERE s.symbol = 'AAPL'
             AND ts >= '2026-04-07 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00'
           ORDER BY ts ASC""",
        {'symbol': 'AAPL', 'days': 7}
    ),
    (
        'range_scan_30d',
        """SELECT ts, open, high, low, close, volume
           FROM {table}
           JOIN symbols s ON s.id = symbol_id
           WHERE s.symbol = 'AAPL'
             AND ts >= '2026-03-15 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00'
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
             AND ts >= '2026-03-15 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00'
           GROUP BY hour
           ORDER BY hour ASC""",
        {'symbol': 'AAPL', 'days': 30}
    ),
    (
        'multi_symbol_latest',
        """SELECT DISTINCT ON (symbol_id)
               symbol_id, ts, close, volume
           FROM {table}
           WHERE ts >= '2026-04-01 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00'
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
           WHERE ts >= '2026-03-15 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00'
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
             AND ts >= '2026-04-07 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00'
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

# Clear query_benchmark table on port 5432
with conn_pg.cursor() as cur:
    cur.execute("TRUNCATE TABLE query_benchmark RESTART IDENTITY;")
conn_pg.commit()

results = []

for qname, sql_tmpl, params in BENCHMARK_QUERIES:
    # 1. Run on our_db (PostgreSQL 5432)
    sql_pg = sql_tmpl.format(table="stock_prices")
    med_pg, rows_pg = run_query_timed(conn_pg, sql_pg, REPEATS)
    plan_pg, exec_pg, _ = run_explain_analyze(conn_pg, sql_pg)
    
    # 2. Run on timescaledb (TimescaleDB 5433)
    sql_ts = sql_tmpl.format(table="stock_prices_tsdb")
    med_ts, rows_ts = run_query_timed(conn_tsdb, sql_ts, REPEATS)
    plan_ts, exec_ts, _ = run_explain_analyze(conn_tsdb, sql_ts)
    
    symbol = params.get('symbol', None)
    
    # Insert both into query_benchmark on port 5432
    with conn_pg.cursor() as cur:
        cur.execute(INSERT_BENCH, (qname, 'our_db', symbol, rows_pg, round(med_pg, 3), round(plan_pg, 3), round(exec_pg, 3), f"median of {REPEATS} runs"))
        cur.execute(INSERT_BENCH, (qname, 'timescaledb', symbol, rows_ts, round(med_ts, 3), round(plan_ts, 3), round(exec_ts, 3), f"median of {REPEATS} runs"))
    conn_pg.commit()
    
    speedup = med_pg / med_ts if med_ts > 0 else 1.0
    if speedup > 1.05:
        winner = f"TimescaleDB {speedup:.2f}x faster"
    elif speedup < 0.95:
        winner = f"Our DB {1/speedup:.2f}x faster"
    else:
        winner = "Tie (~1.0x)"
        
    results.append({
        'Query': qname,
        'Our DB (ms)': round(med_pg, 2),
        'TimescaleDB (ms)': round(med_ts, 2),
        'Speedup Ratio': f"{speedup:.2f}x",
        'Winner': winner,
        'Rows': rows_pg
    })
    print(f"  {qname:<22} | Our DB: {med_pg:>6.2f} ms | TimescaleDB: {med_ts:>6.2f} ms | Winner: {winner}")

print("\n[6/6] Final Persisted Rows in query_benchmark Table:")
print("=" * 80)
with conn_pg.cursor() as cur:
    cur.execute("SELECT id, query_name, db_type, symbol, rows_returned, exec_ms, plan_ms, exec_only_ms FROM query_benchmark ORDER BY id ASC")
    db_rows = cur.fetchall()
df_db = pd.DataFrame(db_rows, columns=['id', 'query_name', 'db_type', 'symbol', 'rows_returned', 'exec_ms', 'plan_ms', 'exec_only_ms'])
print(df_db.to_string(index=False))

print("\n" + "=" * 80)
print("SIDE-BY-SIDE COMPARISON TABLE (Table 5 Replica):")
df_comp = pd.DataFrame(results)
print(df_comp.to_string(index=False))

conn_pg.close()
conn_tsdb.close()
