// src/api.js
import axios from "axios";

const BASE = "http://localhost:4000";

// Axios instance that auto-attaches JWT token
const api = axios.create({ baseURL: BASE });

api.interceptors.request.use((config) => {
  const token = localStorage.getItem("token");
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

// ── Auth ─────────────────────────────────────────────────────
export const register = (username, email, password) =>
  api.post("/auth/register", { username, email, password }).then(r => r.data);

export const login = (username, password) =>
  api.post("/auth/login", { username, password }).then(r => r.data);

export const getMe = () =>
  api.get("/auth/me").then(r => r.data);

// ── Stocks ───────────────────────────────────────────────────
export const fetchSymbols = () =>
  api.get("/stocks").then(r => r.data.symbols);

export const fetchHistory = (symbol, from, to) =>
  api.get(`/stock/${symbol}`, { params: { from, to } }).then(r => r.data);

export const fetchIntraday = (symbol, hours = 8) =>
  api.get(`/stock/${symbol}/intraday`, { params: { hours } }).then(r => r.data);

export const fetchLive = (symbol) =>
  api.get(`/stock/${symbol}/live`).then(r => r.data);

// ── Indicators ───────────────────────────────────────────────
export const fetchIndicator = (symbol, indicator, from, window) =>
  api.get("/indicator", { params: { symbol, indicator, from, window } }).then(r => r.data);

// ── Paper Trading ─────────────────────────────────────────────
export const fetchPortfolio = () =>
  api.get("/trade/portfolio").then(r => r.data);

export const fetchTradeHistory = () =>
  api.get("/trade/history").then(r => r.data);

export const placeBuy = (symbol, quantity) =>
  api.post("/trade/buy", { symbol, quantity }).then(r => r.data);

export const placeSell = (symbol, quantity) =>
  api.post("/trade/sell", { symbol, quantity }).then(r => r.data);
