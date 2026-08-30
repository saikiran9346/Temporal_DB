// src/routes/stocks.js
import { Router } from "express";
import { query }  from "../db.js";
import {
  GET_ALL_SYMBOLS,
  GET_SYMBOL_BY_NAME,
  GET_PRICE_HISTORY,
  GET_INTRADAY_BARS,
  GET_LATEST_TICK,
  GET_BARS_SINCE,
} from "../queries.js";

const router = Router();

// ── GET /stocks ──────────────────────────────────────────────
router.get("/", async (req, res) => {
  try {
    const { rows } = await query(GET_ALL_SYMBOLS);
    res.json({ count: rows.length, symbols: rows });
  } catch (err) {
    console.error("GET /stocks:", err.message);
    res.status(500).json({ error: "Failed to fetch symbols" });
  }
});

// ── GET /stock/:symbol ───────────────────────────────────────
// Returns daily OHLCV for the specified date range (for multi-month chart)
router.get("/:symbol", async (req, res) => {
  const { symbol } = req.params;
  const to   = req.query.to   || new Date().toISOString().split("T")[0];
  const from = req.query.from || (() => {
    const d = new Date(); d.setFullYear(d.getFullYear() - 1);
    return d.toISOString().split("T")[0];
  })();

  try {
    const [metaResult, pricesResult, latestResult] = await Promise.all([
      query(GET_SYMBOL_BY_NAME, [symbol]),
      query(GET_PRICE_HISTORY,  [symbol, from, to]),
      query(GET_LATEST_TICK,    [symbol]),
    ]);

    if (metaResult.rows.length === 0) {
      return res.status(404).json({ error: `Symbol '${symbol}' not found` });
    }

    res.json({
      symbol:  metaResult.rows[0],
      latest:  latestResult.rows[0] || null,
      history: pricesResult.rows,
      from,
      to,
    });
  } catch (err) {
    console.error(`GET /stock/${symbol}:`, err.message);
    res.status(500).json({ error: "Failed to fetch stock data" });
  }
});

// ── GET /stock/:symbol/intraday?hours=8 ──────────────────────
// Returns raw 1-minute bars from stock_prices (the temporal table).
// This is what the live candlestick chart reads.
// hours defaults to 8 (full trading day)
router.get("/:symbol/intraday", async (req, res) => {
  const { symbol } = req.params;
  const hours = Math.min(parseInt(req.query.hours) || 8, 48);

  try {
    const { rows } = await query(GET_INTRADAY_BARS, [symbol, hours]);
    res.json({ symbol: symbol.toUpperCase(), bars: rows, hours });
  } catch (err) {
    console.error(`GET /stock/${symbol}/intraday:`, err.message);
    res.status(500).json({ error: err.message });
  }
});

// ── GET /stock/:symbol/live ───────────────────────────────────
// Returns the single most recent tick — for polling fallback
router.get("/:symbol/live", async (req, res) => {
  try {
    const { rows } = await query(GET_LATEST_TICK, [req.params.symbol]);
    if (!rows.length) return res.status(404).json({ error: "No data yet" });
    res.json(rows[0]);
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

// ── GET /stock/:symbol/since?ts=2026-04-13T09:30:00Z ─────────
// Returns all bars after a given timestamp.
// Used by React to catch up after a WebSocket reconnect.
router.get("/:symbol/since", async (req, res) => {
  const { symbol } = req.params;
  const { ts } = req.query;

  if (!ts) return res.status(400).json({ error: "ts query param required" });

  try {
    const { rows } = await query(GET_BARS_SINCE, [symbol, ts]);
    res.json({ symbol: symbol.toUpperCase(), bars: rows });
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

export default router;
