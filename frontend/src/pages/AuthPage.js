// src/pages/AuthPage.js — Glassmorphism / premium white-glass redesign
import { useState, useEffect, useLayoutEffect } from 'react';
import { useAuth } from '../context/AuthContext';
import { login, register } from '../api';

/* ─── Animated background particle ─────────────────────────────────────────── */
function Orb({ style }) {
  return <div style={{ position: 'absolute', borderRadius: '50%', filter: 'blur(80px)', pointerEvents: 'none', ...style }} />;
}

/* ─── Floating mini candlestick SVG decoration ──────────────────────────────── */
function CandleSVG() {
  return (
    <svg width="260" height="90" viewBox="0 0 260 90" fill="none" style={{ opacity: 0.07, position: 'absolute', bottom: 28, left: 28, pointerEvents: 'none' }}>
      {/* wicks */}
      {[20,50,80,110,140,170,200,230].map((x, i) => (
        <line key={x} x1={x} y1={10 + (i % 3) * 8} x2={x} y2={80 - (i % 4) * 6} stroke="white" strokeWidth="1.5" />
      ))}
      {/* bodies */}
      {[
        [12,32,16,30],[42,24,16,28],[72,18,16,40],[102,40,16,22],
        [132,30,16,34],[162,22,16,30],[192,28,16,26],[222,20,16,38],
      ].map(([x,y,w,h],i) => (
        <rect key={x} x={x-w/2} y={y} width={w} height={h} rx="2" fill={i%2===0 ? 'rgba(255,255,255,0.6)' : 'rgba(255,255,255,0.25)'} />
      ))}
    </svg>
  );
}

export default function AuthPage() {
  const { loginSuccess } = useAuth();
  const [mode,    setMode]    = useState('login');
  const [form,    setForm]    = useState({ username: '', email: '', password: '' });
  const [error,   setError]   = useState('');
  const [loading, setLoading] = useState(false);
  const [focused, setFocused] = useState('');
  const [mounted, setMounted] = useState(false);

  useLayoutEffect(() => {
    // Body has overflow:hidden for the trading app; auth page must override.
    document.body.classList.add('glass-auth-body');
    return () => document.body.classList.remove('glass-auth-body');
  }, []);

  useEffect(() => { setMounted(true); }, []);

  const handleChange = (e) => {
    setForm(prev => ({ ...prev, [e.target.name]: e.target.value }));
    setError('');
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError('');
    try {
      let data;
      if (mode === 'login') {
        data = await login(form.username, form.password);
      } else {
        data = await register(form.username, form.email, form.password);
      }
      loginSuccess(data.token, data.user);
    } catch (err) {
      setError(err.response?.data?.error || 'Something went wrong');
    } finally {
      setLoading(false);
    }
  };

  const switchMode = (m) => { setMode(m); setError(''); setForm({ username: '', email: '', password: '' }); };

  return (
    <div style={S.page}>
      {/* ── Rich animated background ─────────────────────────────────────── */}
      <Orb style={{ width: 520, height: 520, top: -120, left: -100, background: 'radial-gradient(circle, rgba(99,102,241,0.55) 0%, rgba(139,92,246,0.3) 60%, transparent 100%)' }} />
      <Orb style={{ width: 400, height: 400, bottom: -80, right: -60, background: 'radial-gradient(circle, rgba(16,185,129,0.4) 0%, rgba(5,150,105,0.2) 60%, transparent 100%)' }} />
      <Orb style={{ width: 300, height: 300, top: '40%', right: '15%', background: 'radial-gradient(circle, rgba(245,158,11,0.25) 0%, transparent 70%)' }} />
      <Orb style={{ width: 200, height: 200, bottom: '25%', left: '10%', background: 'radial-gradient(circle, rgba(239,68,68,0.2) 0%, transparent 70%)' }} />

      {/* ── Fine grid overlay ────────────────────────────────────────────── */}
      <div style={S.gridOverlay} />

      {/* ── Branding wordmark (top-left) ─────────────────────────────────── */}
      <div style={S.topBrand}>
        <span style={S.brandIcon}>📈</span>
        <span style={S.brandName}>TemporalDB <span style={S.brandPro}>Pro</span></span>
      </div>

      {/* ── Glass card ───────────────────────────────────────────────────── */}
      <div style={{ ...S.cardWrap, opacity: mounted ? 1 : 0, transform: mounted ? 'translateY(0)' : 'translateY(24px)' }}>

        {/* Card glossy highlight stripe */}
        <div style={S.glossStripe} />

        {/* Candlestick decoration */}
        <CandleSVG />

        {/* ── Card header ─────────────────────────────────────────────────── */}
        <div style={S.header}>
          <div style={S.logoCircle}>📈</div>
          <h1 style={S.title}>
            {mode === 'login' ? 'Welcome back' : 'Create account'}
          </h1>
          <p style={S.subtitle}>
            {mode === 'login'
              ? 'Sign in to your trading dashboard'
              : 'Start trading with ₹1,00,000 paper money'}
          </p>
        </div>

        {/* ── Mode tabs ───────────────────────────────────────────────────── */}
        <div style={S.tabWrap}>
          <div style={{ ...S.tabSlider, left: mode === 'login' ? 4 : 'calc(50% + 0px)', width: 'calc(50% - 4px)' }} />
          {['login', 'register'].map(m => (
            <button
              key={m}
              style={{ ...S.tabBtn, color: mode === m ? '#1e1b4b' : 'rgba(255,255,255,0.55)' }}
              onClick={() => switchMode(m)}
            >
              {m === 'login' ? 'Sign In' : 'Register'}
            </button>
          ))}
        </div>

        {/* ── Error ───────────────────────────────────────────────────────── */}
        {error && (
          <div style={S.errorBox}>
            <span style={{ marginRight: 7, fontSize: 15 }}>⚠️</span>{error}
          </div>
        )}

        {/* ── Form ────────────────────────────────────────────────────────── */}
        <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>

          {/* Username */}
          <GlassField
            label="Username"
            name="username"
            type="text"
            value={form.username}
            placeholder="Enter your username"
            autoComplete="username"
            required
            focused={focused === 'username'}
            onFocus={() => setFocused('username')}
            onBlur={() => setFocused('')}
            onChange={handleChange}
            icon="👤"
          />

          {/* Email (register only) */}
          {mode === 'register' && (
            <GlassField
              label="Email"
              name="email"
              type="email"
              value={form.email}
              placeholder="you@example.com"
              autoComplete="email"
              required
              focused={focused === 'email'}
              onFocus={() => setFocused('email')}
              onBlur={() => setFocused('')}
              onChange={handleChange}
              icon="✉️"
            />
          )}

          {/* Password */}
          <GlassField
            label="Password"
            name="password"
            type="password"
            value={form.password}
            placeholder="••••••••"
            autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
            required
            minLength={6}
            focused={focused === 'password'}
            onFocus={() => setFocused('password')}
            onBlur={() => setFocused('')}
            onChange={handleChange}
            icon="🔒"
          />

          {/* Bonus note (register) */}
          {mode === 'register' && (
            <div style={S.bonusNote}>
              🎁 <strong>₹1,00,000</strong> in paper funds deposited on signup
            </div>
          )}

          {/* Submit */}
          <button type="submit" disabled={loading} style={{ ...S.submitBtn, opacity: loading ? 0.75 : 1 }} className="glass-submit">
            {loading
              ? <><span style={S.btnSpinner} />&nbsp;Please wait…</>
              : mode === 'login' ? '→  Sign In' : '→  Create Account'
            }
          </button>
        </form>

        {/* ── Footer toggle ────────────────────────────────────────────────── */}
        <p style={S.footerToggle}>
          {mode === 'login'
            ? <>No account?&nbsp;<span style={S.toggleLink} className="glass-toggle-link" onClick={() => switchMode('register')}>Create one →</span></>
            : <>Already registered?&nbsp;<span style={S.toggleLink} className="glass-toggle-link" onClick={() => switchMode('login')}>Sign in →</span></>
          }
        </p>

        {/* Divider + trust badges */}
        <div style={S.trustRow}>
          {['🔐 Secure','🏦 Paper trading'].map(t => (
            <span key={t} style={S.trustBadge}>{t}</span>
          ))}
        </div>

      </div>
    </div>
  );
}

/* ── Reusable glassmorphic input field ────────────────────────────────────── */
function GlassField({ label, icon, focused, ...inputProps }) {
  return (
    <div>
      <label style={S.fieldLabel}>{label}</label>
      <div style={{ ...S.fieldWrap, boxShadow: focused ? '0 0 0 2px rgba(139,92,246,0.6), inset 0 1px 1px rgba(255,255,255,0.08)' : 'inset 0 1px 1px rgba(255,255,255,0.06)' }}>
        <span style={S.fieldIcon}>{icon}</span>
        <input style={S.fieldInput} className="glass-input" {...inputProps} />
      </div>
    </div>
  );
}

/* ── Styles ──────────────────────────────────────────────────────────────── */
const S = {
  page: {
    minHeight: '100vh',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    background: 'linear-gradient(135deg, #0f0c29 0%, #1a1040 30%, #1e3a5f 60%, #0b2a3e 100%)',
    position: 'relative',
    overflow: 'hidden',
    padding: '24px 16px',
    fontFamily: "'Inter', sans-serif",
  },
  gridOverlay: {
    position: 'absolute', inset: 0, pointerEvents: 'none',
    backgroundImage: `
      linear-gradient(rgba(255,255,255,0.025) 1px, transparent 1px),
      linear-gradient(90deg, rgba(255,255,255,0.025) 1px, transparent 1px)
    `,
    backgroundSize: '44px 44px',
    maskImage: 'radial-gradient(ellipse at center, black 40%, transparent 80%)',
  },
  topBrand: {
    position: 'absolute', top: 28, left: 36,
    display: 'flex', alignItems: 'center', gap: 10,
  },
  brandIcon: { fontSize: 22 },
  brandName: {
    fontSize: 17, fontWeight: 800, color: 'rgba(255,255,255,0.92)',
    letterSpacing: '-0.02em',
  },
  brandPro: { color: '#a78bfa' },

  /* Card */
  cardWrap: {
    position: 'relative',
    width: '100%',
    maxWidth: 420,
    background: 'rgba(255,255,255,0.10)',
    backdropFilter: 'blur(28px) saturate(180%)',
    WebkitBackdropFilter: 'blur(28px) saturate(180%)',
    border: '1px solid rgba(255,255,255,0.22)',
    borderRadius: 24,
    padding: '40px 36px 32px',
    boxShadow: `
      0 32px 80px rgba(0,0,0,0.45),
      0 8px 20px rgba(0,0,0,0.25),
      inset 0 1px 0 rgba(255,255,255,0.3)
    `,
    transition: 'opacity 0.5s ease, transform 0.5s ease',
    overflow: 'hidden',
  },
  glossStripe: {
    position: 'absolute', top: 0, left: 0, right: 0, height: 2,
    background: 'linear-gradient(90deg, transparent, rgba(255,255,255,0.6) 40%, rgba(167,139,250,0.8) 60%, transparent)',
    borderRadius: '24px 24px 0 0',
  },

  /* Header */
  header: { textAlign: 'center', marginBottom: 28 },
  logoCircle: {
    fontSize: 38, marginBottom: 14,
    display: 'inline-flex', alignItems: 'center', justifyContent: 'center',
    width: 70, height: 70, borderRadius: '50%',
    background: 'linear-gradient(135deg, rgba(139,92,246,0.4), rgba(16,185,129,0.3))',
    border: '1px solid rgba(255,255,255,0.25)',
    boxShadow: '0 8px 24px rgba(139,92,246,0.3)',
  },
  title: {
    color: '#fff', fontSize: 26, fontWeight: 800,
    letterSpacing: '-0.03em', margin: '0 0 6px',
  },
  subtitle: {
    color: 'rgba(255,255,255,0.55)', fontSize: 13.5, margin: 0, fontWeight: 400,
  },

  /* Mode tabs */
  tabWrap: {
    position: 'relative',
    display: 'flex',
    background: 'rgba(255,255,255,0.08)',
    border: '1px solid rgba(255,255,255,0.14)',
    borderRadius: 12,
    padding: 4,
    marginBottom: 22,
  },
  tabSlider: {
    position: 'absolute',
    top: 4, bottom: 4,
    background: 'rgba(255,255,255,0.92)',
    borderRadius: 9,
    boxShadow: '0 2px 8px rgba(0,0,0,0.18)',
    transition: 'left 0.25s cubic-bezier(0.4,0,0.2,1)',
    width: 'calc(50% - 4px)',
  },
  tabBtn: {
    flex: 1, height: 34, border: 'none', background: 'transparent',
    fontFamily: "'Inter', sans-serif",
    fontSize: 13.5, fontWeight: 700, cursor: 'pointer',
    position: 'relative', zIndex: 1, transition: 'color 0.2s ease',
    letterSpacing: '-0.01em',
  },

  /* Error */
  errorBox: {
    display: 'flex', alignItems: 'center',
    padding: '10px 14px',
    background: 'rgba(239,68,68,0.15)',
    border: '1px solid rgba(239,68,68,0.35)',
    borderRadius: 10,
    color: '#fca5a5', fontSize: 12.5,
    backdropFilter: 'blur(4px)',
    marginBottom: 2,
  },

  /* Form fields */
  fieldLabel: {
    display: 'block',
    fontSize: 11.5, fontWeight: 700, letterSpacing: '0.05em',
    textTransform: 'uppercase',
    color: 'rgba(255,255,255,0.6)',
    marginBottom: 6,
  },
  fieldWrap: {
    display: 'flex', alignItems: 'center',
    background: 'rgba(255,255,255,0.08)',
    border: '1px solid rgba(255,255,255,0.18)',
    borderRadius: 11,
    overflow: 'hidden',
    transition: 'box-shadow 0.15s ease',
  },
  fieldIcon: {
    padding: '0 12px',
    fontSize: 15,
    color: 'rgba(255,255,255,0.5)',
    flexShrink: 0,
    userSelect: 'none',
  },
  fieldInput: {
    flex: 1, height: 44,
    background: 'transparent',
    border: 'none', outline: 'none',
    color: '#fff',
    fontSize: 14, fontFamily: "'Inter', sans-serif",
    paddingRight: 14,
    letterSpacing: '0.01em',
    // placeholder & autofill handled via .glass-input CSS class
  },

  /* Bonus note */
  bonusNote: {
    padding: '10px 14px',
    background: 'rgba(16,185,129,0.12)',
    border: '1px solid rgba(16,185,129,0.3)',
    borderRadius: 10,
    color: '#6ee7b7', fontSize: 12.5,
  },

  /* Submit button */
  submitBtn: {
    display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 8,
    width: '100%', height: 48,
    background: 'linear-gradient(135deg, #8b5cf6 0%, #6366f1 50%, #4f46e5 100%)',
    border: 'none', borderRadius: 12,
    color: '#fff', fontSize: 15, fontWeight: 800,
    fontFamily: "'Inter', sans-serif",
    letterSpacing: '-0.01em',
    cursor: 'pointer',
    boxShadow: '0 4px 20px rgba(99,102,241,0.5), 0 1px 3px rgba(0,0,0,0.3), inset 0 1px 0 rgba(255,255,255,0.2)',
    transition: 'opacity 0.15s, transform 0.12s, box-shadow 0.15s',
    marginTop: 4,
  },
  btnSpinner: {
    display: 'inline-block',
    width: 14, height: 14,
    border: '2px solid rgba(255,255,255,0.3)',
    borderTopColor: '#fff',
    borderRadius: '50%',
    animation: 'spin 0.7s linear infinite',
  },

  /* Footer */
  footerToggle: {
    textAlign: 'center', marginTop: 18,
    fontSize: 13, color: 'rgba(255,255,255,0.45)',
  },
  toggleLink: {
    color: '#a78bfa', fontWeight: 700, cursor: 'pointer',
    transition: 'color 0.15s',
  },

  /* Trust badges */
  trustRow: {
    display: 'flex', justifyContent: 'center', gap: 10,
    marginTop: 20, paddingTop: 16,
    borderTop: '1px solid rgba(255,255,255,0.1)',
    flexWrap: 'wrap',
  },
  trustBadge: {
    fontSize: 11, fontWeight: 600,
    color: 'rgba(255,255,255,0.4)',
    padding: '4px 10px',
    background: 'rgba(255,255,255,0.06)',
    border: '1px solid rgba(255,255,255,0.12)',
    borderRadius: 20,
    letterSpacing: '0.03em',
  },
};
