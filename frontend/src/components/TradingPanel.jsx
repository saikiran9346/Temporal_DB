// src/components/TradingPanel.jsx
import { useState, useEffect, useCallback } from "react";
import { useAuth } from "../context/AuthContext";
import { fetchPortfolio, fetchTradeHistory, placeBuy, placeSell } from "../api";

export default function TradingPanel({ symbol, currentPrice }) {
  const { user, updateBalance } = useAuth();

  const [portfolio,  setPortfolio]  = useState(null);
  const [history,    setHistory]    = useState([]);
  const [quantity,   setQuantity]   = useState(1);
  const [msg,        setMsg]        = useState(null);   // { text, type: 'success'|'error' }
  const [loading,    setLoading]    = useState(false);
  const [tab,        setTab]        = useState("trade"); // "trade" | "holdings" | "history"

  const loadPortfolio = useCallback(() => {
    fetchPortfolio()
      .then(setPortfolio)
      .catch(() => {});
  }, []);

  useEffect(() => {
    loadPortfolio();
  }, [loadPortfolio]);

  useEffect(() => {
    if (tab === "history") {
      fetchTradeHistory().then(d => setHistory(d.trades)).catch(() => {});
    }
  }, [tab]);

  const holding = portfolio?.holdings?.find(h => h.symbol === symbol.toUpperCase());
  const cost     = currentPrice * quantity;

  const handleTrade = async (action) => {
    setLoading(true);
    setMsg(null);
    try {
      const fn   = action === "BUY" ? placeBuy : placeSell;
      const data = await fn(symbol, quantity);
      setMsg({ text: data.message, type: "success" });
      updateBalance(data.wallet_balance);
      loadPortfolio();
    } catch (err) {
      setMsg({ text: err.response?.data?.error || "Trade failed", type: "error" });
    } finally {
      setLoading(false);
    }
  };

  if (!user) return null;

  return (
    <div style={styles.panel}>
      <div style={styles.header}>
        <span style={styles.headerTitle}>Paper Trading</span>
        <span style={styles.balance}>
          💰 ₹{parseFloat(portfolio?.wallet_balance ?? user.wallet_balance).toLocaleString("en-IN", { maximumFractionDigits: 2 })}
        </span>
      </div>

      {/* Tabs */}
      <div style={styles.tabs}>
        {["trade", "holdings", "history"].map(t => (
          <button
            key={t}
            style={{ ...styles.tab, ...(tab === t ? styles.tabActive : {}) }}
            onClick={() => setTab(t)}
          >
            {t.charAt(0).toUpperCase() + t.slice(1)}
          </button>
        ))}
      </div>

      {/* Trade Tab */}
      {tab === "trade" && (
        <div style={styles.tradeSection}>
          <div style={styles.priceRow}>
            <span style={styles.priceLabel}>Current Price</span>
            <span style={styles.priceValue}>
              {currentPrice ? `$${currentPrice.toFixed(2)}` : "—"}
            </span>
          </div>

          <label style={styles.label}>Quantity</label>
          <input
            type="number"
            min={1}
            value={quantity}
            onChange={e => setQuantity(Math.max(1, parseInt(e.target.value) || 1))}
            style={styles.input}
          />

          <div style={styles.costRow}>
            <span style={styles.costLabel}>Total Cost</span>
            <span style={styles.costValue}>
              {currentPrice ? `$${cost.toFixed(2)}` : "—"}
            </span>
          </div>

          {holding && (
            <div style={styles.holdingInfo}>
              You hold {holding.quantity} shares · Avg cost ${parseFloat(holding.avg_cost).toFixed(2)}
            </div>
          )}

          <div style={styles.btnRow}>
            <button
              onClick={() => handleTrade("BUY")}
              disabled={loading || !currentPrice}
              style={{ ...styles.btn, ...styles.buyBtn }}
            >
              {loading ? "..." : "BUY"}
            </button>
            <button
              onClick={() => handleTrade("SELL")}
              disabled={loading || !currentPrice || !holding}
              style={{ ...styles.btn, ...styles.sellBtn }}
            >
              {loading ? "..." : "SELL"}
            </button>
          </div>

          {msg && (
            <div style={{ ...styles.msg, ...(msg.type === "error" ? styles.msgError : styles.msgSuccess) }}>
              {msg.text}
            </div>
          )}
        </div>
      )}

      {/* Holdings Tab */}
      {tab === "holdings" && (
        <div style={styles.listSection}>
          {!portfolio?.holdings?.length ? (
            <p style={styles.empty}>No holdings yet. Buy some stocks!</p>
          ) : (
            portfolio.holdings.map(h => (
              <div key={h.symbol} style={styles.holdingRow}>
                <span style={styles.holdingSymbol}>{h.symbol}</span>
                <span style={styles.holdingQty}>{h.quantity} shares</span>
                <span style={styles.holdingCost}>avg ${parseFloat(h.avg_cost).toFixed(2)}</span>
              </div>
            ))
          )}
        </div>
      )}

      {/* History Tab */}
      {tab === "history" && (
        <div style={styles.listSection}>
          {!history.length ? (
            <p style={styles.empty}>No trades yet.</p>
          ) : (
            history.slice(0, 20).map(t => (
              <div key={t.id} style={styles.tradeRow}>
                <span style={{ ...styles.action, color: t.action === "BUY" ? "#26a69a" : "#ef5350" }}>
                  {t.action}
                </span>
                <span style={styles.tradeSymbol}>{t.symbol}</span>
                <span style={styles.tradeDetail}>{t.quantity}× ${parseFloat(t.price_at_trade).toFixed(2)}</span>
                <span style={styles.tradeDate}>
                  {new Date(t.traded_at).toLocaleDateString()}
                </span>
              </div>
            ))
          )}
        </div>
      )}
    </div>
  );
}

const styles = {
  panel: {
    background: "#0d1b2a",
    border: "1px solid #1e3a5f",
    borderRadius: 12,
    overflow: "hidden",
    display: "flex",
    flexDirection: "column",
  },
  header: {
    display: "flex",
    justifyContent: "space-between",
    alignItems: "center",
    padding: "14px 16px",
    borderBottom: "1px solid #1e3a5f",
    background: "#0a1520",
  },
  headerTitle: { color: "#e0e0e0", fontWeight: 700, fontSize: 14 },
  balance: { color: "#26a69a", fontSize: 13, fontWeight: 600 },
  tabs: { display: "flex", borderBottom: "1px solid #1e3a5f" },
  tab: {
    flex: 1, padding: "9px 0", border: "none",
    background: "transparent", color: "#666",
    cursor: "pointer", fontSize: 12, fontWeight: 600,
  },
  tabActive: { color: "#4fc3f7", borderBottom: "2px solid #4fc3f7" },
  tradeSection: { padding: "16px" },
  priceRow: { display: "flex", justifyContent: "space-between", marginBottom: 14 },
  priceLabel: { color: "#888", fontSize: 13 },
  priceValue: { color: "#e0e0e0", fontWeight: 700, fontSize: 16 },
  label: { color: "#888", fontSize: 12, display: "block", marginBottom: 4 },
  input: {
    width: "100%", padding: "8px 12px", background: "#16213e",
    border: "1px solid #1e3a5f", borderRadius: 6, color: "#e0e0e0",
    fontSize: 14, boxSizing: "border-box",
  },
  costRow: { display: "flex", justifyContent: "space-between", margin: "10px 0" },
  costLabel: { color: "#888", fontSize: 12 },
  costValue: { color: "#e0e0e0", fontSize: 13, fontWeight: 600 },
  holdingInfo: {
    background: "#0a2a1a", border: "1px solid #1a5c3a",
    borderRadius: 6, padding: "8px 10px", color: "#4caf50",
    fontSize: 11, marginBottom: 10,
  },
  btnRow: { display: "flex", gap: 10, marginTop: 4 },
  btn: { flex: 1, padding: "11px 0", border: "none", borderRadius: 8, fontWeight: 700, fontSize: 14, cursor: "pointer" },
  buyBtn:  { background: "#26a69a", color: "#fff" },
  sellBtn: { background: "#ef5350", color: "#fff" },
  msg: { marginTop: 12, padding: "10px 12px", borderRadius: 6, fontSize: 12 },
  msgSuccess: { background: "#0a2a1a", color: "#4caf50", border: "1px solid #1a5c3a" },
  msgError:   { background: "#2a0a0a", color: "#f44336", border: "1px solid #5c1a1a" },
  listSection: { padding: "8px 0", maxHeight: 280, overflowY: "auto" },
  holdingRow: {
    display: "flex", gap: 10, alignItems: "center",
    padding: "9px 16px", borderBottom: "1px solid #1a2a3a",
  },
  holdingSymbol: { color: "#e0e0e0", fontWeight: 700, fontSize: 13, flex: 1 },
  holdingQty:    { color: "#aaa", fontSize: 12 },
  holdingCost:   { color: "#666", fontSize: 11 },
  tradeRow: {
    display: "flex", gap: 10, alignItems: "center",
    padding: "8px 16px", borderBottom: "1px solid #1a2a3a",
  },
  action:      { fontWeight: 700, fontSize: 12, width: 34 },
  tradeSymbol: { color: "#e0e0e0", fontSize: 12, flex: 1 },
  tradeDetail: { color: "#aaa", fontSize: 11 },
  tradeDate:   { color: "#555", fontSize: 11 },
  empty: { color: "#555", textAlign: "center", padding: "20px 0", fontSize: 13 },
};
