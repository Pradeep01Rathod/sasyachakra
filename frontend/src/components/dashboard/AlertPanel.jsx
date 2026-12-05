import { Link } from 'react-router-dom'
import { AlertCircle, ArrowRight, X } from 'lucide-react'

export default function AlertPanel({ open, onClose, alerts = [] }) {
  if (!open) return null

  return (
    <div className="sc-backdrop" role="dialog" aria-modal="true" aria-label="Operational Alerts">
      <div className="sc-drawer">
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <AlertCircle size={18} />
            <h3 style={{ margin: 0, fontSize: 17 }}>Operational Alert Centre ({alerts.length})</h3>
          </div>
          <button type="button" className="sc-btn sc-btn-sm" onClick={onClose} aria-label="Close alerts">
            <X size={16} />
          </button>
        </div>

        <p style={{ margin: 0, fontSize: 12, color: 'var(--sc-muted)' }}>
          Alerts are computed directly from live backend risk, plan status, machinery availability, and external sync freshness.
        </p>

        {alerts.length === 0 ? (
          <div className="sc-alert sc-alert-success">
            <span>No active operational warnings or critical deadline alerts.</span>
          </div>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            {alerts.map((alert) => (
              <div key={alert.id} className={`sc-alert sc-alert-${alert.severity}`}>
                <div>
                  <strong>{alert.title}</strong>
                  <div style={{ marginTop: 3, fontSize: 12 }}>{alert.detail}</div>
                </div>
                <Link
                  to={alert.to}
                  className="sc-btn sc-btn-sm"
                  onClick={onClose}
                  style={{ flexShrink: 0 }}
                >
                  Open <ArrowRight size={13} />
                </Link>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
