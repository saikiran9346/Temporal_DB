// src/routes/trading.js
//
// FIX: The original used a dynamic import to get a pg client:
//   const client = await (await import("../db.js")).default.connect();
//
// This is WRONG. Dynamic import() inside an async function re-imports
// the module on every request, bypassing the module cache (in some
// bundlers/runtimes). It also makes the code unreadable.
//
// FIX: Import `pool` at the top as a named import — same pool singleton
// that was already exported from db.js — and call pool.connect() directly.

import { Router } from "express";
import { query }  from "../db.js";
import pool       from "../db.js";   // FIX: import pool for .connect()
import { requireAuth } from "../middleware/auth.js";
import { GET_USER_HOLDINGS, GET_TRADE_HISTORY } from "../queries.js";

const router = Router();
router.use(requireAuth);

// ── GET /trade/portfolio ─────────────────────────────────────
router.get("/portfolio", async (req, res) => {
  try {
    const [holdingsRes, userRes] = await Promise.all([
      query(GET_USER_HOLDINGS, [req.user.id]),
      query(`SELECT wallet_balance FROM users WHERE id = $1`, [req.user.id]),
    ]);

    res.json({
      wallet_balance: parseFloat(userRes.rows[0].wallet_balance),
      holdings: holdingsRes.rows,
    });
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

// ── GET /trade/history ───────────────────────────────────────
router.get("/history", async (req, res) => {
  try {
    const { rows } = await query(GET_TRADE_HISTORY, [req.user.id]);
    res.json({ trades: rows });
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

// ── POST /trade/buy ──────────────────────────────────────────
router.post("/buy", async (req, res) => {
  const { symbol, quantity } = req.body;
  const qty = parseInt(quantity);

  if (!symbol || !qty || qty < 1) {
    return res.status(400).json({ error: "symbol and quantity (>0) required" });
  }

  // FIX: use pool.connect() directly (no dynamic import)
  const client = await pool.connect();

  try {
    await client.query("BEGIN");

    // Get latest price from temporal table
    const priceRes = await client.query(`
      SELECT p.close
      FROM stock_prices p
      JOIN symbols s ON s.id = p.symbol_id
      WHERE s.symbol = UPPER($1)
      ORDER BY p.ts DESC LIMIT 1
    `, [symbol]);

    if (!priceRes.rows.length) {
      await client.query("ROLLBACK");
      return res.status(404).json({ error: `No price data for ${symbol}` });
    }

    const price     = parseFloat(priceRes.rows[0].close);
    const totalCost = price * qty;

    const symRes = await client.query(
      `SELECT id FROM symbols WHERE symbol = UPPER($1)`, [symbol]
    );
    const symbolId = symRes.rows[0].id;

    // Lock user row to prevent race condition
    const walletRes = await client.query(
      `SELECT wallet_balance FROM users WHERE id = $1 FOR UPDATE`, [req.user.id]
    );
    const balance = parseFloat(walletRes.rows[0].wallet_balance);

    if (balance < totalCost) {
      await client.query("ROLLBACK");
      return res.status(400).json({
        error: `Insufficient funds. Need ₹${totalCost.toFixed(2)}, have ₹${balance.toFixed(2)}`
      });
    }

    await client.query(
      `UPDATE users SET wallet_balance = wallet_balance - $1 WHERE id = $2`,
      [totalCost, req.user.id]
    );

    await client.query(`
      INSERT INTO trades (user_id, symbol_id, action, quantity, price_at_trade, total_value)
      VALUES ($1, $2, 'BUY', $3, $4, $5)
    `, [req.user.id, symbolId, qty, price, totalCost]);

    await client.query(`
      INSERT INTO holdings (user_id, symbol_id, quantity, avg_cost)
      VALUES ($1, $2, $3, $4)
      ON CONFLICT (user_id, symbol_id) DO UPDATE SET
        avg_cost = (
          (holdings.quantity * holdings.avg_cost + $3 * $4)
          / (holdings.quantity + $3)
        ),
        quantity   = holdings.quantity + $3,
        updated_at = NOW()
    `, [req.user.id, symbolId, qty, price]);

    await client.query("COMMIT");

    const newBalRes = await query(
      `SELECT wallet_balance FROM users WHERE id = $1`, [req.user.id]
    );

    res.json({
      message:        `Bought ${qty} shares of ${symbol.toUpperCase()} at ₹${price.toFixed(2)}`,
      total_cost:     totalCost,
      wallet_balance: parseFloat(newBalRes.rows[0].wallet_balance),
    });

  } catch (err) {
    await client.query("ROLLBACK");
    console.error("POST /trade/buy:", err.message);
    res.status(500).json({ error: err.message });
  } finally {
    client.release();  // always release back to pool
  }
});

// ── POST /trade/sell ─────────────────────────────────────────
router.post("/sell", async (req, res) => {
  const { symbol, quantity } = req.body;
  const qty = parseInt(quantity);

  if (!symbol || !qty || qty < 1) {
    return res.status(400).json({ error: "symbol and quantity (>0) required" });
  }

  const client = await pool.connect();

  try {
    await client.query("BEGIN");

    const symRes = await client.query(
      `SELECT id FROM symbols WHERE symbol = UPPER($1)`, [symbol]
    );
    if (!symRes.rows.length) {
      await client.query("ROLLBACK");
      return res.status(404).json({ error: `Unknown symbol: ${symbol}` });
    }
    const symbolId = symRes.rows[0].id;

    const holdRes = await client.query(`
      SELECT quantity FROM holdings
      WHERE user_id = $1 AND symbol_id = $2 FOR UPDATE
    `, [req.user.id, symbolId]);

    const heldQty = holdRes.rows.length ? parseInt(holdRes.rows[0].quantity) : 0;
    if (heldQty < qty) {
      await client.query("ROLLBACK");
      return res.status(400).json({
        error: `You only hold ${heldQty} shares of ${symbol.toUpperCase()}`
      });
    }

    const priceRes = await client.query(`
      SELECT p.close FROM stock_prices p
      JOIN symbols s ON s.id = p.symbol_id
      WHERE s.symbol = UPPER($1)
      ORDER BY p.ts DESC LIMIT 1
    `, [symbol]);

    const price    = parseFloat(priceRes.rows[0].close);
    const proceeds = price * qty;

    await client.query(
      `UPDATE users SET wallet_balance = wallet_balance + $1 WHERE id = $2`,
      [proceeds, req.user.id]
    );

    await client.query(`
      INSERT INTO trades (user_id, symbol_id, action, quantity, price_at_trade, total_value)
      VALUES ($1, $2, 'SELL', $3, $4, $5)
    `, [req.user.id, symbolId, qty, price, proceeds]);

    await client.query(`
      UPDATE holdings
      SET quantity = quantity - $1, updated_at = NOW()
      WHERE user_id = $2 AND symbol_id = $3
    `, [qty, req.user.id, symbolId]);

    await client.query("COMMIT");

    const newBalRes = await query(
      `SELECT wallet_balance FROM users WHERE id = $1`, [req.user.id]
    );

    res.json({
      message:        `Sold ${qty} shares of ${symbol.toUpperCase()} at ₹${price.toFixed(2)}`,
      proceeds,
      wallet_balance: parseFloat(newBalRes.rows[0].wallet_balance),
    });

  } catch (err) {
    await client.query("ROLLBACK");
    console.error("POST /trade/sell:", err.message);
    res.status(500).json({ error: err.message });
  } finally {
    client.release();
  }
});

export default router;
