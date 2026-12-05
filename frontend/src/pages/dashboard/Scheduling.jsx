import { useCallback, useEffect, useMemo, useState } from 'react'
import { CheckCircle2, Download, Play, ShieldCheck, Truck } from 'lucide-react'
import { api } from '../../services/api'
import { useDashboard } from '../../hooks/useDashboardContext'
import ResourceTimeline from '../../components/dashboard/ResourceTimeline'
import {
  EmptyState,
  ErrorState,
  LoadingState,
  StatusBadge,
} from '../../components/dashboard/StatusBadge'

function exportPlanCsv(plan) {
  if (!plan?.tasks?.length) return
  const headers = [
    'Field',
    'Crop',
    'Assigned_kg',
    'Baler',
    'Baling_Start_h',
    'Baling_End_h',
    'Clearance_h',
    'Delivery_h',
    'Deadline_Slack_h',
    'Buyer',
    'Cost_INR',
    'Expected_Revenue_INR',
  ]
  const rows = plan.tasks.map((t) => [
    `"${t.field_name}"`,
    t.crop_type,
    t.assigned_kg,
    `"${t.baler_name}"`,
    t.baling_start_hour,
    t.baling_end_hour,
    t.clearance_hour,
    t.delivery_hour,
    t.deadline_slack_hours,
    `"${t.buyer_name}"`,
    t.operating_cost_inr,
    t.expected_revenue_inr,
  ])
  const csv = [headers.join(','), ...rows.map((r) => r.join(','))].join('\n')
  const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = `sasyachakra-plan-v${plan.version}-${plan.id.slice(0, 8)}.csv`
  link.click()
  URL.revokeObjectURL(url)
}

export default function Scheduling() {
  const { refreshAll } = useDashboard()
  const [fields, setFields] = useState([])
  const [plans, setPlans] = useState([])
  const [selectedPlan, setSelectedPlan] = useState(null)
  const [loading, setLoading] = useState(true)
  const [generating, setGenerating] = useState(false)
  const [activating, setActivating] = useState(false)
  const [progressBusy, setProgressBusy] = useState('')
  const [error, setError] = useState('')
  const [feedback, setFeedback] = useState('')

  // Optimizer settings
  const [horizonHours, setHorizonHours] = useState(24)
  const [slotMinutes, setSlotMinutes] = useState(30)
  const [useLiveWeather, setUseLiveWeather] = useState(false)
  const [weatherUnavailablePolicy, setWeatherUnavailablePolicy] = useState('ask')
  const [useOsrm, setUseOsrm] = useState(false)
  const [isSimulation, setIsSimulation] = useState(false)
  const [selectedFieldIds, setSelectedFieldIds] = useState([])

  const loadAll = useCallback(async (selectId = null) => {
    setLoading(true)
    setError('')
    try {
      const [fldList, planList] = await Promise.all([api.fields(), api.plans(true)])
      setFields(fldList)
      setPlans(planList)
      const targetId = selectId || planList[0]?.id
      if (targetId) {
        setSelectedPlan(await api.planDetail(targetId))
      } else {
        setSelectedPlan(null)
      }
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadAll()
  }, [loadAll])

  const fieldsById = useMemo(
    () => Object.fromEntries(fields.map((f) => [f.id, f])),
    [fields]
  )

  async function handleGenerate() {
    setGenerating(true)
    setError('')
    setFeedback('')
    try {
      let restrictedHours = []
      if (useLiveWeather) {
        const w = await api.weatherForecast(30.285, 75.87, horizonHours, false)
        if (w.source_status === 'unavailable' && weatherUnavailablePolicy === 'ask') {
          setError(
            'Live weather data is unavailable. Choose "Proceed with unknown weather warning" below or disable weather-aware filtering.'
          )
          setGenerating(false)
          return
        }
        restrictedHours = w.disruption_flags?.restricted_hours || []
      }

      const plan = await api.generatePlan({
        horizon_hours: Number(horizonHours),
        slot_minutes: Number(slotMinutes),
        weather_restricted_hours: restrictedHours,
        use_live_weather: false,
        use_osrm: useOsrm,
        field_ids: selectedFieldIds.length ? selectedFieldIds : null,
        is_simulation: isSimulation,
      })
      setSelectedPlan(plan)
      setFeedback(
        `Generated ${isSimulation ? 'simulation ' : ''}plan v${plan.version} (${plan.solver_status}) in ${plan.runtime_ms} ms.`
      )
      setPlans(await api.plans(true))
    } catch (err) {
      setError(err.message)
    } finally {
      setGenerating(false)
    }
  }

  async function handleActivate() {
    if (!selectedPlan) return
    setActivating(true)
    setError('')
    setFeedback('')
    try {
      const active = await api.activatePlan(selectedPlan.id, selectedPlan.input_revision)
      setSelectedPlan(active)
      setFeedback(`Plan v${active.version} activated and resource slot reservations locked.`)
      setPlans(await api.plans(true))
      refreshAll()
    } catch (err) {
      setError(err.message)
    } finally {
      setActivating(false)
    }
  }

  async function handleTaskStart(task) {
    setProgressBusy(task.id)
    setError('')
    try {
      await api.startTask(task.id, { notes: 'Started via Command Centre' })
      setSelectedPlan(await api.planDetail(selectedPlan.id))
      refreshAll()
    } catch (err) {
      setError(err.message)
    } finally {
      setProgressBusy('')
    }
  }

  async function handleRecordFullBaling(task) {
    const remainingToBale = task.assigned_kg - (task.baled_kg || 0)
    if (remainingToBale <= 0) return
    setProgressBusy(task.id)
    setError('')
    try {
      await api.recordBaling(task.id, {
        quantity_kg: remainingToBale,
        idempotency_key: `ui-bale-${task.id}-${task.baled_kg}`,
        notes: 'Recorded baling completion',
      })
      setSelectedPlan(await api.planDetail(selectedPlan.id))
      refreshAll()
    } catch (err) {
      setError(err.message)
    } finally {
      setProgressBusy('')
    }
  }

  async function handleTripAction(trip, action) {
    setProgressBusy(trip.id)
    setError('')
    try {
      if (action === 'pickup') {
        await api.recordPickup(trip.id, {
          quantity_kg: trip.load_kg,
          idempotency_key: `ui-pickup-${trip.id}`,
        })
      } else {
        await api.recordDelivery(trip.id, {
          quantity_kg: trip.pickup_kg || trip.load_kg,
          idempotency_key: `ui-deliver-${trip.id}`,
        })
      }
      setSelectedPlan(await api.planDetail(selectedPlan.id))
      setFields(await api.fields())
      refreshAll()
    } catch (err) {
      setError(err.message)
    } finally {
      setProgressBusy('')
    }
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
      <section className="sc-panel">
        <div className="sc-panel-header">
          <div>
            <h2 className="sc-panel-title">SciPy MILP Collection Schedule Generator</h2>
            <p className="sc-panel-subtitle">
              Optimizes baler sequencing, multi-trip truck routing, buyer hourly intake, and deadline slack
            </p>
          </div>
          <div style={{ display: 'flex', gap: 8 }}>
            <button type="button" className="sc-btn sc-btn-primary" onClick={handleGenerate} disabled={generating}>
              <Play size={14} /> {generating ? 'Solving MILP...' : 'Generate Plan'}
            </button>
          </div>
        </div>

        <div className="sc-form-grid">
          <div className="sc-field">
            <label htmlFor="opt-horizon">Horizon (hours)</label>
            <select id="opt-horizon" className="sc-select" value={horizonHours} onChange={(e) => setHorizonHours(Number(e.target.value))}>
              <option value={12}>12 hours</option>
              <option value={24}>24 hours</option>
              <option value={48}>48 hours</option>
            </select>
          </div>
          <div className="sc-field">
            <label htmlFor="opt-slot">Time Slot Resolution</label>
            <select id="opt-slot" className="sc-select" value={slotMinutes} onChange={(e) => setSlotMinutes(Number(e.target.value))}>
              <option value={15}>15 minutes</option>
              <option value={30}>30 minutes</option>
              <option value={60}>60 minutes</option>
            </select>
          </div>
          <div className="sc-field">
            <label>Options</label>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 6, fontSize: 12 }}>
              <label style={{ display: 'flex', gap: 6, alignItems: 'center', fontWeight: 500 }}>
                <input type="checkbox" checked={useLiveWeather} onChange={(e) => setUseLiveWeather(e.target.checked)} />
                Apply Open-Meteo weather restrictions
              </label>
              <label style={{ display: 'flex', gap: 6, alignItems: 'center', fontWeight: 500 }}>
                <input type="checkbox" checked={useOsrm} onChange={(e) => setUseOsrm(e.target.checked)} />
                Try OSRM road-routing matrix
              </label>
              <label style={{ display: 'flex', gap: 6, alignItems: 'center', fontWeight: 500 }}>
                <input type="checkbox" checked={isSimulation} onChange={(e) => setIsSimulation(e.target.checked)} />
                Simulation draft (cannot be activated)
              </label>
            </div>
          </div>
          {useLiveWeather && (
            <div className="sc-field">
              <label htmlFor="opt-weather-pol">If Weather Unavailable</label>
              <select
                id="opt-weather-pol"
                className="sc-select"
                value={weatherUnavailablePolicy}
                onChange={(e) => setWeatherUnavailablePolicy(e.target.value)}
              >
                <option value="ask">Stop & warn (do not assume clear weather)</option>
                <option value="proceed">Proceed with explicit unknown-weather risk</option>
              </select>
            </div>
          )}
        </div>

        {fields.length > 0 && (
          <div style={{ marginTop: 12, fontSize: 12 }}>
            <strong>Filter Fields (optional — leave unchecked for all active fields):</strong>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10, marginTop: 6 }}>
              {fields.map((f) => (
                <label key={f.id} style={{ display: 'flex', alignItems: 'center', gap: 5 }}>
                  <input
                    type="checkbox"
                    checked={selectedFieldIds.includes(f.id)}
                    onChange={(e) =>
                      setSelectedFieldIds((prev) =>
                        e.target.checked ? [...prev, f.id] : prev.filter((id) => id !== f.id)
                      )
                    }
                  />
                  <span>{f.name} ({f.crop_type})</span>
                </label>
              ))}
            </div>
          </div>
        )}

        {feedback && <div className="sc-alert sc-alert-success" style={{ marginTop: 12 }}>{feedback}</div>}
        {error && <div style={{ marginTop: 12 }}><ErrorState message={error} onRetry={() => loadAll(selectedPlan?.id)} /></div>}
      </section>

      {loading ? (
        <LoadingState />
      ) : !selectedPlan ? (
        <EmptyState title="No optimization plans generated yet" description="Click Generate Plan above to run the SciPy MILP scheduler." />
      ) : (
        <>
          <section className="sc-panel">
            <div className="sc-panel-header">
              <div>
                <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                  <h2 className="sc-panel-title">
                    Plan v{selectedPlan.version} ({selectedPlan.id.slice(0, 8)})
                  </h2>
                  <StatusBadge status={selectedPlan.status} />
                  <StatusBadge status={selectedPlan.solver_status} />
                  <StatusBadge
                    status={selectedPlan.validator_passed ? 'optimal' : 'failed'}
                    label={selectedPlan.validator_passed ? 'Independent Validator Passed' : 'Validator Failed'}
                  />
                  {selectedPlan.is_simulation && <StatusBadge status="draft" label="Simulation" />}
                </div>
                <p className="sc-panel-subtitle">
                  Runtime: {selectedPlan.runtime_ms} ms · Scheduled: {Number(selectedPlan.scheduled_residue_kg).toLocaleString()} kg ·
                  Cost: ₹{Number(selectedPlan.total_cost_inr).toLocaleString()} · Expected Revenue: ₹{Number(selectedPlan.expected_revenue_inr).toLocaleString()}
                </p>
              </div>
              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                <select
                  aria-label="Select plan history"
                  className="sc-select"
                  style={{ width: 220 }}
                  value={selectedPlan.id}
                  onChange={async (e) => setSelectedPlan(await api.planDetail(e.target.value))}
                >
                  {plans.map((p) => (
                    <option key={p.id} value={p.id}>
                      v{p.version} — {p.status} ({p.cleared_fields_count} cleared)
                    </option>
                  ))}
                </select>
                <button type="button" className="sc-btn sc-btn-sm" onClick={() => exportPlanCsv(selectedPlan)} disabled={!selectedPlan.tasks.length}>
                  <Download size={14} /> Export CSV
                </button>
                {selectedPlan.status === 'draft' && !selectedPlan.is_simulation && selectedPlan.validator_passed && selectedPlan.tasks.length > 0 && (
                  <button type="button" className="sc-btn sc-btn-sage sc-btn-sm" onClick={handleActivate} disabled={activating}>
                    <ShieldCheck size={14} /> {activating ? 'Activating...' : 'Activate Plan'}
                  </button>
                )}
              </div>
            </div>

            {!selectedPlan.validator_passed && (
              <div className="sc-alert sc-alert-danger" style={{ marginBottom: 14 }}>
                <div>
                  <strong>Validation Errors:</strong>{' '}
                  {(selectedPlan.validator_notes?.errors || []).join('; ') || 'Plan rejected by independent constraint validator.'}
                </div>
              </div>
            )}

            <ResourceTimeline
              tasks={selectedPlan.tasks}
              horizonHours={selectedPlan.horizon_hours}
              fieldsById={fieldsById}
            />
          </section>

          <section className="sc-panel">
            <div className="sc-panel-header">
              <div>
                <h2 className="sc-panel-title">Planned Assignments & Live Progress Tracking</h2>
                <p className="sc-panel-subtitle">
                  Record actual baling, truck pickup (physical field clearance), and plant delivery
                </p>
              </div>
            </div>
            {selectedPlan.tasks.length === 0 ? (
              <EmptyState title="No feasible assignments in this plan" />
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
                {selectedPlan.tasks.map((t) => (
                  <div key={t.id} className="sc-panel" style={{ padding: 14, background: '#fafbf8' }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8 }}>
                      <div>
                        <strong>{t.field_name}</strong> ({t.crop_type}) · {Number(t.assigned_kg).toLocaleString()} kg →{' '}
                        <strong>{t.buyer_name}</strong> via {t.baler_name}
                      </div>
                      <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
                        <StatusBadge status={t.status} />
                        <span style={{ fontSize: 12, color: 'var(--sc-muted)' }}>
                          Slack: {t.deadline_slack_hours}h · Baled {t.baled_kg}/{t.assigned_kg} kg · Delivered {t.delivered_kg}/{t.assigned_kg} kg
                        </span>
                      </div>
                    </div>

                    {selectedPlan.status === 'active' && t.status !== 'completed' && t.status !== 'disrupted' && (
                      <div style={{ display: 'flex', gap: 8, marginTop: 10, flexWrap: 'wrap' }}>
                        {t.status === 'pending' && (
                          <button type="button" className="sc-btn sc-btn-sm" disabled={progressBusy === t.id} onClick={() => handleTaskStart(t)}>
                            Start Task
                          </button>
                        )}
                        {t.baled_kg < t.assigned_kg && (
                          <button type="button" className="sc-btn sc-btn-sm sc-btn-primary" disabled={progressBusy === t.id} onClick={() => handleRecordFullBaling(t)}>
                            <CheckCircle2 size={13} /> Record Full Baling ({t.assigned_kg - t.baled_kg} kg)
                          </button>
                        )}
                      </div>
                    )}

                    <div className="sc-table-wrap" style={{ marginTop: 10 }}>
                      <table className="sc-table">
                        <thead>
                          <tr>
                            <th>Trip</th>
                            <th>Truck</th>
                            <th>Load</th>
                            <th>Pickup</th>
                            <th>Arrival</th>
                            <th>Distance</th>
                            <th>Status</th>
                            <th>Progress Action</th>
                          </tr>
                        </thead>
                        <tbody>
                          {(t.trips || []).map((tr) => (
                            <tr key={tr.id}>
                              <td>#{tr.trip_number}</td>
                              <td>{tr.truck_name}</td>
                              <td className="sc-num">{Number(tr.load_kg).toLocaleString()} kg</td>
                              <td className="sc-num">H{tr.pickup_start_hour}</td>
                              <td className="sc-num">H{tr.arrival_buyer_hour}</td>
                              <td className="sc-num">{tr.distance_km} km ({tr.distance_source})</td>
                              <td><StatusBadge status={tr.status} /></td>
                              <td>
                                {selectedPlan.status === 'active' && tr.status === 'pending' && (
                                  <button
                                    type="button"
                                    className="sc-btn sc-btn-sm"
                                    disabled={progressBusy === tr.id || t.baled_kg < (t.loaded_kg + tr.load_kg)}
                                    onClick={() => handleTripAction(tr, 'pickup')}
                                    title={t.baled_kg < t.loaded_kg + tr.load_kg ? 'Record baling first' : 'Confirm residue left field'}
                                  >
                                    <Truck size={13} /> Confirm Pickup
                                  </button>
                                )}
                                {selectedPlan.status === 'active' && tr.status === 'in_transit' && (
                                  <button
                                    type="button"
                                    className="sc-btn sc-btn-sm sc-btn-sage"
                                    disabled={progressBusy === tr.id}
                                    onClick={() => handleTripAction(tr, 'deliver')}
                                  >
                                    <CheckCircle2 size={13} /> Confirm Delivery
                                  </button>
                                )}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>

          {selectedPlan.unserved_explanations?.length > 0 && (
            <section className="sc-panel">
              <h2 className="sc-panel-title" style={{ marginBottom: 10 }}>
                Unserved / Infeasible Fields ({selectedPlan.unserved_explanations.length})
              </h2>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                {selectedPlan.unserved_explanations.map((u) => (
                  <div key={u.field_id} className="sc-alert sc-alert-warning">
                    <div>
                      <strong>{u.field_name}</strong> ({u.crop_type}, {Number(u.residue_kg).toLocaleString()} kg, Deadline H{u.deadline_hour})
                      <ul style={{ margin: '4px 0 0', paddingLeft: 18 }}>
                        {u.reasons.map((r, i) => (
                          <li key={i}>{r}</li>
                        ))}
                      </ul>
                    </div>
                  </div>
                ))}
              </div>
            </section>
          )}
        </>
      )}
    </div>
  )
}
