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

```
                              ┌───────────────────────────────────────────────────┐
                              │                 TemporalDB Flow                   │
                              └───────────────────────────────────────────────────┘
                                                        │
          ┌─────────────────────────────────────────────┴─────────────────────────────────────────────┐
          ▼                                                                                           ▼
  ┌───────────────┐                                                                           ┌───────────────┐
  │ CSV Streamer  │ ──(Streaming 1-Min Bars)──► ┌───────────────────────────────────────┐ ──► │  Node.js API  │
  │ / Live Feed   │                            │       PostgreSQL 18 (csvdb)           │     │  & WebSocket  │
  └───────────────┘                            │  ├── 14 Quarterly Partitions          │     └───────┬───────┘
                                               │  ├── Covering B-Tree Leaf Indexes     │             │
                                               │  ├── Pre-Aggregated Rollup Tables     │             │ (Live Push)
                                               │  └── LATERAL Skip-Scan Queries        │             ▼
                                               └───────────────────────────────────────┘     ┌───────────────┐
                                                                                             │ React Trading │
                                                                                             │   Dashboard   │
                                                                                             └───────────────┘
```

---

## 🏛️ Architectural Highlights

### 1. Multi-Tiered Time-Series Partitioning
* **`stock_prices`**: Range-partitioned by timestamp (`ts`) into 14 quarterly child tables from 2023 to 2026 (`prices_2023_q1` through `prices_2026_h2`). Enables static and run-time partition pruning.
* **Covering B-Tree Indexes (`idx_prices_covering`)**: Implements `INCLUDE (open, high, low, close, volume, vwap)` allowing index-only scans without accessing the heap table blocks.

### 2. Pre-Aggregated Multi-Resolution Rollups
* **`daily_ohlcv`**: Automatically aggregated daily candles powering 1M, 3M, 6M, and 1Y historical views.
* **`hourly_ohlcv`**: Dedicated 1-hour rollup table eliminating live group-by aggregation bottlenecks across millions of raw 1-minute records.

### 3. Sub-Millisecond Query Optimizations
* **LATERAL Index-Skip Scans (`multi_symbol_latest_v2`)**: Replaced slow `DISTINCT ON` scans with `CROSS JOIN LATERAL` single-row seeks, executing in **0.75 ms** across all tracked equities.

---

## 📊 Benchmark Suite & Empirical Results

All benchmarks were evaluated across **2,230,800 rows** over **5 independent passes** (each computing the median of 5 internal runs = **25 timed executions per query**).

### 🏆 Large-Scale Benchmark Comparison (2.23 Million Rows)

| Query Type | Query Name | Symbol | Rows Returned | Baseline PostgreSQL | TimescaleDB Hypertable | Optimized TemporalDB (v2) | Winner | Performance Edge |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Range Scan** | `range_scan_1d` | `AAPL` | 390 | **2.40 ± 0.82 ms** | 4.03 ± 1.56 ms | — | 🟢 **TemporalDB** | **1.68× faster** |
| **Range Scan** | `range_scan_7d` | `AAPL` | 1,950 | **5.23 ± 0.84 ms** | 6.08 ± 0.68 ms | — | 🟢 **TemporalDB** | **1.16× faster** |
| **Range Scan** | `range_scan_30d` | `AAPL` | 8,190 | **18.62 ± 0.72 ms** | 20.70 ± 2.58 ms | — | 🟢 **TemporalDB** | **1.11× faster** |
| **Period Agg** | `hourly_agg_30d` | `AAPL` | 147 | 9.75 ± 0.97 ms | 11.13 ± 4.23 ms | **0.64 ± 0.09 ms** *(Rollup)* | 🟢 **TemporalDB (v2)** | **17.4× faster** |
| **Multi-Symbol** | `multi_symbol_latest` | `ALL` | 8 | 3.47 ± 0.56 ms | 1.10 ± 0.22 ms | **0.89 ± 0.14 ms** *(LATERAL)* | 🟢 **TemporalDB (v2)** | **1.24× faster** |
| **Full Agg** | `all_symbols_30d_agg` | `ALL` | 8 | 43.29 ± 15.01 ms | 12.32 ± 0.91 ms | **0.54 ± 0.03 ms** *(Rollup)* | 🟢 **TemporalDB (v2)** | **22.8× faster** |
| **Window Func** | `rolling_vwap_window` | `NVDA` | 1,950 | **4.97 ± 0.26 ms** | 6.63 ± 0.83 ms | — | 🟢 **TemporalDB** | **1.33× faster** |

---

### ⚖️ Small-Scale vs. Large-Scale Performance Dynamics

Comparing behavior at **Small Scale (~1,000 rows, 6 months of daily data)** vs **Large Scale (2.23 Million 1-minute rows)**:

| Query Pattern | Small Scale (~1K Rows) Winner | Small Scale Speedup | Large Scale (2.23M Rows) Winner | Large Scale Speedup |
| :--- | :--- | :--- | :--- | :--- |
| **Single-Ticker Range Scans** | 🟢 **TemporalDB** | **1.9× – 3.0× faster** | 🟢 **TemporalDB** | **1.1× – 1.7× faster** |
| **Multi-Symbol Latest Price** | 🟢 **TemporalDB** | **4.1× faster** | 🟢 **TemporalDB (v2)** | **1.2× – 3.9× faster** |
| **30-Day Multi-Symbol Aggregates** | 🟢 **TemporalDB** | **3.3× faster** | 🟢 **TemporalDB (v2)** | **22.8× faster** |

> **Key Engineering Insight**: On smaller datasets (~1K rows), vanilla PostgreSQL outperforms TimescaleDB by **2×–4×** because hypertable catalog routing introduces constant overhead on single-page queries. At large scale (2.23M rows), pre-aggregated rollups and covering indexes allow custom PostgreSQL to outperform TimescaleDB chunk aggregation by up to **22.8×**.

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
