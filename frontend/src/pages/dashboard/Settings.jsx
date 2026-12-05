import { useState } from 'react'
import { CheckCircle2, RefreshCw, ShieldCheck } from 'lucide-react'
import { useDashboard } from '../../hooks/useDashboardContext'
import { api } from '../../services/api'
import { StatusBadge } from '../../components/dashboard/StatusBadge'

export default function Settings() {
  const { connected, healthInfo, summary, refreshAll } = useDashboard()
  const [routingTest, setRoutingTest] = useState(null)
  const [testingRoute, setTestingRoute] = useState(false)

  async function runRoutingCheck() {
    setTestingRoute(true)
    try {
      const res = await api.routingMatrix({
        origins: [{ id: 'f1', latitude: 30.26, longitude: 75.85 }],
        destinations: [{ id: 'b1', latitude: 30.35, longitude: 75.92 }],
        speed_kmph: 40,
        use_osrm: true,
      })
      setRoutingTest(res)
    } catch (err) {
      setRoutingTest({ error: err.message })
    } finally {
      setTestingRoute(false)
    }
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
      <section className="sc-panel">
        <div className="sc-panel-header">
          <div>
            <h2 className="sc-panel-title">Backend & Database Connectivity</h2>
            <p className="sc-panel-subtitle">FastAPI proxy (/api → 127.0.0.1:8000) and Supabase PostgreSQL verification</p>
          </div>
          <button type="button" className="sc-btn sc-btn-sm" onClick={refreshAll}>
            <RefreshCw size={14} /> Re-verify Health
          </button>
        </div>

        <div style={{ display: 'grid', gap: 10, fontSize: 13 }}>
          <div style={{ display: 'flex', gap: 10, alignItems: 'center' }}>
            <strong>API Status:</strong>
            <StatusBadge status={connected ? 'active' : 'unavailable'} label={connected ? 'Healthy' : 'Offline'} />
          </div>
          <div><strong>Service:</strong> {healthInfo?.service || 'Unavailable'}</div>
          <div><strong>Database:</strong> {healthInfo?.database || 'Unavailable'} ({healthInfo?.connection || 'not connected'})</div>
          <div><strong>Environment:</strong> Local hackathon demonstration (unauthenticated local mode; do not expose publicly without JWT/RBAC).</div>
        </div>
      </section>

      <section className="sc-panel">
        <div className="sc-panel-header">
          <div>
            <h2 className="sc-panel-title">Geospatial Routing Provider Check</h2>
            <p className="sc-panel-subtitle">Verifies OSRM driving matrix availability and clearly labeled 1.25x Haversine fallback</p>
          </div>
          <button type="button" className="sc-btn sc-btn-primary sc-btn-sm" onClick={runRoutingCheck} disabled={testingRoute}>
            <ShieldCheck size={14} /> {testingRoute ? 'Probing OSRM...' : 'Test Routing Matrix'}
          </button>
        </div>

        {routingTest && (
          <div className="sc-alert sc-alert-info">
            <div>
              {routingTest.error ? (
                <span>Routing test error: {routingTest.error}</span>
              ) : (
                <>
                  <strong>{routingTest.provider}</strong> ({routingTest.distance_source}) · Fallback used:{' '}
                  <strong>{String(routingTest.fallback_used)}</strong>
                  <div style={{ marginTop: 4 }}>{routingTest.limitations}</div>
                </>
              )}
            </div>
          </div>
        )}
      </section>

      <section className="sc-panel">
        <h2 className="sc-panel-title" style={{ marginBottom: 10 }}>Hackathon Demonstration Sequence</h2>
        <ol style={{ margin: 0, paddingLeft: 20, fontSize: 13, lineHeight: 1.8, color: 'var(--sc-muted)' }}>
          <li>Verify the 4 demo fields (21,000 kg total: 18,000 kg compatible paddy/wheat + 3,000 kg incompatible maize) in <strong>Overview</strong> & <strong>Fields</strong>.</li>
          <li>Open <strong>Smart Scheduling</strong> and click <strong>Generate Plan</strong> to solve the SciPy MILP model and inspect the Gantt timeline & Maize Field D infeasibility explanation.</li>
          <li>Click <strong>Activate Plan</strong> to lock slot-level reservations in PostgreSQL.</li>
          <li>Open <strong>Deadline Rescue</strong>, select an assigned baler, keep <strong>Simulation mode</strong> checked (or test live operational rescue), and click <strong>Trigger Disruption & Auto-Rescue</strong> to inspect before-and-after assignments.</li>
          <li>Open <strong>Impact & Benchmarks</strong> and run the benchmark suite comparing Nearest Compatible Buyer, Earliest Deadline First, and Sasyachakra MILP.</li>
        </ol>
        {summary?.counts && (
          <div style={{ marginTop: 12, display: 'flex', alignItems: 'center', gap: 6, fontSize: 12, color: '#24572c' }}>
            <CheckCircle2 size={15} /> Current Supabase dataset loaded: {summary.counts.agricultural_fields} fields ({Number(summary.counts.total_residue_kg).toLocaleString()} kg).
          </div>
        )}
      </section>
    </div>
  )
}
