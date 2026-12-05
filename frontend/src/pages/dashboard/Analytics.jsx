import { useCallback, useEffect, useState } from 'react'
import { BarChart3, Play } from 'lucide-react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { api } from '../../services/api'
import {
  EmptyState,
  ErrorState,
  LoadingState,
  StatCard,
  StatusBadge,
} from '../../components/dashboard/StatusBadge'

const fmt = (n) => (n == null ? null : Number(n).toLocaleString('en-IN'))

export default function Analytics() {
  const [impact, setImpact] = useState(null)
  const [benchmark, setBenchmark] = useState(null)
  const [loading, setLoading] = useState(true)
  const [runningBench, setRunningBench] = useState(false)
  const [error, setError] = useState('')

  const loadImpact = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      setImpact(await api.impactAnalytics())
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadImpact()
  }, [loadImpact])

  async function handleRunBenchmark() {
    setRunningBench(true)
    setError('')
    try {
      setBenchmark(await api.runBenchmark(24))
    } catch (err) {
      setError(err.message)
    } finally {
      setRunningBench(false)
    }
  }

  const m = impact?.metrics
  const em = impact?.conditional_emission_estimates

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
      {error && <ErrorState message={error} onRetry={loadImpact} />}

      {loading ? (
        <LoadingState />
      ) : m ? (
        <>
          <div className="sc-stats-grid">
            <StatCard label="Registered Biomass" value={fmt(m.total_registered_residue_kg)} unit="kg" meta={`${fmt(m.remaining_residue_kg)} kg remaining`} />
            <StatCard label="Planned vs Actual" value={fmt(m.total_scheduled_residue_kg)} unit="kg" meta={`${fmt(m.actual_collected_residue_kg)} kg actually delivered`} />
            <StatCard label="Timely Clearance (Planned)" value={`${m.timely_clearance_pct}%`} meta={`${m.actual_timely_clearance_pct}% actual completed`} />
            <StatCard label="Potential Buyer Revenue" value={`₹${fmt(m.potential_buyer_revenue_inr)}`} />
            <StatCard label="Est. Operating Cost" value={`₹${fmt(m.estimated_operating_cost_inr)}`} />
            <StatCard label="Est. Net Value" value={`₹${fmt(m.estimated_net_economic_value_inr)}`} />
            <StatCard label="Fleet Utilization" value={`${m.machinery_utilization_pct}%`} meta={`Trucks: ${m.transportation_utilization_pct}%`} />
            <StatCard label="Distinct Rescued Fields" value={fmt(m.rescued_field_count)} />
          </div>

          <section className="sc-panel">
            <h2 className="sc-panel-title" style={{ marginBottom: 12 }}>Residue by Crop (Registered vs Scheduled vs Remaining)</h2>
            <div style={{ width: '100%', height: 290 }}>
              <ResponsiveContainer>
                <BarChart data={impact.by_crop || []}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#dce3d8" />
                  <XAxis dataKey="crop" />
                  <YAxis />
                  <Tooltip />
                  <Legend />
                  <Bar dataKey="registered_kg" name="Registered (kg)" fill="#153a2c" />
                  <Bar dataKey="scheduled_kg" name="Scheduled (kg)" fill="#71965d" />
                  <Bar dataKey="remaining_kg" name="Remaining (kg)" fill="#d19c4b" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </section>

          {em && (
            <section className="sc-panel">
              <div className="sc-panel-header">
                <div>
                  <h2 className="sc-panel-title">Conditional Avoided Emissions Estimate</h2>
                  <p className="sc-panel-subtitle">{em.disclaimer}</p>
                </div>
                <StatusBadge status="draft" label="Conditional Estimate" />
              </div>
              <div className="sc-grid-2">
                <div className="sc-stat-card">
                  <div className="sc-stat-label">Estimated Avoided CO₂e (if open-burned)</div>
                  <div className="sc-stat-value">{fmt(em.estimated_avoided_co2e_kg)} <span style={{ fontSize: 13 }}>kg CO₂e</span></div>
                  <div className="sc-stat-meta">Factor: {em.factors.co2e_kg_per_kg_residue} kg CO₂e/kg residue</div>
                </div>
                <div className="sc-stat-card">
                  <div className="sc-stat-label">Estimated Avoided PM2.5 (if open-burned)</div>
                  <div className="sc-stat-value">{fmt(em.estimated_avoided_pm25_kg)} <span style={{ fontSize: 13 }}>kg PM2.5</span></div>
                  <div className="sc-stat-meta">Factor: {em.factors.pm25_g_per_kg_residue} g PM2.5/kg residue</div>
                </div>
              </div>
              <div style={{ marginTop: 10, fontSize: 12, color: 'var(--sc-muted)' }}>
                Sources: {em.sources.join(' · ')}
              </div>
            </section>
          )}
        </>
      ) : (
        <EmptyState title="Analytics unavailable" />
      )}

      <section className="sc-panel">
        <div className="sc-panel-header">
          <div>
            <h2 className="sc-panel-title">Algorithmic Benchmark Comparison</h2>
            <p className="sc-panel-subtitle">
              Runs Nearest Compatible Buyer, Earliest Deadline First, and Sasyachakra MILP on identical constraints
            </p>
          </div>
          <button type="button" className="sc-btn sc-btn-primary" onClick={handleRunBenchmark} disabled={runningBench}>
            <Play size={14} /> {runningBench ? 'Running Benchmarks...' : 'Run Benchmark Suite'}
          </button>
        </div>

        {!benchmark ? (
          <EmptyState
            icon={BarChart3}
            title="Click Run Benchmark Suite to compute live comparisons"
            description="All three algorithms enforce identical crop compatibility, truck capacity, hourly buyer intake, and deadline constraints."
          />
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
            <div style={{ fontSize: 12, color: 'var(--sc-muted)' }}>{benchmark.constraints_note}</div>

            <div style={{ width: '100%', height: 280 }}>
              <ResponsiveContainer>
                <BarChart data={benchmark.comparisons}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#dce3d8" />
                  <XAxis dataKey="algorithm" />
                  <YAxis />
                  <Tooltip />
                  <Legend />
                  <Bar dataKey="residue_planned_kg" name="Planned Residue (kg)" fill="#153a2c" />
                  <Bar dataKey="potential_revenue_inr" name="Revenue (₹)" fill="#71965d" />
                  <Bar dataKey="operating_cost_inr" name="Cost (₹)" fill="#d19c4b" />
                </BarChart>
              </ResponsiveContainer>
            </div>

            <div className="sc-table-wrap">
              <table className="sc-table">
                <thead>
                  <tr>
                    <th>Algorithm</th>
                    <th>Cleared Fields</th>
                    <th>Clearance Rate</th>
                    <th>Planned Residue</th>
                    <th>Distance (km)</th>
                    <th>Cost (₹)</th>
                    <th>Revenue (₹)</th>
                    <th>Net Value (₹)</th>
                    <th>Runtime</th>
                    <th>Validator</th>
                  </tr>
                </thead>
                <tbody>
                  {benchmark.comparisons.map((row) => (
                    <tr key={row.algorithm}>
                      <td><strong>{row.algorithm}</strong></td>
                      <td className="sc-num">{row.fully_cleared_fields} / {row.total_fields}</td>
                      <td className="sc-num">{row.timely_clearance_rate_pct}%</td>
                      <td className="sc-num">{fmt(row.residue_planned_kg)} kg</td>
                      <td className="sc-num">{row.total_travel_distance_km}</td>
                      <td className="sc-num">₹{fmt(row.operating_cost_inr)}</td>
                      <td className="sc-num">₹{fmt(row.potential_revenue_inr)}</td>
                      <td className="sc-num"><strong>₹{fmt(row.net_economic_value_inr)}</strong></td>
                      <td className="sc-num">{row.runtime_ms} ms</td>
                      <td><StatusBadge status={row.validator_passed ? 'optimal' : 'failed'} label={row.validator_passed ? 'Passed' : 'Failed'} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </section>
    </div>
  )
}
