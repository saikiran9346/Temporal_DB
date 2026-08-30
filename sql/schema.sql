-- ============================================================
-- TEMPORAL FINANCIAL DATABASE — SCHEMA v6
-- CSV-Streaming + TimescaleDB Benchmark Edition
--
-- CHANGES vs v5:
--   1. stock_prices now stores minute-level bars (not just daily).
--      Partitioning kept quarterly — same structure, finer data.
--   2. daily_ohlcv kept as-is for indicator queries (SMA, VWAP etc.)
--   3. NEW: stock_prices_tsdb — identical schema but WITHOUT our
--      custom indexes; TimescaleDB will manage its own hypertable
--      indexes.  Used ONLY for benchmark comparison.
--   4. NEW: ingestion_log — records each CSV batch insert with
--      timestamp and latency for dashboard/report use.
--   5. NEW: query_benchmark — stores query timing results from
--      both our DB and TimescaleDB for side-by-side comparison.
-- ============================================================

-- Extensions
CREATE EXTENSION IF NOT EXISTS btree_gist;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS pgcrypto;
-- TimescaleDB: enable if installed (won't error if not present)
-- CREATE EXTENSION IF NOT EXISTS timescaledb;

-- ============================================================
-- TABLE 1: symbols  (unchanged)
-- ============================================================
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

-- ============================================================
-- TABLE 2: users  (unchanged)
-- ============================================================
CREATE TABLE IF NOT EXISTS users (
    id              SERIAL PRIMARY KEY,
    username        VARCHAR(50) NOT NULL UNIQUE,
    email           VARCHAR(255) NOT NULL UNIQUE,
    password_hash   TEXT NOT NULL,
    wallet_balance  NUMERIC(14, 2) DEFAULT 100000.00,
    created_at      TIMESTAMPTZ DEFAULT NOW(),
    last_login      TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_users_username ON users (username);
CREATE INDEX IF NOT EXISTS idx_users_email    ON users (email);

-- ============================================================
-- TABLE 3: stock_prices  (OUR DB — quarter-partitioned, indexed)
-- NOW stores 1-minute bars from CSV simulation.
-- INSERT-ONLY, idempotent via ON CONFLICT DO NOTHING.
-- ============================================================
CREATE TABLE IF NOT EXISTS stock_prices (
    ts          TIMESTAMPTZ     NOT NULL,
    symbol_id   INT             NOT NULL REFERENCES symbols(id),
    open        NUMERIC(14, 4),
    high        NUMERIC(14, 4),
    low         NUMERIC(14, 4),
    close       NUMERIC(14, 4)  NOT NULL,
    volume      BIGINT          NOT NULL DEFAULT 0,
    vwap        NUMERIC(14, 4),
    trade_count INT,
    ingest_ts   TIMESTAMPTZ     DEFAULT NOW(),
    PRIMARY KEY (ts, symbol_id)
) PARTITION BY RANGE (ts);

-- Quarterly partitions (2023-2026)
CREATE TABLE IF NOT EXISTS prices_2023_q1 PARTITION OF stock_prices FOR VALUES FROM ('2023-01-01') TO ('2023-04-01');
CREATE TABLE IF NOT EXISTS prices_2023_q2 PARTITION OF stock_prices FOR VALUES FROM ('2023-04-01') TO ('2023-07-01');
CREATE TABLE IF NOT EXISTS prices_2023_q3 PARTITION OF stock_prices FOR VALUES FROM ('2023-07-01') TO ('2023-10-01');
CREATE TABLE IF NOT EXISTS prices_2023_q4 PARTITION OF stock_prices FOR VALUES FROM ('2023-10-01') TO ('2024-01-01');
CREATE TABLE IF NOT EXISTS prices_2024_q1 PARTITION OF stock_prices FOR VALUES FROM ('2024-01-01') TO ('2024-04-01');
CREATE TABLE IF NOT EXISTS prices_2024_q2 PARTITION OF stock_prices FOR VALUES FROM ('2024-04-01') TO ('2024-07-01');
CREATE TABLE IF NOT EXISTS prices_2024_q3 PARTITION OF stock_prices FOR VALUES FROM ('2024-07-01') TO ('2024-10-01');
CREATE TABLE IF NOT EXISTS prices_2024_q4 PARTITION OF stock_prices FOR VALUES FROM ('2024-10-01') TO ('2025-01-01');
CREATE TABLE IF NOT EXISTS prices_2025_q1 PARTITION OF stock_prices FOR VALUES FROM ('2025-01-01') TO ('2025-04-01');
CREATE TABLE IF NOT EXISTS prices_2025_q2 PARTITION OF stock_prices FOR VALUES FROM ('2025-04-01') TO ('2025-07-01');
CREATE TABLE IF NOT EXISTS prices_2025_q3 PARTITION OF stock_prices FOR VALUES FROM ('2025-07-01') TO ('2025-10-01');
CREATE TABLE IF NOT EXISTS prices_2025_q4 PARTITION OF stock_prices FOR VALUES FROM ('2025-10-01') TO ('2026-01-01');
CREATE TABLE IF NOT EXISTS prices_2026_h1 PARTITION OF stock_prices FOR VALUES FROM ('2026-01-01') TO ('2026-07-01');
CREATE TABLE IF NOT EXISTS prices_2026_h2 PARTITION OF stock_prices FOR VALUES FROM ('2026-07-01') TO ('2027-01-01');

-- Indexes on stock_prices
CREATE INDEX IF NOT EXISTS idx_prices_symbol_ts
    ON stock_prices (symbol_id, ts DESC);

CREATE INDEX IF NOT EXISTS idx_prices_covering
    ON stock_prices (symbol_id, ts DESC)
    INCLUDE (close, volume, vwap, high, low, open);

CREATE INDEX IF NOT EXISTS idx_prices_ts_brin
    ON stock_prices USING BRIN (ts) WITH (pages_per_range = 32);

CREATE INDEX IF NOT EXISTS idx_prices_high_volume
    ON stock_prices (symbol_id, ts)
    WHERE volume > 500000;

CREATE INDEX IF NOT EXISTS idx_prices_2026_h1_brin
    ON prices_2026_h1 USING BRIN (ts) WITH (pages_per_range = 16);

CREATE INDEX IF NOT EXISTS idx_prices_2026_h2_brin
    ON prices_2026_h2 USING BRIN (ts) WITH (pages_per_range = 16);

-- ============================================================
-- TABLE 3b: stock_prices_tsdb  (TIMESCALEDB COMPARISON TABLE)
-- Same schema but NO custom indexes — TimescaleDB manages its own.
-- After creating this table, run in psql:
--   SELECT create_hypertable('stock_prices_tsdb', 'ts',
--          chunk_time_interval => INTERVAL '1 week');
-- This is only needed if TimescaleDB extension is installed.
-- ============================================================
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
-- NOTE: Primary key intentionally omitted so TimescaleDB can
-- convert it to a hypertable without constraint conflict.

-- ============================================================
-- TABLE 4: daily_ohlcv  (pre-aggregated rollup — unchanged)
-- ============================================================
CREATE TABLE IF NOT EXISTS daily_ohlcv (
    trade_date      DATE            NOT NULL,
    symbol_id       INT             NOT NULL REFERENCES symbols(id),
    open            NUMERIC(14, 4),
    high            NUMERIC(14, 4),
    low             NUMERIC(14, 4),
    close           NUMERIC(14, 4)  NOT NULL,
    volume          BIGINT          NOT NULL DEFAULT 0,
    avg_vwap        NUMERIC(14, 4),
    sma_20          NUMERIC(14, 4),
    PRIMARY KEY (trade_date, symbol_id)
) PARTITION BY RANGE (trade_date);

CREATE TABLE IF NOT EXISTS daily_2023 PARTITION OF daily_ohlcv FOR VALUES FROM ('2023-01-01') TO ('2024-01-01');
CREATE TABLE IF NOT EXISTS daily_2024 PARTITION OF daily_ohlcv FOR VALUES FROM ('2024-01-01') TO ('2025-01-01');
CREATE TABLE IF NOT EXISTS daily_2025 PARTITION OF daily_ohlcv FOR VALUES FROM ('2025-01-01') TO ('2026-01-01');
CREATE TABLE IF NOT EXISTS daily_2026 PARTITION OF daily_ohlcv FOR VALUES FROM ('2026-01-01') TO ('2027-01-01');

CREATE INDEX IF NOT EXISTS idx_daily_symbol_date ON daily_ohlcv (symbol_id, trade_date DESC);
CREATE INDEX IF NOT EXISTS idx_daily_date_brin   ON daily_ohlcv USING BRIN (trade_date);

-- ============================================================
-- TABLE 5: trades + TABLE 6: holdings  (unchanged)
-- ============================================================
CREATE TABLE IF NOT EXISTS trades (
    id              SERIAL PRIMARY KEY,
    user_id         INT NOT NULL REFERENCES users(id),
    symbol_id       INT NOT NULL REFERENCES symbols(id),
    action          VARCHAR(4) NOT NULL CHECK (action IN ('BUY', 'SELL')),
    quantity        INT NOT NULL CHECK (quantity > 0),
    price_at_trade  NUMERIC(14, 4) NOT NULL,
    total_value     NUMERIC(14, 2) NOT NULL,
    traded_at       TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_trades_user   ON trades (user_id, traded_at DESC);
CREATE INDEX IF NOT EXISTS idx_trades_symbol ON trades (symbol_id);

CREATE TABLE IF NOT EXISTS holdings (
    id          SERIAL PRIMARY KEY,
    user_id     INT NOT NULL REFERENCES users(id),
    symbol_id   INT NOT NULL REFERENCES symbols(id),
    quantity    INT NOT NULL DEFAULT 0,
    avg_cost    NUMERIC(14, 4),
    updated_at  TIMESTAMPTZ DEFAULT NOW(),
    CONSTRAINT uq_user_symbol UNIQUE (user_id, symbol_id)
);
CREATE INDEX IF NOT EXISTS idx_holdings_user ON holdings (user_id);

-- ============================================================
-- TABLE 7: ingestion_log  (NEW)
-- Tracks each batch inserted from the CSV streamer.
-- ============================================================
CREATE TABLE IF NOT EXISTS ingestion_log (
    id              SERIAL PRIMARY KEY,
    batch_seq       INT         NOT NULL,        -- 1, 2, 3 … batch number
    symbol          VARCHAR(16),                  -- NULL = mixed batch
    rows_inserted   INT         NOT NULL,
    batch_ts_start  TIMESTAMPTZ NOT NULL,         -- earliest ts in batch
    batch_ts_end    TIMESTAMPTZ NOT NULL,         -- latest ts in batch
    insert_duration_ms  FLOAT   NOT NULL,         -- time to INSERT this batch
    logged_at       TIMESTAMPTZ DEFAULT NOW()
);

-- ============================================================
-- TABLE 8: query_benchmark  (NEW)
-- Stores timing results for our DB vs TimescaleDB queries.
-- Populated by the Jupyter benchmark notebook.
-- ============================================================
CREATE TABLE IF NOT EXISTS query_benchmark (
    id              SERIAL PRIMARY KEY,
    run_at          TIMESTAMPTZ DEFAULT NOW(),
    query_name      VARCHAR(100) NOT NULL,   -- e.g. "range_scan_30d_AAPL"
    db_type         VARCHAR(20)  NOT NULL,   -- "our_db" | "timescaledb"
    symbol          VARCHAR(16),
    date_from       DATE,
    date_to         DATE,
    rows_returned   INT,
    exec_ms         FLOAT        NOT NULL,   -- wall-clock ms
    plan_ms         FLOAT,                   -- from EXPLAIN ANALYZE (planning)
    exec_only_ms    FLOAT,                   -- from EXPLAIN ANALYZE (execution)
    notes           TEXT
);

-- ============================================================
-- TABLE 9: hourly_ohlcv
-- Pre-aggregated 1-hour rollup table for ultra-fast aggregated queries.
-- Eliminates live scanning of raw 1-minute partitioned tables.
-- ============================================================
CREATE TABLE IF NOT EXISTS hourly_ohlcv (
    hour_bucket     TIMESTAMPTZ     NOT NULL,
    symbol_id       INT             NOT NULL REFERENCES symbols(id),
    open            NUMERIC(14, 4),
    high            NUMERIC(14, 4),
    low             NUMERIC(14, 4),
    close           NUMERIC(14, 4)  NOT NULL,
    volume          BIGINT          NOT NULL DEFAULT 0,
    PRIMARY KEY (hour_bucket, symbol_id)
);
CREATE INDEX IF NOT EXISTS idx_hourly_symbol_hour ON hourly_ohlcv (symbol_id, hour_bucket DESC);

-- ============================================================
-- SEED: default tracked symbols
-- ============================================================
INSERT INTO symbols (symbol, name, exchange, asset_type) VALUES
  ('AAPL',  'Apple Inc.',              'NASDAQ', 'stock'),
  ('MSFT',  'Microsoft Corporation',   'NASDAQ', 'stock'),
  ('GOOGL', 'Alphabet Inc.',           'NASDAQ', 'stock'),
  ('TSLA',  'Tesla Inc.',              'NASDAQ', 'stock'),
  ('AMZN',  'Amazon.com Inc.',         'NASDAQ', 'stock'),
  ('NVDA',  'NVIDIA Corporation',      'NASDAQ', 'stock'),
  ('META',  'Meta Platforms Inc.',     'NASDAQ', 'stock'),
  ('SPY',   'SPDR S&P 500 ETF Trust',  'NYSE',   'etf')
ON CONFLICT DO NOTHING;
