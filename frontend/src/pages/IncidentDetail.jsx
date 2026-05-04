import { useState, useEffect } from 'react'
import { useParams, useNavigate, Link } from 'react-router-dom'
import { api } from '../api/client'
import { format } from 'date-fns'

const PRIORITY_COLOR = { P0: 'var(--p0)', P1: 'var(--p1)', P2: 'var(--p2)', P3: 'var(--p3)' }
const STATUS_COLOR = {
  OPEN: 'var(--open)', INVESTIGATING: 'var(--investigating)',
  RESOLVED: 'var(--resolved)', CLOSED: 'var(--closed)'
}

const TRANSITIONS = {
  OPEN: ['INVESTIGATING'],
  INVESTIGATING: ['OPEN', 'RESOLVED'],
  RESOLVED: ['INVESTIGATING', 'CLOSED'],
  CLOSED: [],
}

const RCA_CATEGORIES = [
  'RESOURCE_EXHAUSTION', 'NETWORK_PARTITION', 'SOFTWARE_BUG',
  'CONFIGURATION_ERROR', 'INFRASTRUCTURE_FAILURE', 'DEPENDENCY_FAILURE',
  'SECURITY_INCIDENT', 'HUMAN_ERROR', 'UNKNOWN',
]

function fmt(ts) {
  if (!ts) return '—'
  try { return format(new Date(ts), 'MMM d, HH:mm:ss') } catch { return ts }
}

function fmtToInput(ts) {
  if (!ts) return ''
  try { return format(new Date(ts), "yyyy-MM-dd'T'HH:mm") } catch { return '' }
}

export default function IncidentDetail() {
  const { id } = useParams()
  const nav = useNavigate()

  const [wi, setWi] = useState(null)
  const [signals, setSignals] = useState([])
  const [loading, setLoading] = useState(true)
  const [tab, setTab] = useState('signals')
  const [transitioning, setTransitioning] = useState(false)
  const [error, setError] = useState(null)

  // RCA form state
  const [rca, setRca] = useState({
    root_cause_category: '',
    fix_applied: '',
    prevention_steps: '',
    start_time: '',
    end_time: '',
  })

  useEffect(() => {
    const load = async () => {
      try {
        const [w, s] = await Promise.all([api.getWorkItem(id), api.getWorkItemSignals(id, 50)])
        setWi(w)
        setSignals(s.signals || [])
        // Pre-populate RCA from existing if present
        if (w.rca) setRca({
          root_cause_category: w.rca.root_cause_category || '',
          fix_applied: w.rca.fix_applied || '',
          prevention_steps: w.rca.prevention_steps || '',
          start_time: fmtToInput(w.rca.start_time),
          end_time: fmtToInput(w.rca.end_time),
        })
      } catch (e) {
        setError('Failed to load incident')
      } finally {
        setLoading(false)
      }
    }
    load()
  }, [id])

  const transition = async (targetStatus) => {
    setTransitioning(true)
    setError(null)
    try {
      const body = { status: targetStatus }
      if (targetStatus === 'CLOSED') {
        body.rca = {
          ...rca,
          start_time: new Date(rca.start_time).toISOString(),
          end_time: new Date(rca.end_time).toISOString(),
        }
      }
      const updated = await api.transitionWorkItem(id, body)
      setWi(prev => ({ ...prev, ...updated }))
    } catch (e) {
      setError(e.message)
    } finally {
      setTransitioning(false)
    }
  }

  if (loading) return (
    <div style={{ padding: 40, color: 'var(--text3)', fontFamily: 'var(--font-mono)' }}>Loading...</div>
  )
  if (!wi) return (
    <div style={{ padding: 40, color: 'var(--p0)' }}>Incident not found.</div>
  )

  const allowedTransitions = TRANSITIONS[wi.status] || []

  return (
    <div style={{ height: '100%', overflow: 'auto', padding: '20px 24px' }}>
      {/* Back */}
      <Link to="/" style={{ fontSize: 12, color: 'var(--text3)', display: 'inline-flex', alignItems: 'center', gap: 4, marginBottom: 16 }}>
        ← Back to Feed
      </Link>

      {/* Header */}
      <div style={{
        background: 'var(--surface)', border: '1px solid var(--border)',
        borderRadius: 'var(--radius-lg)', padding: '18px 20px', marginBottom: 16
      }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
          <div>
            <div style={{ display: 'flex', gap: 8, alignItems: 'center', marginBottom: 8 }}>
              <span style={{
                padding: '2px 10px', borderRadius: 4, fontSize: 12, fontWeight: 700,
                fontFamily: 'var(--font-mono)', color: PRIORITY_COLOR[wi.priority],
                background: `${PRIORITY_COLOR[wi.priority]}20`,
              }}>{wi.priority}</span>
              <span style={{
                padding: '2px 10px', borderRadius: 4, fontSize: 12,
                color: STATUS_COLOR[wi.status], background: `${STATUS_COLOR[wi.status]}20`,
                fontFamily: 'var(--font-mono)', fontWeight: 600,
              }}>{wi.status}</span>
            </div>
            <h1 style={{ fontSize: 20, fontWeight: 600, color: 'var(--text)', marginBottom: 4 }}>
              {wi.component_id}
            </h1>
            <p style={{ fontSize: 13, color: 'var(--text2)', maxWidth: 600 }}>{wi.alert_message}</p>
          </div>
          <div style={{ textAlign: 'right', fontSize: 12, color: 'var(--text3)', fontFamily: 'var(--font-mono)' }}>
            <div>ID: {wi.id?.substring(0, 8)}...</div>
            <div>Created: {fmt(wi.created_at)}</div>
            {wi.mttr_seconds && <div style={{ color: 'var(--resolved)', marginTop: 4 }}>
              MTTR: {Math.round(wi.mttr_seconds / 60)}m
            </div>}
          </div>
        </div>

        {/* Metrics */}
        <div style={{ display: 'flex', gap: 16, marginTop: 14, paddingTop: 14, borderTop: '1px solid var(--border)' }}>
          {[
            { label: 'Signal Count', val: wi.signal_count?.toLocaleString() },
            { label: 'Component Type', val: wi.component_type },
            { label: 'Notify Teams', val: (wi.notify_teams || []).join(', ') || '—' },
            { label: 'Updated', val: fmt(wi.updated_at) },
          ].map(m => (
            <div key={m.label} style={{ flex: 1, padding: '10px 14px', background: 'var(--surface2)', borderRadius: 'var(--radius)' }}>
              <div style={{ fontSize: 11, color: 'var(--text3)', marginBottom: 4, textTransform: 'uppercase', letterSpacing: 0.8 }}>{m.label}</div>
              <div style={{ fontSize: 13, color: 'var(--text)', fontFamily: 'var(--font-mono)' }}>{m.val}</div>
            </div>
          ))}
        </div>

        {/* Transition buttons */}
        {allowedTransitions.length > 0 && (
          <div style={{ marginTop: 14, display: 'flex', gap: 8 }}>
            {allowedTransitions.map(t => (
              <button key={t} onClick={() => transition(t)} disabled={transitioning} style={{
                padding: '7px 16px', borderRadius: 'var(--radius)', fontSize: 13, fontWeight: 500,
                background: t === 'CLOSED' ? 'var(--resolved)' : 'var(--accent)',
                color: '#fff', border: 'none', opacity: transitioning ? 0.6 : 1,
                transition: 'opacity 0.15s',
              }}>
                {transitioning ? '...' : `→ ${t}`}
              </button>
            ))}
          </div>
        )}

        {error && (
          <div style={{
            marginTop: 12, padding: '10px 14px', background: 'var(--p0-dim)',
            border: '1px solid var(--p0)', borderRadius: 'var(--radius)',
            color: 'var(--p0)', fontSize: 13,
          }}>
            ⚠ {error}
          </div>
        )}
      </div>

      {/* Tabs */}
      <div style={{ display: 'flex', gap: 2, marginBottom: 12 }}>
        {[
          { key: 'signals', label: `Raw Signals (${signals.length})` },
          { key: 'rca', label: 'RCA Form' },
        ].map(t => (
          <button key={t.key} onClick={() => setTab(t.key)} style={{
            padding: '7px 16px', borderRadius: 'var(--radius)', fontSize: 13,
            background: tab === t.key ? 'var(--accent)' : 'var(--surface)',
            color: tab === t.key ? '#fff' : 'var(--text2)',
            border: `1px solid ${tab === t.key ? 'var(--accent)' : 'var(--border)'}`,
            transition: 'all 0.15s',
          }}>{t.label}</button>
        ))}
      </div>

      {/* Signals Tab */}
      {tab === 'signals' && (
        <div style={{ background: 'var(--surface)', border: '1px solid var(--border)', borderRadius: 'var(--radius-lg)', overflow: 'hidden' }}>
          {signals.length === 0 ? (
            <div style={{ padding: 40, textAlign: 'center', color: 'var(--text3)' }}>
              No signals linked yet. Signals appear once debounce threshold is reached.
            </div>
          ) : signals.map((s, i) => (
            <div key={i} style={{
              padding: '10px 16px', borderBottom: '1px solid var(--border)',
              display: 'grid', gridTemplateColumns: '160px 140px 1fr 120px', gap: 12, alignItems: 'center',
            }}>
              <span style={{ fontSize: 11, color: 'var(--text3)', fontFamily: 'var(--font-mono)' }}>
                {fmt(s.timestamp)}
              </span>
              <span style={{
                fontSize: 11, fontWeight: 600, fontFamily: 'var(--font-mono)',
                color: s.severity === 'ERROR' || s.severity === 'CRITICAL' ? 'var(--p0)' : 'var(--p2)',
              }}>{s.severity}</span>
              <span style={{ fontSize: 12, color: 'var(--text2)' }}>{s.message}</span>
              <span style={{ fontSize: 11, color: 'var(--text3)', fontFamily: 'var(--font-mono)', textAlign: 'right' }}>
                {s.error_code}
              </span>
            </div>
          ))}
        </div>
      )}

      {/* RCA Form Tab */}
      {tab === 'rca' && (
        <div style={{
          background: 'var(--surface)', border: '1px solid var(--border)',
          borderRadius: 'var(--radius-lg)', padding: '20px',
        }}>
          {wi.status === 'CLOSED' && wi.rca ? (
            <div style={{ padding: '14px 16px', background: 'rgba(34,197,94,0.08)', border: '1px solid rgba(34,197,94,0.3)', borderRadius: 'var(--radius)', marginBottom: 16 }}>
              <div style={{ color: 'var(--resolved)', fontWeight: 600, marginBottom: 4 }}>✓ RCA Completed</div>
              <div style={{ fontSize: 12, color: 'var(--text2)' }}>This incident is closed. MTTR: {wi.mttr_seconds ? `${Math.round(wi.mttr_seconds / 60)}m` : '—'}</div>
            </div>
          ) : (
            <div style={{ padding: '10px 14px', background: 'var(--p2-dim)', border: '1px solid rgba(234,179,8,0.3)', borderRadius: 'var(--radius)', marginBottom: 16, fontSize: 13, color: 'var(--p2)' }}>
              ⚠ RCA is required before closing this incident.
            </div>
          )}

          <div style={{ display: 'grid', gap: 14 }}>
            {/* Root Cause Category */}
            <div>
              <label style={{ fontSize: 12, color: 'var(--text3)', display: 'block', marginBottom: 6, textTransform: 'uppercase', letterSpacing: 0.8 }}>
                Root Cause Category *
              </label>
              <select
                value={rca.root_cause_category}
                onChange={e => setRca(r => ({ ...r, root_cause_category: e.target.value }))}
                disabled={wi.status === 'CLOSED'}
                style={{ width: '100%', background: 'var(--surface2)', color: 'var(--text)', border: '1px solid var(--border2)', borderRadius: 'var(--radius)', padding: '8px 12px', fontSize: 13 }}
              >
                <option value="">Select category...</option>
                {RCA_CATEGORIES.map(c => <option key={c} value={c}>{c.replace(/_/g, ' ')}</option>)}
              </select>
            </div>

            {/* Time pickers */}
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12 }}>
              {[
                { key: 'start_time', label: 'Incident Start *' },
                { key: 'end_time', label: 'Incident End *' },
              ].map(f => (
                <div key={f.key}>
                  <label style={{ fontSize: 12, color: 'var(--text3)', display: 'block', marginBottom: 6, textTransform: 'uppercase', letterSpacing: 0.8 }}>
                    {f.label}
                  </label>
                  <input
                    type="datetime-local"
                    value={rca[f.key]}
                    onChange={e => setRca(r => ({ ...r, [f.key]: e.target.value }))}
                    disabled={wi.status === 'CLOSED'}
                    style={{ width: '100%', colorScheme: 'dark' }}
                  />
                </div>
              ))}
            </div>

            {/* Text areas */}
            {[
              { key: 'fix_applied', label: 'Fix Applied *', placeholder: 'Describe the fix that was applied to resolve the incident...' },
              { key: 'prevention_steps', label: 'Prevention Steps *', placeholder: 'What steps will prevent this from happening again?' },
            ].map(f => (
              <div key={f.key}>
                <label style={{ fontSize: 12, color: 'var(--text3)', display: 'block', marginBottom: 6, textTransform: 'uppercase', letterSpacing: 0.8 }}>
                  {f.label}
                </label>
                <textarea
                  value={rca[f.key]}
                  onChange={e => setRca(r => ({ ...r, [f.key]: e.target.value }))}
                  disabled={wi.status === 'CLOSED'}
                  rows={4}
                  placeholder={f.placeholder}
                  style={{ width: '100%', resize: 'vertical' }}
                />
              </div>
            ))}

            {wi.status === 'RESOLVED' && (
              <button onClick={() => transition('CLOSED')} disabled={transitioning} style={{
                padding: '10px 20px', borderRadius: 'var(--radius)',
                background: 'var(--resolved)', color: '#fff', fontSize: 14, fontWeight: 600,
                border: 'none', opacity: transitioning ? 0.6 : 1, alignSelf: 'flex-start',
              }}>
                {transitioning ? 'Closing...' : 'Submit RCA & Close Incident'}
              </button>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
