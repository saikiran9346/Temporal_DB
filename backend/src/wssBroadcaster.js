// src/wssBroadcaster.js  — v6 (CSV streaming edition)
//
// KEY CHANGE vs v5:
//   Instead of polling for new bars by their `ts` timestamp,
//   we poll by `ingest_ts` — the time the row was inserted by
//   the Jupyter CSV streamer.
//
//   Why: CSV bars have historical timestamps (e.g. 2025-03-15 09:31:00)
//   but are inserted NOW.  Polling by ts > latestSeen would miss them
//   because the bar ts is in the past.  Polling by ingest_ts > lastPoll
//   correctly catches every newly inserted batch regardless of what
//   historical time the bar represents.
//
//   This is what makes the chart animate as the CSV streamer runs.
//
// UNCHANGED: connection lifecycle, catch-up, client subscription model.

import { WebSocketServer } from "ws";
import { query } from "./db.js";

// Last ingest_ts we've seen — initialised to 24h ago to bound first poll
let latestIngestTs = new Date(Date.now() - 24 * 60 * 60 * 1000).toISOString();

const clients = new Set();

export function setupWebSocket(server) {
  const wss = new WebSocketServer({ server, path: "/ws" });

  wss.on("connection", (ws) => {
    clients.add(ws);
    console.log(`WS client connected. Total: ${clients.size}`);

    ws.on("message", (raw) => {
      try {
        const msg = JSON.parse(raw.toString());
        if (msg.type === "subscribe" && msg.symbol) {
          ws.subscribedSymbol = msg.symbol.toUpperCase();
          console.log(`WS: client subscribed to ${ws.subscribedSymbol}`);
          sendCatchUp(ws, ws.subscribedSymbol);
        }
      } catch { /* ignore */ }
    });

    ws.on("close", () => {
      clients.delete(ws);
      console.log(`WS client disconnected. Total: ${clients.size}`);
    });
    ws.on("error", () => clients.delete(ws));
  });

  // Poll DB every 2 seconds for newly inserted CSV batches.
  // 2s is tight enough to give a "live" feel without hammering Postgres.
  setInterval(() => pollAndBroadcast(), 2000);

  console.log("WebSocket broadcaster ready on /ws  (CSV streaming mode)");
}

// Send last 500 bars for the subscribed symbol as catch-up
async function sendCatchUp(ws, symbol) {
  try {
    const { rows } = await query(`
      SELECT p.ts, p.open, p.high, p.low, p.close, p.volume, p.vwap
      FROM   stock_prices p
      JOIN   symbols s ON s.id = p.symbol_id
      WHERE  s.symbol = $1
      ORDER  BY p.ts DESC
      LIMIT  500
    `, [symbol]);

    const bars = rows.reverse();
    if (ws.readyState === 1) {
      ws.send(JSON.stringify({ type: "catchup", symbol, bars }));
    }
  } catch (err) {
    console.error("WS catch-up error:", err.message);
  }
}

// Poll for rows inserted AFTER latestIngestTs, broadcast to subscribers
async function pollAndBroadcast() {
  if (clients.size === 0) return;

  try {
    // Fetch all bars inserted since last poll (any symbol)
    const { rows } = await query(`
      SELECT
        p.ts,
        s.symbol,
        p.open, p.high, p.low, p.close, p.volume, p.vwap,
        p.ingest_ts
      FROM   stock_prices p
      JOIN   symbols      s ON s.id = p.symbol_id
      WHERE  p.ingest_ts > $1::TIMESTAMPTZ
      ORDER  BY p.ingest_ts ASC, p.ts ASC
      LIMIT  2000
    `, [latestIngestTs]);

    if (rows.length === 0) return;

    // Advance cursor
    latestIngestTs = rows[rows.length - 1].ingest_ts;

    // Group by symbol
    const bySymbol = {};
    for (const row of rows) {
      const sym = row.symbol;
      if (!bySymbol[sym]) bySymbol[sym] = [];
      bySymbol[sym].push({
        ts:     row.ts,
        open:   row.open,
        high:   row.high,
        low:    row.low,
        close:  row.close,
        volume: row.volume,
        vwap:   row.vwap,
      });
    }

    // Broadcast to matching subscribers
    for (const ws of clients) {
      const sym = ws.subscribedSymbol;
      if (!sym || ws.readyState !== 1) continue;
      const bars = bySymbol[sym];
      if (!bars || bars.length === 0) continue;
      ws.send(JSON.stringify({ type: "bars", symbol: sym, bars }));
    }

    console.log(
      `WS poll: ${rows.length} new bars for [${Object.keys(bySymbol).join(", ")}]`
    );

  } catch (err) {
    console.error("WS poll error:", err.message);
  }
}