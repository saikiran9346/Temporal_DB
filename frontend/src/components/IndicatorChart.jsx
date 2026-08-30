// src/components/IndicatorChart.jsx
import {
  ResponsiveContainer, LineChart, Line,
  XAxis, YAxis, CartesianGrid, Tooltip, Legend
} from "recharts";

const INDICATOR_CONFIG = {
  sma:        { key: "sma",         color: "#f4c542", label: "SMA" },
  vwap:       { key: "vwap",        color: "#4fc3f7", label: "VWAP" },
  volatility: { key: "volatility",  color: "#ff7043", label: "Volatility (σ)" },
  maxmin: null,  // handled separately
};

export default function IndicatorChart({ data, indicator, windowSize, symbol }) {
  if (!data || data.length === 0) {
    return (
      <div style={styles.empty}>
        No indicator data. Check if daily_ohlcv has data for {symbol}.
      </div>
    );
  }

  const cfg = INDICATOR_CONFIG[indicator];

  // Rolling Max/Min — dual line chart
  if (indicator === "maxmin") {
    return (
      <div style={styles.wrapper}>
        <h4 style={styles.title}>Rolling Max/Min ({windowSize}-day) — {symbol}</h4>
        <ResponsiveContainer width="100%" height={260}>
          <LineChart data={data} margin={{ top: 5, right: 20, left: 10, bottom: 5 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#1e3a5f" />
            <XAxis dataKey="ts" tick={tickStyle} tickFormatter={formatDate} />
            <YAxis tick={tickStyle} domain={["auto", "auto"]} />
            <Tooltip contentStyle={tooltipStyle} formatter={(v) => [`$${parseFloat(v).toFixed(2)}`]} />
            <Legend wrapperStyle={{ color: "#aaa" }} />
            <Line type="monotone" dataKey="rolling_max" stroke="#26a69a" dot={false} name="Max" strokeWidth={1.5} />
            <Line type="monotone" dataKey="close"       stroke="#90a4ae" dot={false} name="Close" strokeWidth={1} strokeDasharray="4 2" />
            <Line type="monotone" dataKey="rolling_min" stroke="#ef5350" dot={false} name="Min" strokeWidth={1.5} />
          </LineChart>
        </ResponsiveContainer>
      </div>
    );
  }

  if (!cfg) return null;

  return (
    <div style={styles.wrapper}>
      <h4 style={styles.title}>{cfg.label} ({windowSize}-day window) — {symbol}</h4>
      <ResponsiveContainer width="100%" height={260}>
        <LineChart data={data} margin={{ top: 5, right: 20, left: 10, bottom: 5 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#1e3a5f" />
          <XAxis dataKey="ts" tick={tickStyle} tickFormatter={formatDate} />
          <YAxis tick={tickStyle} domain={["auto", "auto"]} />
          <Tooltip contentStyle={tooltipStyle} formatter={(v) => [parseFloat(v).toFixed(4)]} />
          <Legend wrapperStyle={{ color: "#aaa" }} />
          <Line type="monotone" dataKey="close"  stroke="#90a4ae" dot={false} name="Close" strokeWidth={1} strokeDasharray="4 2" />
          <Line type="monotone" dataKey={cfg.key} stroke={cfg.color} dot={false} name={cfg.label} strokeWidth={2} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

const formatDate = (val) => {
  if (!val) return "";
  const d = new Date(val);
  return `${d.getMonth() + 1}/${d.getDate()}`;
};

const tickStyle    = { fill: "#666", fontSize: 11 };
const tooltipStyle = { background: "#16213e", border: "1px solid #1e3a5f", color: "#e0e0e0" };

const styles = {
  wrapper: {
    background: "#0d1b2a",
    borderRadius: 12,
    border: "1px solid #1e3a5f",
    padding: "16px 12px 8px",
  },
  title: { color: "#aaa", margin: "0 0 12px 8px", fontSize: 13, fontWeight: 600 },
  empty: { padding: "40px 0", textAlign: "center", color: "#555", fontSize: 13 },
};
