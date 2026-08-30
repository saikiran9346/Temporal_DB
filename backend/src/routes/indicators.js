// src/routes/indicators.js
import { Router } from "express";
import { query }  from "../db.js";
import { GET_SMA, GET_VWAP, GET_VOLATILITY, GET_ROLLING_MAXMIN } from "../queries.js";

const router = Router();

const INDICATORS = {
  sma:        { sql: GET_SMA,            defaultWindow: 20 },
  vwap:       { sql: GET_VWAP,           defaultWindow: 20 },
  volatility: { sql: GET_VOLATILITY,     defaultWindow: 20 },
  maxmin:     { sql: GET_ROLLING_MAXMIN, defaultWindow: 14 },
};

router.get("/", async (req, res) => {
  const { symbol, indicator } = req.query;

  if (!symbol || !indicator) {
    return res.status(400).json({ error: "Missing params: symbol, indicator" });
  }

  const key = indicator.toLowerCase();
  if (!INDICATORS[key]) {
    return res.status(400).json({
      error: `Unknown indicator '${indicator}'`,
      supported: Object.keys(INDICATORS),
    });
  }

  const { sql, defaultWindow } = INDICATORS[key];
  const windowSize = parseInt(req.query.window) || defaultWindow;
  const from = req.query.from || (() => {
    const d = new Date(); d.setFullYear(d.getFullYear() - 1);
    return d.toISOString().split("T")[0];
  })();

  if (windowSize < 2 || windowSize > 500) {
    return res.status(400).json({ error: "window must be 2–500" });
  }

  try {
    const { rows } = await query(sql, [symbol, from, windowSize]);
    if (!rows.length) {
      return res.status(404).json({ error: `No data for '${symbol}' from ${from}` });
    }
    res.json({ symbol: symbol.toUpperCase(), indicator: key, window: windowSize, from, count: rows.length, data: rows });
  } catch (err) {
    console.error(`GET /indicator [${indicator}]:`, err.message);
    res.status(500).json({ error: "Indicator query failed" });
  }
});

export default router;
