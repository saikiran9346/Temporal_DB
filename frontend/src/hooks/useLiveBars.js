// src/hooks/useLiveBars.js
//
// Connects to the backend WebSocket at ws://localhost:4000/ws
// Subscribes to a symbol and receives:
//   - { type: "catchup", bars: [...] }  — last 100 bars on connect
//   - { type: "bars",    bars: [...] }  — new bars as they arrive
//
// Returns { bars, isConnected, lastBarTime }

import { useState, useEffect, useRef, useCallback } from "react";

const WS_URL = "ws://localhost:4000/ws";

export default function useLiveBars(symbol) {
  const [bars,        setBars]        = useState([]);
  const [isConnected, setIsConnected] = useState(false);
  const [lastBarTime, setLastBarTime] = useState(null);
  const wsRef     = useRef(null);
  const reconnect = useRef(null);

  const connect = useCallback(() => {
    if (wsRef.current) {
      wsRef.current.onclose = null;  // prevent reconnect loop on intentional close
      wsRef.current.close();
    }

    const ws = new WebSocket(WS_URL);
    wsRef.current = ws;

    ws.onopen = () => {
      setIsConnected(true);
      // Subscribe to the symbol immediately on connect
      ws.send(JSON.stringify({ type: "subscribe", symbol: symbol.toUpperCase() }));
      console.log(`WS: subscribed to ${symbol}`);
    };

    ws.onmessage = (evt) => {
      try {
        const msg = JSON.parse(evt.data);

        if (msg.type === "catchup") {
          // Replace bar state with full historical catch-up
          setBars(msg.bars.map(normalizeBar));
          if (msg.bars.length > 0) {
            setLastBarTime(msg.bars[msg.bars.length - 1].ts);
          }

        } else if (msg.type === "bars") {
          // Append new bars, keeping last 500 to avoid memory growth
          setBars(prev => {
            const newBars = msg.bars.map(normalizeBar);
            const merged  = [...prev, ...newBars];
            return merged.slice(-500);
          });
          if (msg.bars.length > 0) {
            setLastBarTime(msg.bars[msg.bars.length - 1].ts);
          }
        }
      } catch { /* ignore parse errors */ }
    };

    ws.onclose = () => {
      setIsConnected(false);
      console.log("WS: disconnected, reconnecting in 3s...");
      // Auto-reconnect
      reconnect.current = setTimeout(connect, 3000);
    };

    ws.onerror = () => {
      ws.close();  // triggers onclose → reconnect
    };

  }, [symbol]);

  useEffect(() => {
    setBars([]);  // clear bars on symbol change
    connect();
    return () => {
      clearTimeout(reconnect.current);
      if (wsRef.current) {
        wsRef.current.onclose = null;
        wsRef.current.close();
      }
    };
  }, [connect]);

  return { bars, isConnected, lastBarTime };
}

// Normalize bar from DB (strings → numbers for charting library)
function normalizeBar(bar) {
  return {
    time:   Math.floor(new Date(bar.ts).getTime() / 1000),  // Unix seconds for lightweight-charts
    open:   parseFloat(bar.open),
    high:   parseFloat(bar.high),
    low:    parseFloat(bar.low),
    close:  parseFloat(bar.close),
    volume: parseInt(bar.volume),
    vwap:   bar.vwap ? parseFloat(bar.vwap) : null,
    ts:     bar.ts,
  };
}
