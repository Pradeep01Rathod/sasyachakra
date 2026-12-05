import { AlertTriangle, Inbox, Loader2, RefreshCw } from 'lucide-react'

const VARIANT_MAP = {
  available: 'success',
  active: 'success',
  optimal: 'success',
  rescued: 'success',
  completed: 'success',
  live: 'success',
  low: 'success',
  feasible: 'info',
  cached: 'info',
  in_progress: 'info',
  in_transit: 'info',
  scheduled: 'info',
  draft: 'neutral',
  pending: 'neutral',
  superseded: 'neutral',
  moderate: 'warning',
  high: 'warning',
  partial_rescue: 'warning',
  maintenance: 'warning',
  empty: 'warning',
  unavailable: 'danger',
  inactive: 'danger',
  infeasible: 'danger',
  critical: 'danger',
  disrupted: 'danger',
  intervention_required: 'danger',
  error: 'danger',
  failed: 'danger',
  validation_failed: 'danger',
}

export function StatusBadge({ status, label }) {
  const key = String(status || '').toLowerCase()
  const variant = VARIANT_MAP[key] || 'neutral'
  return <span className={`sc-badge sc-badge-${variant}`}>{label || status || 'unknown'}</span>
}

export function StatCard({ label, value, unit = '', meta = '', icon: Icon }) {
  return (
    <article className="sc-stat-card">
      <div className="sc-stat-label">
        <span>{label}</span>
        {Icon && <Icon size={15} strokeWidth={1.8} />}
      </div>
      <div className="sc-stat-value">
        {value === null || value === undefined ? 'Unavailable' : value}
        {value !== null && value !== undefined && unit ? (
          <span style={{ fontSize: 13, fontWeight: 500, marginLeft: 4, color: 'var(--sc-muted)' }}>
            {unit}
          </span>
        ) : null}
      </div>
      {meta ? <div className="sc-stat-meta">{meta}</div> : null}
    </article>
  )
}

export function LoadingState({ message = 'Loading operational data...' }) {
  return (
    <div className="sc-panel" style={{ display: 'flex', alignItems: 'center', gap: 10, color: 'var(--sc-muted)' }}>
      <Loader2 size={18} style={{ animation: 'spin 1s linear infinite' }} />
      <span>{message}</span>
    </div>
  )
}

export function EmptyState({ title = 'No records found', description = '', action = null }) {
  return (
    <div className="sc-panel" style={{ textAlign: 'center', padding: '36px 20px' }}>
      <Inbox size={28} strokeWidth={1.5} style={{ color: 'var(--sc-muted)', marginBottom: 8 }} />
      <div style={{ fontWeight: 600, fontSize: 15 }}>{title}</div>
      {description && (
        <p style={{ margin: '6px auto 0', maxWidth: 460, fontSize: 13, color: 'var(--sc-muted)' }}>
          {description}
        </p>
      )}
      {action ? <div style={{ marginTop: 14 }}>{action}</div> : null}
    </div>
  )
}

export function ErrorState({ message, onRetry }) {
  return (
    <div className="sc-alert sc-alert-danger">
      <div style={{ display: 'flex', alignItems: 'flex-start', gap: 10 }}>
        <AlertTriangle size={18} style={{ flexShrink: 0, marginTop: 2 }} />
        <div>
          <strong>Data Unavailable</strong>
          <div style={{ marginTop: 2 }}>{message || 'Unable to load records from backend.'}</div>
        </div>
      </div>
      {onRetry && (
        <button type="button" className="sc-btn sc-btn-sm" onClick={onRetry}>
          <RefreshCw size={14} /> Retry
        </button>
      )}
    </div>
  )
}

export function ConfirmDialog({ open, title, message, confirmLabel = 'Confirm', onConfirm, onCancel, danger = false }) {
  if (!open) return null
  return (
    <div className="sc-modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="confirm-title">
      <div className="sc-modal">
        <h3 id="confirm-title" style={{ margin: 0, fontSize: 17 }}>{title}</h3>
        <p style={{ margin: 0, fontSize: 13, color: 'var(--sc-muted)', lineHeight: 1.5 }}>{message}</p>
        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 10 }}>
          <button type="button" className="sc-btn" onClick={onCancel}>
            Cancel
          </button>
          <button
            type="button"
            className={`sc-btn ${danger ? 'sc-btn-danger' : 'sc-btn-primary'}`}
            onClick={onConfirm}
          >
            {confirmLabel}
          </button>
        </div>
      </div>
    </div>
  )
}

export function ProviderStatus({ provider, status, timestamp, note }) {
  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap', fontSize: 12 }}>
      <span style={{ fontWeight: 600 }}>{provider}:</span>
      <StatusBadge status={status} />
      {timestamp && (
        <span style={{ color: 'var(--sc-muted)' }}>
          {new Date(timestamp).toLocaleString()}
        </span>
      )}
      {note && <span style={{ color: 'var(--sc-muted)' }}>· {note}</span>}
    </div>
  )
}
