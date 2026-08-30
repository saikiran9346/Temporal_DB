// src/components/CandlestickChart.jsx  — v7 (daily-bar edition)
//
// FIXED vs v6:
//   • Removed intraday fetch path (fetchIntraday) — DB has no minute bars
//   • loadHistory always calls fetchHistory(symbol, fromDate, toDate)
//   • Feed-chart-data effect simplified: no intraday merging, always daily mode
//   • candleInterval "1D" = raw daily bars (no aggregation needed)
//   • candleInterval "1W" / "1M" / "3M" = client-side aggregation of daily bars
//   • liveBars still patches today's daily bar with live close price
//
// UNCHANGED: chart creation, resizing, aggregation helpers, bar normalization.

import { useEffect, useRef, useState, useCallback } from "react";
import { createChart, CrosshairMode } from "lightweight-charts";
import { fetchHistory } from "../api";

export default function CandlestickChart({
  symbol,
  range,           // days (informational — fromDate/toDate are used for fetch)
  fromDate,
  toDate,
  barSpacing = 6,
  candleInterval = "1D",   // "1D" | "1W" | "1M" | "3M"
  liveBars,
  isConnected,
  lastBarTime,
}) {
  const containerRef = useRef(null);
  const chartRef     = useRef(null);
  const candleRef    = useRef(null);
  const volumeRef    = useRef(null);
  const [histBars,    setHistBars]    = useState([]);
  const [loadingHist, setLoadingHist] = useState(false);

  // ── Create chart once ──────────────────────────────────────
  useEffect(() => {
    if (!containerRef.current) return;
    const chart = createChart(containerRef.current, {
      layout:          { background:{ color:"#0d1b2a" }, textColor:"#c0c0c0" },
      grid:            { vertLines:{ color:"#1e3a5f" }, horzLines:{ color:"#1e3a5f" } },
      crosshair:       { mode: CrosshairMode.Normal },
      rightPriceScale: { borderColor:"#1e3a5f" },
      timeScale:       { borderColor:"#1e3a5f", timeVisible:true, secondsVisible:false, barSpacing: 6 },
      width:  containerRef.current.clientWidth,
      height: 420,
    });
    const candleSeries = chart.addCandlestickSeries({
      upColor:"#26a69a", downColor:"#ef5350",
      borderUpColor:"#26a69a", borderDownColor:"#ef5350",
      wickUpColor:"#26a69a", wickDownColor:"#ef5350",
    });
    const volumeSeries = chart.addHistogramSeries({
      color:"#26a69a", priceFormat:{ type:"volume" }, priceScaleId:"volume",
      scaleMargins:{ top:0.8, bottom:0 },
    });
    chart.priceScale("volume").applyOptions({ scaleMargins:{ top:0.8, bottom:0 } });
    chartRef.current  = chart;
    candleRef.current = candleSeries;
    volumeRef.current = volumeSeries;
    const ro = new ResizeObserver(() => {
      if (containerRef.current) chart.resize(containerRef.current.clientWidth, 420);
    });
    ro.observe(containerRef.current);
    return () => { ro.disconnect(); chart.remove(); chartRef.current=candleRef.current=volumeRef.current=null; };
  }, []);

  // ── Apply barSpacing whenever it changes ───────────────────
  useEffect(() => {
    if (!chartRef.current) return;
    chartRef.current.timeScale().applyOptions({ barSpacing });
  }, [barSpacing]);

  // ── Fetch history (always daily) ───────────────────────────
  const loadHistory = useCallback(async () => {
    if (!symbol || !fromDate || !toDate) return;
    setLoadingHist(true);
    try {
      const data = await fetchHistory(symbol, fromDate, toDate);
      setHistBars((data.history || []).map(normalizeDailyBar));
    } catch {
      setHistBars([]);
    } finally {
      setLoadingHist(false);
    }
  }, [symbol, fromDate, toDate]);

  useEffect(() => { setHistBars([]); loadHistory(); }, [loadHistory]);

  // ── Feed chart data ────────────────────────────────────────
  // Re-runs when: historical bars load, live bars arrive, or interval changes
  useEffect(() => {
    if (!candleRef.current || histBars.length === 0) return;

    // Patch today's bar with the latest live close
    let workBars = [...histBars];
    if (liveBars.length > 0) {
      const live = liveBars[liveBars.length - 1];
      const tm   = todayMidnightUnix();
      const idx  = workBars.findIndex(b => b.time === tm);
      const patched = {
        time:   tm,
        open:   idx >= 0 ? workBars[idx].open               : live.open,
        high:   idx >= 0 ? Math.max(workBars[idx].high, live.high) : live.high,
        low:    idx >= 0 ? Math.min(workBars[idx].low,  live.low)  : live.low,
        close:  live.close,
        volume: idx >= 0 ? (workBars[idx].volume || 0) + live.volume : live.volume,
      };
      if (idx >= 0) workBars[idx] = patched; else workBars.push(patched);
    }

    workBars = dedupByTime(workBars);

    // Aggregate if needed (1D = no change, 1W/1M/3M = aggregate daily → wider)
    const aggBars = ["1W", "1M", "3M"].includes(candleInterval)
      ? aggregateBars(workBars, candleInterval)
      : workBars;   // "1D" — use daily bars as-is

    let cd = aggBars.map(b => ({ time:b.time, open:b.open, high:b.high, low:b.low, close:b.close }));
    let vd = aggBars.map(b => ({
      time:  b.time,
      value: b.volume,
      color: b.close >= b.open ? "rgba(38,166,154,0.5)" : "rgba(239,83,80,0.5)",
    }));

    cd = dedupByTime(cd);
    vd = dedupByTime(vd);

    try {
      candleRef.current.setData(cd);
      volumeRef.current.setData(vd);
      chartRef.current?.timeScale().scrollToRealTime();
    } catch(e) {
      console.error("Chart setData error:", e.message);
    }
  }, [liveBars, histBars, candleInterval]);

  const last      = histBars.length > 0 ? histBars[histBars.length - 1] : null;
  const liveClose = liveBars.length > 0 ? liveBars[liveBars.length - 1].close : null;
  const displayClose = liveClose ?? last?.close ?? 0;
  const pc        = last ? (displayClose >= last.open ? "#26a69a" : "#ef5350") : "#e0e0e0";
  const change    = last ? displayClose - last.open : 0;
  const changePct = last && last.open > 0 ? ((change / last.open) * 100).toFixed(2) : "0.00";

  return (
    <div style={S.wrapper}>
      <div style={S.header}>
        <div style={S.si}>
          <span style={S.sn}>{symbol}</span>
          {last && <>
            <span style={{...S.price, color:pc}}>${displayClose.toFixed(2)}</span>
            <span style={{...S.change, color:pc}}>{change>=0?"+":""}{change.toFixed(2)} ({changePct}%)</span>
          </>}
        </div>
        <div style={S.sr}>
          {fromDate && toDate && (
            <span style={S.dateRange}>{fromDate} → {toDate}</span>
          )}
          <span style={S.intervalBadge}>{candleInterval} candles</span>
          {loadingHist && <span style={S.lt}>Loading...</span>}
          <span style={{...S.dot, background:isConnected?"#26a69a":"#ef5350"}}/>
          <span style={S.st}>{isConnected?"Streaming":"Reconnecting..."}</span>
          {lastBarTime && <span style={S.lu}>Last: {new Date(lastBarTime).toLocaleTimeString()}</span>}
        </div>
      </div>

      {last && (
        <div style={S.ohlcv}>
          {[["O",last.open],["H",last.high],["L",last.low],["C",displayClose]].map(([l,v])=>(
            <span key={l} style={S.oi}>
              <span style={S.ol}>{l}</span>
              <span style={S.ov}>{v.toFixed(2)}</span>
            </span>
          ))}
          <span style={S.oi}>
            <span style={S.ol}>Vol</span>
            <span style={S.ov}>{(last.volume||0).toLocaleString()}</span>
          </span>
        </div>
      )}

      <div ref={containerRef} style={S.cc}/>

      {!loadingHist && histBars.length === 0 && (
        <div style={S.empty}>
          No data for {symbol} in this date range.
        </div>
      )}
    </div>
  );
}

// ─────────────────────────────────────────────────────────────
// Aggregation — combines daily bars into wider candles
// ─────────────────────────────────────────────────────────────

function weekBucketUnix(ms) {
  const d = new Date(ms);
  const day = d.getUTCDay();
  const mondayMs = ms - ((day === 0 ? 6 : day - 1) * 86400000);
  const m = new Date(mondayMs);
  return Date.UTC(m.getUTCFullYear(), m.getUTCMonth(), m.getUTCDate()) / 1000;
}

function monthBucketUnix(ms) {
  const d = new Date(ms);
  return Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), 1) / 1000;
}

function quarterBucketUnix(ms) {
  const d = new Date(ms);
  const qStartMonth = Math.floor(d.getUTCMonth() / 3) * 3;
  return Date.UTC(d.getUTCFullYear(), qStartMonth, 1) / 1000;
}

/**
 * Aggregate sorted daily bars into weekly / monthly / quarterly candles.
 * @param {Array}  bars     - sorted by time (unix seconds), each: { time, open, high, low, close, volume }
 * @param {string} interval - "1W" | "1M" | "3M"
 */
function aggregateBars(bars, interval) {
  const buckets = new Map();

  for (const bar of bars) {
    const ms = bar.time * 1000;   // convert unix seconds → ms for Date operations
    let key;

    switch (interval) {
      case "1W": key = weekBucketUnix(ms);    break;
      case "1M": key = monthBucketUnix(ms);   break;
      case "3M": key = quarterBucketUnix(ms); break;
      default:   key = bar.time;              break;  // 1D — no grouping
    }

    if (!buckets.has(key)) {
      buckets.set(key, {
        time:   key,
        open:   bar.open,
        high:   bar.high,
        low:    bar.low,
        close:  bar.close,
        volume: bar.volume || 0,
      });
    } else {
      const b = buckets.get(key);
      b.high   = Math.max(b.high, bar.high);
      b.low    = Math.min(b.low,  bar.low);
      b.close  = bar.close;          // last bar in bucket = close
      b.volume += bar.volume || 0;
    }
  }

  return Array.from(buckets.values()).sort((a, b) => a.time - b.time);
}

// ─────────────────────────────────────────────────────────────
// Bar normalization
// ─────────────────────────────────────────────────────────────

function normalizeDailyBar(bar) {
  const raw = bar.ts || bar.trade_date || "";
  const ds  = raw.substring(0, 10);
  const [y, m, d] = ds.split("-").map(Number);
  const midnight  = Date.UTC(y, m - 1, d);
  return {
    time:   midnight / 1000,
    open:   parseFloat(bar.open)   || 0,
    high:   parseFloat(bar.high)   || 0,
    low:    parseFloat(bar.low)    || 0,
    close:  parseFloat(bar.close)  || 0,
    volume: parseInt(bar.volume)   || 0,
  };
}

// ─────────────────────────────────────────────────────────────
// Utilities
// ─────────────────────────────────────────────────────────────
function todayMidnightUnix() {
  const d = new Date();
  const ds = d.toISOString().split("T")[0];
  return Math.floor(new Date(ds + "T00:00:00Z").getTime() / 1000);
}

function dedupByTime(arr) {
  const m = new Map();
  for (const b of arr) m.set(b.time, b);
  return Array.from(m.values()).sort((a, b) => a.time - b.time);
}

const S = {
  wrapper:       {background:"#0d1b2a",borderRadius:12,border:"1px solid #1e3a5f",overflow:"hidden"},
  header:        {display:"flex",justifyContent:"space-between",alignItems:"center",padding:"14px 18px 8px",borderBottom:"1px solid #1e3a5f"},
  si:            {display:"flex",alignItems:"baseline",gap:12},
  sn:            {color:"#e0e0e0",fontWeight:700,fontSize:18},
  price:         {fontSize:22,fontWeight:700},
  change:        {fontSize:14},
  sr:            {display:"flex",alignItems:"center",gap:8},
  dateRange:     {color:"#4fc3f7",fontSize:11,fontFamily:"monospace"},
  intervalBadge: {color:"#ffb74d",fontSize:11,fontFamily:"monospace",background:"#1a2a1a",padding:"2px 7px",borderRadius:4,border:"1px solid #ff980060"},
  dot:           {width:8,height:8,borderRadius:"50%"},
  st:            {color:"#aaa",fontSize:12},
  lu:            {color:"#666",fontSize:11},
  lt:            {color:"#4fc3f7",fontSize:11},
  ohlcv:         {display:"flex",gap:20,padding:"6px 18px",background:"#0a1520",borderBottom:"1px solid #1e3a5f"},
  oi:            {display:"flex",gap:5,alignItems:"center"},
  ol:            {color:"#666",fontSize:11,fontWeight:600},
  ov:            {color:"#c0c0c0",fontSize:12,fontFamily:"monospace"},
  cc:            {width:"100%"},
  empty:         {padding:"60px 0",textAlign:"center",color:"#555",fontSize:14},
};