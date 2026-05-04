import { useState, useEffect } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { api } from './api/client'

const PRIORITY_COLOR = { P0: 'var(--p0)', P1: 'var(--p1)', P2: 'var(--p2)', P3: 'var(--p3)' }

export default function App({ children }) {
  const [health, setHealth] = useState(null)
  const [stats, setStats] = useState(null)
  const loc = useLocation()

  useEffect(() => {
    const fetchAll = async () => {
      try {
        const [h, s] = await Promise.all([api.health(), api.getDashboard()])
        setHealth(h)
        setStats(s)
      } catch (e) {}
    }
    fetchAll()
    const id = setInterval(fetchAll, 8000)
    return () => clearInterval(id)
  }, [])

  return (
    <div style={{ display: 'flex', height: '100vh', overflow: 'hidden' }}>
      {/* Sidebar */}
      <aside style={{
        width: 220, background: 'var(--surface)', borderRight: '1px solid var(--border)',
        display: 'flex', flexDirection: 'column', flexShrink: 0
      }}>
        {/* Logo */}
        <div style={{ padding: '20px 18px 16px', borderBottom: '1px solid var(--border)' }}>
          <div style={{ fontFamily: 'var(--font-mono)', fontSize: 13, fontWeight: 700, letterSpacing: 2, color: 'var(--accent)' }}>IMS</div>
          <div style={{ fontSize: 11, color: 'var(--text3)', marginTop: 2 }}>Incident Management</div>
        </div>

        {/* Stats */}
        {stats && (
          <div style={{ padding: '14px 18px', borderBottom: '1px solid var(--border)' }}>
            {[
              { label: 'Open', val: stats.total_open, color: 'var(--open)' },
              { label: 'Investigating', val: stats.total_investigating, color: 'var(--investigating)' },
              { label: 'Resolved', val: stats.total_resolved, color: 'var(--resolved)' },
              { label: 'Closed', val: stats.total_closed, color: 'var(--closed)' },
            ].map(s => (
              <div key={s.label} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6 }}>
                <span style={{ fontSize: 12, color: 'var(--text2)' }}>{s.label}</span>
                <span style={{ fontSize: 13, fontWeight: 600, color: s.color, fontFamily: 'var(--font-mono)' }}>{s.val}</span>
              </div>
            ))}
            {stats.avg_mttr_seconds != null && (
              <div style={{ marginTop: 8, padding: '6px 8px', background: 'var(--surface2)', borderRadius: 'var(--radius)', fontSize: 11 }}>
                <span style={{ color: 'var(--text3)' }}>Avg MTTR </span>
                <span style={{ color: 'var(--text)', fontFamily: 'var(--font-mono)' }}>
                  {Math.round(stats.avg_mttr_seconds / 60)}m
                </span>
              </div>
            )}
          </div>
        )}

        {/* Nav */}
        <nav style={{ padding: '10px 10px', flex: 1 }}>
          {[{ to: '/', label: 'Live Feed', icon: '◉' }].map(n => (
            <Link key={n.to} to={n.to}>
              <div style={{
                display: 'flex', alignItems: 'center', gap: 8, padding: '8px 10px',
                borderRadius: 'var(--radius)', marginBottom: 2,
                background: loc.pathname === n.to ? 'var(--accent-dim)' : 'transparent',
                color: loc.pathname === n.to ? 'var(--accent)' : 'var(--text2)',
                fontSize: 13, fontWeight: 500,
                transition: 'all 0.15s',
              }}>
                <span style={{ fontSize: 10 }}>{n.icon}</span> {n.label}
              </div>
            </Link>
          ))}
        </nav>

        {/* Health */}
        <div style={{ padding: '12px 18px', borderTop: '1px solid var(--border)', fontSize: 11 }}>
          {health ? (
            <>
              <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginBottom: 6 }}>
                <div style={{
                  width: 7, height: 7, borderRadius: '50%',
                  background: health.status === 'ok' ? 'var(--resolved)' : 'var(--p1)',
                  animation: 'pulse-dot 2s infinite'
                }} />
                <span style={{ color: 'var(--text2)', textTransform: 'uppercase', letterSpacing: 1 }}>
                  {health.status}
                </span>
              </div>
              {Object.entries(health.services || {}).map(([svc, st]) => (
                <div key={svc} style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 3 }}>
                  <span style={{ color: 'var(--text3)' }}>{svc}</span>
                  <span style={{ color: st === 'ok' ? 'var(--resolved)' : 'var(--p0)', fontFamily: 'var(--font-mono)' }}>
                    {st === 'ok' ? '✓' : '✗'}
                  </span>
                </div>
              ))}
            </>
          ) : (
            <span style={{ color: 'var(--text3)' }}>Connecting...</span>
          )}
        </div>
      </aside>

      {/* Main */}
      <main style={{ flex: 1, overflow: 'auto' }}>
        {children}
      </main>
    </div>
  )
}
