import { useState, useEffect, useCallback } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import { formatDistanceToNow } from 'date-fns'

const PRIORITY_COLOR = { P0: 'var(--p0)', P1: 'var(--p1)', P2: 'var(--p2)', P3: 'var(--p3)' }
const PRIORITY_BG = { P0: 'var(--p0-dim)', P1: 'var(--p1-dim)', P2: 'var(--p2-dim)', P3: 'var(--p3-dim)' }
const STATUS_COLOR = {
  OPEN: 'var(--open)', INVESTIGATING: 'var(--investigating)',
  RESOLVED: 'var(--resolved)', CLOSED: 'var(--closed)'
}

function Badge({ text, color, bg }) {
  return (
    <span style={{
      display: 'inline-block', padding: '2px 8px', borderRadius: 4,
      fontSize: 11, fontWeight: 600, fontFamily: 'var(--font-mono)',
      color: color || 'var(--text)', background: bg || 'var(--surface2)',
      letterSpacing: 0.5,
    }}>{text}</span>
  )
}

function IncidentRow({ item }) {
  const created = new Date(item.created_at)
  return (
    <Link to={`/incident/${item.id}`}>
      <div className="animate-in" style={{
        display: 'grid', gridTemplateColumns: '80px 1fr 140px 120px 100px 80px',
        alignItems: 'center', gap: 12,
        padding: '12px 20px', borderBottom: '1px solid var(--border)',
        cursor: 'pointer', transition: 'background 0.1s',
        background: 'transparent',
      }}
        onMouseEnter={e => e.currentTarget.style.background = 'var(--surface)'}
        onMouseLeave={e => e.currentTarget.style.background = 'transparent'}
      >
        <Badge
          text={item.priority}
          color={PRIORITY_COLOR[item.priority]}
          bg={PRIORITY_BG[item.priority]}
        />
        <div>
          <div style={{ fontSize: 13, fontWeight: 500, color: 'var(--text)', marginBottom: 2 }}>
            {item.component_id}
          </div>
          <div style={{ fontSize: 12, color: 'var(--text3)', fontFamily: 'var(--font-mono)', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
            {item.alert_message?.substring(0, 60)}…
          </div>
        </div>
        <Badge text={item.status} color={STATUS_COLOR[item.status]} />
        <span style={{ fontSize: 12, color: 'var(--text2)', fontFamily: 'var(--font-mono)' }}>
          {item.component_type}
        </span>
        <span style={{ fontSize: 12, color: 'var(--text2)', fontFamily: 'var(--font-mono)' }}>
          {item.signal_count?.toLocaleString()} signals
        </span>
        <span style={{ fontSize: 11, color: 'var(--text3)', textAlign: 'right' }}>
          {formatDistanceToNow(created, { addSuffix: true })}
        </span>
      </div>
    </Link>
  )
}

export default function Dashboard() {
  const [items, setItems] = useState([])
  const [loading, setLoading] = useState(true)
  const [filter, setFilter] = useState('ALL')
  const [lastRefresh, setLastRefresh] = useState(null)

  const load = useCallback(async () => {
    try {
      const params = filter !== 'ALL' ? { status: filter } : {}
      const data = await api.getWorkItems({ ...params, limit: 100 })
      setItems(data)
      setLastRefresh(new Date())
    } catch (e) {
      console.error(e)
    } finally {
      setLoading(false)
    }
  }, [filter])

  useEffect(() => { load() }, [load])

  useEffect(() => {
    const id = setInterval(load, 5000)
    return () => clearInterval(id)
  }, [load])

  const filters = ['ALL', 'OPEN', 'INVESTIGATING', 'RESOLVED', 'CLOSED']

  return (
    <div style={{ height: '100%', display: 'flex', flexDirection: 'column' }}>
      {/* Header */}
      <div style={{
        padding: '16px 20px', borderBottom: '1px solid var(--border)',
        display: 'flex', alignItems: 'center', justifyContent: 'space-between',
        background: 'var(--surface)',
      }}>
        <div>
          <h1 style={{ fontSize: 16, fontWeight: 600, color: 'var(--text)' }}>Live Incident Feed</h1>
          {lastRefresh && (
            <div style={{ fontSize: 11, color: 'var(--text3)', marginTop: 2, fontFamily: 'var(--font-mono)' }}>
              Last refresh: {lastRefresh.toLocaleTimeString()} · Auto-refreshes every 5s
            </div>
          )}
        </div>
        <div style={{ display: 'flex', gap: 6 }}>
          {filters.map(f => (
            <button key={f} onClick={() => setFilter(f)} style={{
              padding: '5px 12px', borderRadius: 'var(--radius)',
              fontSize: 12, fontWeight: 500,
              background: filter === f ? 'var(--accent)' : 'var(--surface2)',
              color: filter === f ? '#fff' : 'var(--text2)',
              border: '1px solid',
              borderColor: filter === f ? 'var(--accent)' : 'var(--border2)',
              transition: 'all 0.15s',
            }}>{f}</button>
          ))}
        </div>
      </div>

      {/* Table header */}
      <div style={{
        display: 'grid', gridTemplateColumns: '80px 1fr 140px 120px 100px 80px',
        gap: 12, padding: '8px 20px',
        fontSize: 11, color: 'var(--text3)', fontWeight: 600,
        letterSpacing: 0.8, textTransform: 'uppercase',
        borderBottom: '1px solid var(--border)', background: 'var(--surface)',
      }}>
        <span>Priority</span><span>Component</span><span>Status</span>
        <span>Type</span><span>Signals</span><span style={{ textAlign: 'right' }}>Age</span>
      </div>

      {/* Rows */}
      <div style={{ flex: 1, overflow: 'auto' }}>
        {loading ? (
          <div style={{ padding: 40, textAlign: 'center', color: 'var(--text3)', fontFamily: 'var(--font-mono)' }}>
            Loading incidents...
          </div>
        ) : items.length === 0 ? (
          <div style={{ padding: 60, textAlign: 'center', color: 'var(--text3)' }}>
            <div style={{ fontSize: 32, marginBottom: 12 }}>✓</div>
            <div style={{ fontFamily: 'var(--font-mono)' }}>No incidents found</div>
          </div>
        ) : (
          items.map(item => <IncidentRow key={item.id} item={item} />)
        )}
      </div>
    </div>
  )
}
