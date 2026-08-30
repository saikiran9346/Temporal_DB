# Temporal DB v3 — Full Audit Report

## Quick Summary

Your v3 code is **mostly correct**. The architecture is solid:
real temporal table, proper partitioning, WebSocket broadcast,
correct insert-only logic. However there are **7 real bugs** found,
plus one serious schema mistake (partition gap).

---

## BUG 1 — `AttributeError: 'str' object has no attribute 'value'`
**File:** `jupyter/alpaca_ingester_final.ipynb` (original Cell 7, v2 version)  
**Severity:** CRASH — stream never starts

```python
# WRONG (v2 had this):
wss_client = StockDataStream(KEY, SECRET, feed='iex')

# CORRECT (v3 already fixes this, but double-check your file):
from alpaca.data.enums import DataFeed
wss_client = StockDataStream(KEY, SECRET, feed=DataFeed.IEX)
```

**Why it crashes:** alpaca-py internally calls `feed.value`. Python
strings don't have a `.value` attribute — only enum members do.

---

## BUG 2 — `RuntimeError: asyncio.run() cannot be called from a running event loop`
**File:** `jupyter/alpaca_ingester_final.ipynb` (Cell 7)  
**Severity:** CRASH — stream never starts in Jupyter

```python
# ADD THIS in Cell 2, BEFORE any alpaca imports:
import nest_asyncio
nest_asyncio.apply()   # patches asyncio to allow nested loops
```

**Why it crashes:** Jupyter runs its own asyncio event loop (IPykernel).
`wss_client.run()` internally calls `asyncio.run()`, which is not
allowed when a loop is already running.

---

## BUG 3 — f-string nested quotes crash on Python < 3.12
**File:** `jupyter/alpaca_ingester_final.ipynb` (Cell 6/7)  
**Severity:** CRASH at runtime when a bar arrives

```python
# WRONG — nested " inside ' f-string breaks Python < 3.12:
print(f'{status} [{bar.timestamp.strftime("%H:%M")}] ...')

# CORRECT — extract to variable first:
ts_str = bar.timestamp.strftime('%H:%M')
print(f'{status} [{ts_str}] ...')
```

---

## BUG 4 — `AttributeError: 'Bar' object has no attribute 'vwap'`
**File:** `jupyter/alpaca_ingester_final.ipynb` (insert_bar function)  
**Severity:** CRASH — every bar insert fails for IEX feed

```python
# WRONG:
vwap = float(bar.vwap) if bar.vwap else None

# CORRECT — IEX bars sometimes omit vwap and trade_count:
vwap_raw    = getattr(bar, 'vwap', None)
tc_raw      = getattr(bar, 'trade_count', None)
vwap        = float(vwap_raw) if vwap_raw is not None else None
trade_count = int(tc_raw)     if tc_raw  is not None else None
```

---

## BUG 5 — `process.exit(1)` on pool error kills the whole server
**File:** `backend/src/db.js`  
**Severity:** HIGH — server crashes on any transient DB connection drop

```javascript
// WRONG — kills Express on a single bad idle client:
pool.on("error", (err) => {
  console.error("Unexpected pool error:", err.message);
  process.exit(1);  // ← DO NOT DO THIS
});

// CORRECT — just log it; pool auto-replaces the client:
pool.on("error", (err) => {
  console.error("Pool error (client will be replaced):", err.message);
});
```

---

## BUG 6 — Dynamic `import()` inside trading route (wrong pattern)
**File:** `backend/src/routes/trading.js`  
**Severity:** MEDIUM — works by accident in Node.js, but wrong

```javascript
// WRONG — dynamic import inside async function re-imports on every request:
const client = await (await import("../db.js")).default.connect();

// CORRECT — static import at top of file:
import pool from "../db.js";
// ...later:
const client = await pool.connect();
```

---

## BUG 7 — WebSocket poll sends ALL rows since epoch on first run
**File:** `backend/src/wssBroadcaster.js`  
**Severity:** MEDIUM — on first connect, dumps potentially 100k+ rows

```javascript
// WRONG — starts from epoch (Jan 1, 1970) if no cursor exists:
const since = latestSeen[symbol] || new Date(0).toISOString();

// CORRECT — bound to last 24 hours max:
if (!latestSeen[symbol]) {
  latestSeen[symbol] = new Date(Date.now() - 24*60*60*1000).toISOString();
}
```

Also added `LIMIT 500` to the poll query to prevent flooding after downtime.

---

## SCHEMA BUG — `prices_2025_q3` covered 6 months, not 3
**File:** `sql/schema.sql`  
**Severity:** HIGH — wrong partition boundary means Q4 2025 data goes into a 6-month slab, breaking the temporal design

```sql
-- WRONG in v2/v3:
CREATE TABLE prices_2025_q3 PARTITION OF stock_prices
    FOR VALUES FROM ('2025-07-01') TO ('2026-01-01');  -- 6 months!

-- CORRECT:
CREATE TABLE prices_2025_q3 PARTITION OF stock_prices
    FOR VALUES FROM ('2025-07-01') TO ('2025-10-01');

CREATE TABLE prices_2025_q4 PARTITION OF stock_prices
    FOR VALUES FROM ('2025-10-01') TO ('2026-01-01');
```

---

## SCHEMA IMPROVEMENT — BRIN indexes on active partitions

BRIN indexes on the parent table are inherited but often don't help
within a partition for range scans. Explicit BRIN on active partitions
improves intraday query performance significantly:

```sql
CREATE INDEX idx_prices_2026_h1_brin
    ON prices_2026_h1 USING BRIN (ts) WITH (pages_per_range = 16);
```

---

## Files Changed

| File | What changed |
|------|-------------|
| `sql/schema.sql` | Fixed 2025 Q3/Q4 partition split; added BRIN on active partitions; improved `create_next_quarter_partition()` to also create index |
| `backend/src/db.js` | Removed `process.exit(1)` |
| `backend/src/routes/trading.js` | Fixed dynamic import bug |
| `backend/src/wssBroadcaster.js` | Fixed epoch cursor; added LIMIT 500; catchup returns 200 bars |
| `jupyter/alpaca_ingester_v3_fixed.ipynb` | All 4 Python bugs fixed; added partition proof cells |

---

## Files That Are CORRECT (no changes needed)

- `backend/server.js` — correct
- `backend/src/queries.js` — all SQL is good, indexes used correctly
- `backend/src/routes/auth.js` — correct
- `backend/src/routes/stocks.js` — correct
- `backend/src/routes/indicators.js` — correct
- `backend/src/middleware/auth.js` — correct
- `frontend/src/hooks/useLiveBars.js` — correct
- `frontend/src/components/CandlestickChart.jsx` — correct

---

## How to verify live ingestion is working

**In Jupyter:** Open a second tab, run Cell 8 (monitor_live).
You will see `NEW →` lines appearing every ~60 seconds during market hours.

**In psql:**
```sql
SELECT p.ts, s.symbol, p.close, p.volume
FROM stock_prices p
JOIN symbols s ON s.id = p.symbol_id
ORDER BY p.ts DESC
LIMIT 20;
```
You should see new rows with `ts` values from today, incrementing every minute.

**Partition proof:**
```sql
EXPLAIN (ANALYZE, FORMAT TEXT)
SELECT ts, close FROM stock_prices
WHERE symbol_id = 1 AND ts >= NOW() - INTERVAL '8 hours'
ORDER BY ts ASC;
```
The plan should say `prices_2026_h1` ONLY — not all 14 partitions.
That proves partition pruning is working correctly.
