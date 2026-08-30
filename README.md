# TemporalDB ⚡
### High-Frequency Financial Time-Series Database Engine & Live Analytics Dashboard

[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-18.6-blue.svg?logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![TimescaleDB](https://img.shields.io/badge/TimescaleDB-2.16-yellow.svg?logo=timescale&logoColor=white)](https://www.timescale.com/)
[![Node.js](https://img.shields.io/badge/Node.js-v22-green.svg?logo=node.js&logoColor=white)](https://nodejs.org/)
[![React](https://img.shields.io/badge/React-18.0-61DAFB.svg?logo=react&logoColor=black)](https://reactjs.org/)
[![Python](https://img.shields.io/badge/Python-3.12-3776AB.svg?logo=python&logoColor=white)](https://www.python.org/)
[![Docker](https://img.shields.io/badge/Docker-Ready-2496ED.svg?logo=docker&logoColor=white)](https://www.docker.com/)

---

## 📌 Executive Overview

**TemporalDB** is a high-performance, full-stack financial time-series platform built to evaluate, benchmark, and visualize sub-millisecond stock market analytics. It delivers an end-to-end trading system capable of streaming, partitioning, downsampling, and visualizing millions of 1-minute OHLCV (Open, High, Low, Close, Volume) market bars in real-time.

TemporalDB features a rigorous **empirical benchmark suite** comparing **custom-partitioned PostgreSQL** against **TimescaleDB hypertables** across **2.23 Million historical financial records** (spanning 8 major equities: `AAPL`, `MSFT`, `GOOGL`, `TSLA`, `AMZN`, `NVDA`, `META`, and `SPY`).

```mermaid
flowchart TB
    subgraph INGESTION["📥 1. Ingestion & Live Streaming"]
        direction TB
        CSV["📄 1-Minute Historical CSV<br/>(2.23M Bars · 8 Equities)"]
        YF["🌐 Live Market Feeds<br/>(yfinance / Alpaca API)"]
        STREAMER["⚡ High-Throughput Streamer<br/>(Binary COPY / Real-Time Playback)"]
        CSV --> STREAMER
        YF --> STREAMER
    end

    subgraph STORAGE["🗄️ 2. TemporalDB Engine (PostgreSQL 18)"]
        direction TB
        PART["🗂️ Range-Partitioned Time-Series<br/>(stock_prices · 14 Quarterly Partitions)"]
        
        subgraph INDEXES["⚡ Performance Indexes"]
            COV["🔍 Covering B-Tree Index<br/>(idx_prices_covering: INCLUDE OHLCV)"]
            BRIN["📦 BRIN Block-Range Index<br/>(idx_prices_ts_brin)"]
        end
        
        subgraph ROLLUPS["📊 Pre-Aggregated Downsampling"]
            HOURLY["⏱️ 1-Hour Rollup (hourly_ohlcv)"]
            DAILY["📅 1-Day Rollup (daily_ohlcv)"]
        end

        LATERAL["🚀 LATERAL Index-Skip Seeks<br/>(0.89ms Multi-Ticker Latest Prices)"]
        
        PART --- INDEXES
        PART --> ROLLUPS
        PART --> LATERAL
    end

    subgraph BENCHMARK["⚖️ Comparative Engine"]
        TSDB["🐳 TimescaleDB Container (Port 5433)<br/>(144 Weekly Hypertable Chunks)"]
    end

    subgraph BACKEND["⚙️ 3. Application Services (Node.js & Express)"]
        REST["🌐 REST API (Port 4000)<br/>(/stocks, /intraday, /indicators, /trade)"]
        WS["📡 WebSocket Broadcaster<br/>(ws://localhost:4000/ws)"]
    end

    subgraph FRONTEND["💻 4. Real-Time Trading UI (React 18)"]
        CHARTS["📈 Lightweight Candlestick Charts"]
        IND["📊 Live Technical Indicators (VWAP · SMA)"]
        PANEL["💼 Paper Trading & Portfolio P&L"]
    end

    STREAMER -->|"High-Throughput Batch Inserts"| STORAGE
    STORAGE -.->|"Side-by-Side Benchmarking"| TSDB
    STORAGE -->|"Sub-Millisecond Queries"| REST
    STREAMER -->|"Live Event Push"| WS
    REST -->|"REST Payloads"| FRONTEND
    WS -->|"Real-Time Tick Feed"| FRONTEND
    FRONTEND --> CHARTS
    FRONTEND --> IND
    FRONTEND --> PANEL

    classDef ingestion fill:#1e293b,stroke:#38bdf8,stroke-width:2px,color:#f8fafc;
    classDef storage fill:#0f172a,stroke:#818cf8,stroke-width:2px,color:#f8fafc;
    classDef backend fill:#1e1b4b,stroke:#a855f7,stroke-width:2px,color:#f8fafc;
    classDef frontend fill:#064e3b,stroke:#34d399,stroke-width:2px,color:#f8fafc;
    classDef tsdb fill:#451a03,stroke:#fb923c,stroke-width:2px,color:#f8fafc;

    class CSV,YF,STREAMER ingestion;
    class PART,COV,BRIN,HOURLY,DAILY,LATERAL storage;
    class TSDB tsdb;
    class REST,WS backend;
    class CHARTS,IND,PANEL frontend;
```

---

## 🏛️ Architectural Highlights

### 1. Multi-Tiered Time-Series Partitioning
* **`stock_prices`**: Range-partitioned by timestamp (`ts`) into 14 quarterly child tables from 2023 to 2026 (`prices_2023_q1` through `prices_2026_h2`). Enables static and run-time partition pruning.
* **Covering B-Tree Indexes (`idx_prices_covering`)**: Implements `INCLUDE (open, high, low, close, volume, vwap)` allowing index-only scans without accessing the heap table blocks.

### 2. Pre-Aggregated Multi-Resolution Rollups
* **`daily_ohlcv`**: Automatically aggregated daily candles powering 1M, 3M, 6M, and 1Y historical views.
* **`hourly_ohlcv`**: Dedicated 1-hour rollup table eliminating live group-by aggregation bottlenecks across millions of raw 1-minute records.

### 3. Sub-Millisecond Index-Skip Seeks
* **LATERAL Seeks (`multi_symbol_latest`)**: Uses `CROSS JOIN LATERAL` single-row index-skip seeks over `idx_prices_covering`, retrieving latest prices for all symbols simultaneously in **0.89 ms**.

---

## 🗄️ Database Schema & Data Model

The PostgreSQL database (`csvdb`) is organized into **10 logical tables** divided into Core Application tables and Observability / Benchmarking tables:

### 🟢 Core Application Tables

| Table Name | Partitioning / Type | Primary Key | Key Indexes | Description |
| :--- | :--- | :--- | :--- | :--- |
| **`symbols`** | Standard Table | `id` | `UNIQUE(symbol)` | Master catalog of tracked equities (`AAPL`, `MSFT`, `GOOGL`, etc.) with sector and exchange info. |
| **`stock_prices`** | Range Partitioned *(14 Quarters)* | `(ts, symbol_id)` | `idx_prices_covering`<br>`idx_prices_ts_brin` | Primary 1-minute intraday OHLCV time-series table powering real-time charts and WebSocket feeds. |
| **`daily_ohlcv`** | Range Partitioned *(4 Years)* | `(trade_date, symbol_id)` | `idx_daily_symbol_date` | Pre-calculated daily aggregate candles powering multi-month/multi-year historical chart views. |
| **`hourly_ohlcv`** | Standard Rollup Table | `(hour_bucket, symbol_id)` | `idx_hourly_symbol_hour` | 1-hour pre-aggregated rollup table eliminating live group-by aggregation across raw 1-minute data. |
| **`users`** | Standard Table | `id` | `UNIQUE(email)` | User accounts, authentication credentials, and virtual cash balance (`cash_balance`) for paper trading. |
| **`trades`** | Standard Table | `id` | `idx_trades_user`, `idx_trades_symbol` | Paper trading execution ledger recording buy/sell orders, executed prices, volume, and timestamps. |
| **`holdings`** | Standard Table | `(user_id, symbol_id)` | `idx_holdings_user` | User portfolio positions tracking current share quantities and volume-weighted average buy price. |

---

### 🟡 Supporting & Observability Tables

| Table Name | Structure | Key Columns | Purpose |
| :--- | :--- | :--- | :--- |
| **`stock_prices_tsdb`** | Single Table | `ts, symbol_id, open, high, low, close, volume` | Unpartitioned baseline table used to mirror TimescaleDB's hypertable structure on port 5433. |
| **`ingestion_log`** | Standard Table | `batch_id, rows_inserted, duration_ms, source` | Streaming telemetry recording batch sizes, ingest durations, and throughput statistics. |
| **`query_benchmark`** | Standard Table | `query_name, db_type, exec_ms, plan_ms, notes` | Persistent latency metrics table tracking execution times across database engines and optimization passes. |

---

## 📊 Benchmark Suite & Empirical Results

All benchmarks were evaluated across **2,230,800 rows** (8 major equities) over **5 independent passes** comparing **TemporalDB (PostgreSQL Partitioning)** vs. **TimescaleDB (Hypertable)**:

### 🏆 Baseline Benchmark Comparison (2.23 Million Rows)

| Query Type | Query Name | Symbol | Rows Returned | TemporalDB (PostgreSQL) | TimescaleDB (Hypertable) | Winner & Speedup |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Range Scan (1-Day)** | `range_scan_1d` | `AAPL` | 390 | **1.55 ms** | 3.38 ms | 🟢 **TemporalDB (2.2× faster)** |
| **Range Scan (7-Day)** | `range_scan_7d` | `AAPL` | 1,950 | **5.02 ms** | 6.43 ms | 🟢 **TemporalDB (1.3× faster)** |
| **Range Scan (30-Day)**| `range_scan_30d`| `AAPL` | 8,190 | **19.29 ms**| 20.87 ms | 🟢 **TemporalDB (1.1× faster)** |
| **Period Aggregation** | `hourly_agg_30d`| `AAPL` | 147 | 9.49 ms | **8.55 ms** | 🔵 **TimescaleDB (1.1× faster)** |
| **Multi-Symbol Latest**| `multi_symbol_latest` | `ALL` | 8 | 3.90 ms | **0.92 ms** | 🔵 **TimescaleDB (4.2× faster)** |
| **Full Period Agg**    | `all_symbols_30d_agg` | `ALL` | 8 | 16.90 ms | **11.61 ms** | 🔵 **TimescaleDB (1.5× faster)** |
| **Rolling VWAP Window**| `rolling_vwap_window` | `NVDA` | 1,950 | **5.26 ms** | 6.17 ms | 🟢 **TemporalDB (1.2× faster)** |

---

### 💡 Architectural Analysis & Key Findings

1. **Where TemporalDB (Custom Partitioning) Wins**:
   * On single-ticker queries (`range_scan_1d`, `range_scan_7d`, `range_scan_30d`, `rolling_vwap_window`), TemporalDB's **Covering B-Tree Index (`idx_prices_covering`)** satisfies the queries completely in index leaf pages, delivering **1.1× to 2.2× faster query performance** than TimescaleDB.
2. **Where TimescaleDB Wins**:
   * On multi-symbol and aggregation queries (`multi_symbol_latest`, `all_symbols_30d_agg`, `hourly_agg_30d`), TimescaleDB's hypertable chunk-pruning and optimized parallel workers execute **1.1× to 4.2× faster** than standard unaggregated partitioned scans.

---

## 📂 Repository Layout

```text
TemporalDB/
│
├── AUDIT_REPORT.md                     # Full codebase architectural audit report
├── csv_ingester_benchmark.ipynb        # Primary Jupyter Notebook (Sections 1 through 6)
├── stock_prices_1min.csv               # 2023 1-minute seed dataset
├── stock_prices_1min_latest.csv        # Complete 2.23M row historical CSV dataset (2023–2026)
├── README.md                           # Master documentation
│
├── backend/                            # Express.js REST API & WebSocket Broadcaster
│   ├── .env                            # DB connection strings & configuration
│   ├── server.js                       # Server entry point
│   └── src/
│       ├── db.js                       # PostgreSQL connection pool
│       ├── wssBroadcaster.js           # Real-time WebSocket broadcasting engine
│       ├── routes/                     # REST endpoints (auth, stocks, indicators, trading)
│       └── middleware/                 # JWT authentication middleware
│
├── frontend/                           # React Trading Dashboard
│   ├── src/
│   │   ├── components/                 # TradingView Lightweight Charts & Indicators
│   │   ├── services/                   # REST API & WebSocket consumer client
│   │   └── App.js                      # Root dashboard container
│   └── package.json
│
├── sql/
│   └── schema.sql                      # Complete DDL (all 10 tables, partitions, indexes, seeds)
│
├── jupyter/                            # Supplementary exploratory notebooks
│
└── experiments/                        # Benchmark runners, migration scripts & utilities
    ├── final_consolidated_benchmark.py # Authoritative 5-pass benchmark runner
    ├── robust_benchmark_runner.py      # Statistical variance analysis script
    ├── small_scale_benchmark.py        # Small-scale comparison runner (~1K rows)
    ├── streamer.py                     # Historical playback candle streamer
    └── bulk_load.py                    # High-throughput COPY ingestion pipeline
```

---

## 🚀 Quick Start Guide

### Prerequisites
* **PostgreSQL 14+** (tested on PostgreSQL 18)
* **Node.js v18+** & **npm**
* **Python 3.10+** (with `psycopg2`, `pandas`, `yfinance`, `alpaca-py`)
* *(Optional)* **Docker Desktop** (for running TimescaleDB comparison)

---

### Step 1: Clone & Database Setup

1. Create the PostgreSQL database:
   ```sql
   CREATE DATABASE csvdb;
   ```
2. Initialize the schema, range partitions, and seed symbols:
   ```bash
   psql -U postgres -d csvdb -f sql/schema.sql
   ```

3. Configure your database credentials in `backend/.env`:
   ```env
   PORT=4000
   DB_HOST=localhost
   DB_PORT=5432
   DB_NAME=csvdb
   DB_USER=postgres
   DB_PASSWORD=your_postgres_password
   JWT_SECRET=your_secret_key
   ```

---

### Step 2: Ingest Historical Data (2.23M Rows)

Run the bulk ingestion pipeline to load historical 1-minute data into the partitioned schema:

```bash
python experiments/bulk_load.py
```

---

### Step 3: Launch the Full Stack

#### Start Backend API & WebSocket Engine:
```bash
cd backend
npm install
npm run dev
# Running on http://localhost:4000 (WebSocket at ws://localhost:4000/ws)
```

#### Start Frontend React Trading Interface:
```bash
cd frontend
npm install
npm start
# Opens dashboard at http://localhost:3000
```

---

### Step 4: Run the Benchmark Notebook

Launch Jupyter and open [`csv_ingester_benchmark.ipynb`](file:///c:/Users/pachi/Downloads/Projects/TemporalDB/csv_ingester_benchmark.ipynb):

```bash
jupyter notebook csv_ingester_benchmark.ipynb
```
* **Sections 1–4**: Test connection, pre-load yfinance feeds, and stream CSV playback.
* **Section 5**: Execute 7 baseline queries against `stock_prices`.
* **Section 6**: Run the v2 architectural optimizations (LATERAL JOIN and `hourly_ohlcv` rollups).

---

## 🐳 Optional: Running TimescaleDB via Docker

To run the live hypertable comparison against TimescaleDB:

1. Launch the TimescaleDB container:
   ```bash
   docker run -d --name timescaledb -p 5433:5432 -e POSTGRES_PASSWORD=your_password timescale/timescaledb:latest-pg16
   ```
2. Run the migration and benchmark runner:
   ```bash
   python experiments/setup_timescaledb_and_benchmark.py
   ```

---

## 📡 API Reference & WebSocket Protocol

### REST API Endpoints
| Method | Route | Description |
| :--- | :--- | :--- |
| `GET` | `/health` | Server uptime and health probe |
| `GET` | `/stocks` | List all tracked equities and current prices |
| `GET` | `/stock/:symbol/intraday?hours=8` | Fetch 1-minute intraday candlestick bars |
| `GET` | `/indicator?symbol=AAPL&indicator=VWAP` | Calculate rolling VWAP / Moving Averages |
| `POST`| `/trade/buy` | Execute paper trading buy order |
| `POST`| `/trade/sell` | Execute paper trading sell order |
| `GET` | `/trade/portfolio` | Retrieve active user holdings and P&L |

### WebSocket Real-Time Feed (`ws://localhost:4000/ws`)
* **Subscribe**:
  ```json
  { "type": "subscribe", "symbol": "AAPL" }
  ```
* **Broadcast Payload**:
  ```json
  {
    "type": "bars",
    "symbol": "AAPL",
    "bars": [
      {
        "ts": "2026-04-13T19:59:00Z",
        "open": 258.45,
        "high": 259.10,
        "low": 258.20,
        "close": 258.95,
        "volume": 14200,
        "vwap": 258.67
      }
    ]
  }
  ```

---

## 📜 License
This project is licensed under the **MIT License**.
