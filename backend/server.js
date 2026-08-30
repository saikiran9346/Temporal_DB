// server.js
import http      from "http";
import express   from "express";
import cors      from "cors";
import dotenv    from "dotenv";

import authRoutes      from "./src/routes/auth.js";
import stockRoutes     from "./src/routes/stocks.js";
import indicatorRoutes from "./src/routes/indicators.js";
import tradingRoutes   from "./src/routes/trading.js";
import { setupWebSocket } from "./src/wssBroadcaster.js";

dotenv.config();

const app    = express();
const server = http.createServer(app);  // IMPORTANT: use http.Server, not app.listen directly

app.use(cors());
app.use(express.json());

// Routes
app.use("/auth",      authRoutes);
app.use("/stocks",    stockRoutes);
app.use("/stock",     stockRoutes);
app.use("/indicator", indicatorRoutes);
app.use("/trade",     tradingRoutes);

app.get("/health", (_, res) => res.json({ status: "ok", ts: new Date().toISOString() }));

app.use((req, res) => {
  res.status(404).json({ error: `Route ${req.method} ${req.path} not found` });
});

// Attach WebSocket broadcaster to the same HTTP server
setupWebSocket(server);

const PORT = process.env.PORT || 4000;
server.listen(PORT, () => {
  console.log(`\n🚀 Temporal DB Backend running on http://localhost:${PORT}`);
  console.log(`\nREST API:`);
  console.log(`  POST /auth/register`);
  console.log(`  POST /auth/login`);
  console.log(`  GET  /stocks`);
  console.log(`  GET  /stock/:symbol`);
  console.log(`  GET  /stock/:symbol/intraday?hours=8`);
  console.log(`  GET  /stock/:symbol/live`);
  console.log(`  GET  /indicator?symbol=&indicator=&window=&from=`);
  console.log(`  POST /trade/buy`);
  console.log(`  POST /trade/sell`);
  console.log(`  GET  /trade/portfolio`);
  console.log(`\nWebSocket: ws://localhost:${PORT}/ws`);
  console.log(`  Send: { type: "subscribe", symbol: "AAPL" }`);
  console.log(`  Receive: { type: "bars", symbol, bars: [...] }\n`);
});
