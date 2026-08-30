// src/queries.js  — v6 (CSV streaming / minute-level bars)
//
// CHANGED: GET_INTRADAY_BARS now returns the last N minutes from
//          stock_prices (which now holds 1-minute CSV bars), not just
//          the "last session".  The frontend can request 1h / 4h / 1D
//          worth of 1-minute candles.
//
// CHANGED: GET_PRICE_HISTORY still hits daily_ohlcv for multi-day views.
//
// NEW: GET_MINUTE_BARS — returns raw 1-min bars for a specific symbol
//      over a given time window (used by intraday endpoint).
//
// NEW: GET_LATEST_INGEST_TS — returns the most recently inserted ts
//      across ALL symbols.  wssBroadcaster polls this to detect new data.
//
// UNCHANGED: all paper-trading, indicator, and symbol queries.

// ── Symbols ──────────────────────────────────────────────────
export const GET_ALL_SYMBOLS = `
  SELECT id, symbol, name, exchange, asset_type
  FROM   symbols
  ORDER  BY symbol
`;

export const GET_SYMBOL_BY_NAME = `
  SELECT id, symbol, name, exchange, asset_type
  FROM   symbols
  WHERE  symbol = UPPER($1)
`;

// ── Price history (daily rollup — for multi-day charts) ──────
// Used by CandlestickChart when range > 1 day.
export const GET_PRICE_HISTORY = `
  SELECT
    d.trade_date  AS ts,
    d.open,
    d.high,
    d.low,
    d.close,
    d.volume,
    d.avg_vwap    AS vwap
  FROM   daily_ohlcv d
  JOIN   symbols     s ON s.id = d.symbol_id
  WHERE  s.symbol    = UPPER($1)
    AND  d.trade_date BETWEEN $2::DATE AND $3::DATE
  ORDER  BY d.trade_date ASC
`;

// ── Intraday 1-minute bars (NEW for CSV streaming) ──────────
// Returns the last $2 hours of minute bars from stock_prices.
// $2 = hours (default 8 = full simulated day)
// The frontend treats these as raw 1-min candles and can aggregate
// them into 5m / 15m / 1H in the browser (see CandlestickChart.jsx).
export const GET_INTRADAY_BARS = `
  SELECT
    p.ts,
    p.open,
    p.high,
    p.low,
    p.close,
    p.volume,
    p.vwap
  FROM   stock_prices p
  JOIN   symbols      s ON s.id = p.symbol_id
  WHERE  s.symbol = UPPER($1)
    AND  p.ts >= (
           -- Find the latest bar for this symbol, then go back N hours
           SELECT MAX(ts) - ($2 || ' hours')::INTERVAL
           FROM   stock_prices p2
           JOIN   symbols      s2 ON s2.id = p2.symbol_id
           WHERE  s2.symbol = UPPER($1)
         )
  ORDER  BY p.ts ASC
`;

// ── Latest single bar from raw ticks ────────────────────────
export const GET_LATEST_TICK = `
  SELECT
    p.ts,
    p.open,
    p.high,
    p.low,
    p.close,
    p.volume,
    p.vwap
  FROM   stock_prices p
  JOIN   symbols      s ON s.id = p.symbol_id
  WHERE  s.symbol = UPPER($1)
  ORDER  BY p.ts DESC
  LIMIT  1
`;

// ── Latest insertion timestamp across all symbols ────────────
// wssBroadcaster uses this to efficiently detect new CSV batches
// without scanning the whole table.
export const GET_LATEST_INGEST_TS = `
  SELECT MAX(ingest_ts) AS latest_ingest
  FROM   stock_prices
`;

// ── Bars inserted after a given ingest_ts ────────────────────
// Used by wssBroadcaster to push only newly inserted bars.
export const GET_BARS_BY_INGEST_TS = `
  SELECT
    p.ts,
    s.symbol,
    p.open,
    p.high,
    p.low,
    p.close,
    p.volume,
    p.vwap
  FROM   stock_prices p
  JOIN   symbols      s ON s.id = p.symbol_id
  WHERE  p.ingest_ts > $1::TIMESTAMPTZ
  ORDER  BY p.ts ASC
  LIMIT  2000
`;

// ── Bars since a specific ts (for WebSocket catch-up) ────────
export const GET_BARS_SINCE = `
  SELECT
    p.ts,
    p.open,
    p.high,
    p.low,
    p.close,
    p.volume,
    p.vwap
  FROM   stock_prices p
  JOIN   symbols      s ON s.id = p.symbol_id
  WHERE  s.symbol = UPPER($1)
    AND  p.ts > $2::TIMESTAMPTZ
  ORDER  BY p.ts ASC
`;

// ── SMA ──────────────────────────────────────────────────────
export const GET_SMA = `
  SELECT
    d.trade_date AS ts,
    d.close,
    ROUND(
      AVG(d.close) OVER (
        PARTITION BY d.symbol_id
        ORDER BY d.trade_date
        ROWS BETWEEN ($3::INT - 1) PRECEDING AND CURRENT ROW
      )::NUMERIC, 4
    ) AS sma
  FROM   daily_ohlcv d
  JOIN   symbols     s ON s.id = d.symbol_id
  WHERE  s.symbol    = UPPER($1)
    AND  d.trade_date BETWEEN $2::DATE AND CURRENT_DATE
  ORDER  BY d.trade_date ASC
`;

// ── VWAP ─────────────────────────────────────────────────────
export const GET_VWAP = `
  SELECT
    d.trade_date AS ts,
    d.close,
    ROUND(
      SUM(d.close * d.volume) OVER (
        PARTITION BY d.symbol_id
        ORDER BY d.trade_date
        ROWS BETWEEN ($3::INT - 1) PRECEDING AND CURRENT ROW
      )::NUMERIC
      /
      NULLIF(
        SUM(d.volume) OVER (
          PARTITION BY d.symbol_id
          ORDER BY d.trade_date
          ROWS BETWEEN ($3::INT - 1) PRECEDING AND CURRENT ROW
        ), 0
      ), 4
    ) AS vwap
  FROM   daily_ohlcv d
  JOIN   symbols     s ON s.id = d.symbol_id
  WHERE  s.symbol    = UPPER($1)
    AND  d.trade_date BETWEEN $2::DATE AND CURRENT_DATE
  ORDER  BY d.trade_date ASC
`;

// ── Volatility ───────────────────────────────────────────────
export const GET_VOLATILITY = `
  WITH returns AS (
    SELECT
      trade_date,
      symbol_id,
      close,
      LN(close / NULLIF(
        LAG(close) OVER (PARTITION BY symbol_id ORDER BY trade_date), 0
      )) AS log_return
    FROM   daily_ohlcv d
    JOIN   symbols     s ON s.id = d.symbol_id
    WHERE  s.symbol    = UPPER($1)
      AND  d.trade_date BETWEEN ($2::DATE - ($3::INT * INTERVAL '1 day'))
                            AND CURRENT_DATE
  )
  SELECT
    trade_date AS ts,
    close,
    ROUND(
      STDDEV_SAMP(log_return) OVER (
        ORDER BY trade_date
        ROWS BETWEEN ($3::INT - 1) PRECEDING AND CURRENT ROW
      )::NUMERIC, 6
    ) AS volatility
  FROM returns
  WHERE trade_date >= $2::DATE
  ORDER BY trade_date ASC
`;

// ── Rolling Max / Min ────────────────────────────────────────
export const GET_ROLLING_MAXMIN = `
  SELECT
    d.trade_date AS ts,
    d.close,
    d.high,
    d.low,
    MAX(d.high) OVER (
      PARTITION BY d.symbol_id
      ORDER BY d.trade_date
      ROWS BETWEEN ($3::INT - 1) PRECEDING AND CURRENT ROW
    ) AS rolling_max,
    MIN(d.low) OVER (
      PARTITION BY d.symbol_id
      ORDER BY d.trade_date
      ROWS BETWEEN ($3::INT - 1) PRECEDING AND CURRENT ROW
    ) AS rolling_min
  FROM   daily_ohlcv d
  JOIN   symbols     s ON s.id = d.symbol_id
  WHERE  s.symbol    = UPPER($1)
    AND  d.trade_date BETWEEN $2::DATE AND CURRENT_DATE
  ORDER  BY d.trade_date ASC
`;

// ── Paper trading ─────────────────────────────────────────────
export const GET_USER_HOLDINGS = `
  SELECT
    s.symbol,
    s.name,
    h.quantity,
    h.avg_cost,
    h.quantity * h.avg_cost AS cost_basis
  FROM   holdings h
  JOIN   symbols  s ON s.id = h.symbol_id
  WHERE  h.user_id  = $1
    AND  h.quantity > 0
  ORDER  BY s.symbol
`;

export const GET_TRADE_HISTORY = `
  SELECT
    t.id,
    s.symbol,
    t.action,
    t.quantity,
    t.price_at_trade,
    t.total_value,
    t.traded_at
  FROM   trades  t
  JOIN   symbols s ON s.id = t.symbol_id
  WHERE  t.user_id = $1
  ORDER  BY t.traded_at DESC
  LIMIT  100
`;