// src/pages/Dashboard.js  — v7 (daily-bar edition)
//
// FIXED:
//   • Removed intraday/Live mode — DB only has daily bars (1D data)
//   • RANGES now has meaningful presets: 1M, 3M, 6M, 1Y, 2Y
//   • Default range = 180 days (6M), default candleInterval = "1D"
//   • CANDLE_INTERVALS only shows daily group: 1D, 1W, 1M, 3M
//   • isIntradayMode removed — candle size buttons always visible & working
//   • Auto-downgrade logic updated for daily intervals only

import { useState, useEffect, useCallback } from "react";
import { useAuth } from "../context/AuthContext";
import { fetchSymbols, fetchIndicator } from "../api";
import CandlestickChart from "../components/CandlestickChart";
import IndicatorChart   from "../components/IndicatorChart";
import TradingPanel     from "../components/TradingPanel";
import useLiveBars      from "../hooks/useLiveBars";

// Range presets — all daily-bar mode (no intraday)
const RANGES = [
  { label:"3M",  days:90  },
  { label:"6M",  days:180 },
  { label:"1Y",  days:365 },
  { label:"2Y",  days:730 },
];

const INDICATORS = ["sma","vwap","volatility","maxmin"];

// Candle aggregation intervals — daily group only (DB has no minute bars)
// minDays: minimum range needed to make this interval meaningful
const CANDLE_INTERVALS = [
  { label:"1D", value:"1D", minDays:1   },
  { label:"1W", value:"1W", minDays:7   },
  { label:"1M", value:"1M", minDays:30  },
  { label:"3M", value:"3M", minDays:90  },
];

const toDateStr  = d => d.toISOString().split("T")[0];
const daysAgoStr = n => { const d=new Date(); d.setDate(d.getDate()-n); return toDateStr(d); };
const todayStr   = () => toDateStr(new Date());

export default function Dashboard() {
  const { user, logout } = useAuth();
  const [symbols, setSymbols] = useState([]);
  const [symbol,  setSymbol]  = useState("AAPL");

  // ── Range state ──────────────────────────────────────────────
  const [rangeMode, setRangeMode] = useState("preset");
  const [range,     setRange]     = useState(180);         // default: 6M
  const [fromDate,  setFromDate]  = useState(daysAgoStr(180));
  const [toDate,    setToDate]    = useState(todayStr());

  // ── Candle width ─────────────────────────────────────────────
  const [barSpacing, setBarSpacing] = useState(6);

  // ── Candle interval (aggregation) ────────────────────────────
  const [candleInterval, setCandleInterval] = useState("1D");   // default: daily

  // ── Indicator ────────────────────────────────────────────────
  const [indicator,     setIndicator]     = useState("sma");
  const [windowSize,    setWindowSize]    = useState(20);
  const [indicatorData, setIndicatorData] = useState([]);
  const [loadingInd,    setLoadingInd]    = useState(false);

  // ── Derived dates ─────────────────────────────────────────────
  const effectiveFrom = rangeMode === "preset" ? daysAgoStr(range) : fromDate;
  const effectiveTo   = rangeMode === "preset" ? todayStr()        : toDate;
  const effectiveDays = rangeMode === "preset"
    ? range
    : Math.max(1, Math.ceil((new Date(toDate) - new Date(fromDate)) / 86400000));

  // ── Auto-downgrade candleInterval if range is too short ───────
  useEffect(() => {
    const chosen = CANDLE_INTERVALS.find(c => c.value === candleInterval);
    if (chosen && effectiveDays < chosen.minDays) {
      // Find the largest interval that fits within the current range
      const best = [...CANDLE_INTERVALS]
        .filter(c => effectiveDays >= c.minDays)
        .pop(); // last = largest that still fits
      if (best) setCandleInterval(best.value);
    }
  }, [effectiveDays]); // eslint-disable-line

  const { bars:liveBars, isConnected, lastBarTime } = useLiveBars(symbol);
  const currentPrice = liveBars.length > 0 ? liveBars[liveBars.length-1].close : null;

  useEffect(() => { fetchSymbols().then(setSymbols).catch(()=>{}); }, []);

  const handlePreset = (days) => {
    setRangeMode("preset");
    setRange(days);
    setFromDate(daysAgoStr(days));
    setToDate(todayStr());
  };

  const handleCustomFrom = e => { setFromDate(e.target.value); setRangeMode("custom"); };
  const handleCustomTo   = e => { setToDate(e.target.value);   setRangeMode("custom"); };

  const loadIndicator = useCallback(() => {
    setLoadingInd(true);

    // Extend range so indicator has enough warm-up bars
    const extendedFrom = (() => {
      const d = new Date(effectiveFrom);
      d.setDate(d.getDate() - 150);
      return d.toISOString().split("T")[0];
    })();

    fetchIndicator(symbol, indicator, extendedFrom, windowSize)
      .then(data => setIndicatorData(data.data || []))
      .catch(()  => setIndicatorData([]))
      .finally(()=> setLoadingInd(false));
  }, [symbol, indicator, windowSize, effectiveFrom]);

  useEffect(() => { loadIndicator(); }, [loadIndicator]);

  return (
    <div style={S.page}>
      <nav style={S.nav}>
        <div style={S.navLeft}>
          <span style={S.navLogo}>📈 TemporalDB</span>
          <span style={S.navSubtitle}>Streaming</span>
        </div>
        <div style={S.navRight}>
          <span style={{...S.liveDot, background: isConnected?"#26a69a":"#ef5350"}}/>
          <span style={S.liveLabel}>{isConnected?"Streaming":"Connecting..."}</span>
          <span style={S.navUser}>👤 {user?.username}</span>
          <button onClick={logout} style={S.logoutBtn}>Logout</button>
        </div>
      </nav>

      <div style={S.body}>
        <div style={S.main}>

          {/* ── Controls ─────────────────────────────────────── */}
          <div style={S.controls}>

            {/* Symbol */}
            <div style={S.cg}>
              <label style={S.cl}>Symbol</label>
              <select value={symbol} onChange={e=>setSymbol(e.target.value)} style={S.select}>
                {symbols.map(s=><option key={s.symbol} value={s.symbol}>{s.symbol}</option>)}
              </select>
            </div>

            {/* Range presets */}
            <div style={S.cg}>
              <label style={S.cl}>Chart Range</label>
              <div style={S.rg}>
                {RANGES.map(r=>(
                  <button
                    key={r.label}
                    style={{
                      ...S.rb,
                      ...(rangeMode==="preset"&&range===r.days?S.rba:{}),
                    }}
                    onClick={()=>handlePreset(r.days)}
                  >{r.label}</button>
                ))}
              </div>
            </div>

            {/* Custom dates */}
            <div style={S.cg}>
              <label style={S.cl}>Custom Range</label>
              <div style={S.rg}>
                <div style={S.dateGroup}>
                  <span style={S.dateLabel}>From</span>
                  <input type="date" value={fromDate} max={toDate}
                    onChange={handleCustomFrom}
                    style={{...S.dateInput,...(rangeMode==="custom"?S.dateInputActive:{})}}/>
                </div>
                <div style={S.dateGroup}>
                  <span style={S.dateLabel}>To</span>
                  <input type="date" value={toDate} min={fromDate} max={todayStr()}
                    onChange={handleCustomTo}
                    style={{...S.dateInput,...(rangeMode==="custom"?S.dateInputActive:{})}}/>
                </div>
              </div>
            </div>

            {/* Candle width */}
            <div style={S.cg}>
              <label style={S.cl}>Candle Width ({barSpacing}px)</label>
              <div style={S.rg}>
                <input type="range" min={2} max={20} step={1} value={barSpacing}
                  onChange={e=>setBarSpacing(Number(e.target.value))} style={S.slider}/>
                <span style={S.sliderVal}>{barSpacing}px</span>
              </div>
            </div>

            {/* Candle interval — daily group always shown */}
            <div style={S.cg}>
              <label style={S.cl}>Candle Size</label>
              <div style={{...S.rg, flexWrap:"wrap", gap:3}}>
                {CANDLE_INTERVALS.map(ci => {
                  const disabled = effectiveDays < ci.minDays;
                  return (
                    <button
                      key={ci.value}
                      disabled={disabled}
                      title={disabled ? `Need ${ci.minDays}+ day range` : `${ci.label} candles`}
                      style={{
                        ...S.rb,
                        ...(candleInterval===ci.value ? S.rba : {}),
                        ...(disabled ? S.rbDisabled : {}),
                      }}
                      onClick={()=>{ if (!disabled) setCandleInterval(ci.value); }}
                    >{ci.label}</button>
                  );
                })}
              </div>
            </div>

          </div>

          {/* ── Chart ────────────────────────────────────────── */}
          <CandlestickChart
            symbol={symbol}
            range={effectiveDays}
            fromDate={effectiveFrom}
            toDate={effectiveTo}
            barSpacing={barSpacing}
            candleInterval={candleInterval}
            liveBars={liveBars}
            isConnected={isConnected}
            lastBarTime={lastBarTime}
          />

          {/* ── Indicators ───────────────────────────────────── */}
          <div style={S.controls}>
            <div style={S.cg}>
              <label style={S.cl}>Indicator</label>
              <div style={S.rg}>
                {INDICATORS.map(ind=>(
                  <button key={ind} style={{...S.rb,...(indicator===ind?S.rba:{})}}
                    onClick={()=>setIndicator(ind)}>{ind.toUpperCase()}</button>
                ))}
              </div>
            </div>
            <div style={S.cg}>
              <label style={S.cl}>Window</label>
              <div style={S.rg}>
                {[10,20,50,100].map(w=>(
                  <button key={w} style={{...S.rb,...(windowSize===w?S.rba:{})}}
                    onClick={()=>setWindowSize(w)}>{w}</button>
                ))}
              </div>
            </div>
          </div>

          {loadingInd
            ? <div style={S.loading}>Computing {indicator.toUpperCase()}...</div>
            : <IndicatorChart data={indicatorData} indicator={indicator}
                windowSize={windowSize} symbol={symbol}/>
          }
        </div>

        <div style={S.sidebar}>
          <TradingPanel symbol={symbol} currentPrice={currentPrice}/>
        </div>
      </div>
    </div>
  );
}

const S = {
  page:           {minHeight:"100vh",background:"#0a1520",fontFamily:"'Segoe UI',sans-serif",color:"#e0e0e0"},
  nav:            {display:"flex",justifyContent:"space-between",alignItems:"center",padding:"12px 24px",background:"#0d1b2a",borderBottom:"1px solid #1e3a5f",position:"sticky",top:0,zIndex:100},
  navLeft:        {display:"flex",alignItems:"center",gap:12},
  navLogo:        {color:"#e0e0e0",fontWeight:700,fontSize:18},
  navSubtitle:    {color:"#555",fontSize:12},
  navRight:       {display:"flex",alignItems:"center",gap:12},
  liveDot:        {width:8,height:8,borderRadius:"50%",flexShrink:0},
  liveLabel:      {color:"#aaa",fontSize:12},
  navUser:        {color:"#aaa",fontSize:13},
  logoutBtn:      {padding:"6px 14px",background:"transparent",border:"1px solid #1e3a5f",borderRadius:6,color:"#888",cursor:"pointer",fontSize:12},
  body:           {display:"flex",gap:16,padding:16,maxWidth:1400,margin:"0 auto"},
  main:           {flex:1,display:"flex",flexDirection:"column",gap:12,minWidth:0},
  sidebar:        {width:300,flexShrink:0},
  controls:       {display:"flex",flexWrap:"wrap",gap:16,padding:"12px 16px",background:"#0d1b2a",borderRadius:10,border:"1px solid #1e3a5f"},
  cg:             {display:"flex",flexDirection:"column",gap:6},
  cl:             {color:"#666",fontSize:11,fontWeight:600,letterSpacing:0.5},
  select:         {padding:"7px 12px",background:"#16213e",border:"1px solid #1e3a5f",borderRadius:6,color:"#e0e0e0",fontSize:13,cursor:"pointer"},
  rg:             {display:"flex",gap:4,alignItems:"center"},
  rb:             {padding:"6px 12px",background:"transparent",border:"1px solid #1e3a5f",borderRadius:6,color:"#666",cursor:"pointer",fontSize:12,fontWeight:600},
  rba:            {background:"#0f3460",color:"#4fc3f7",borderColor:"#4fc3f7"},
  rbDisabled:     {opacity:0.3,cursor:"not-allowed"},
  dateGroup:      {display:"flex",flexDirection:"column",gap:2},
  dateLabel:      {color:"#555",fontSize:10,fontWeight:600},
  dateInput:      {padding:"6px 8px",background:"#16213e",border:"1px solid #1e3a5f",borderRadius:6,color:"#888",fontSize:12,cursor:"pointer",outline:"none"},
  dateInputActive:{border:"1px solid #4fc3f7",color:"#4fc3f7"},
  slider:         {width:120,accentColor:"#4fc3f7",cursor:"pointer"},
  sliderVal:      {color:"#4fc3f7",fontSize:11,fontWeight:600,minWidth:32},
  loading:        {padding:"40px 0",textAlign:"center",color:"#555",fontSize:13},
};