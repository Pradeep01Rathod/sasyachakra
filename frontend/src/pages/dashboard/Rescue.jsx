import { useCallback, useEffect, useMemo, useState } from 'react'
import { AlertTriangle, ShieldAlert, Zap } from 'lucide-react'
import { api } from '../../services/api'
import { useDashboard } from '../../hooks/useDashboardContext'
import ResourceTimeline from '../../components/dashboard/ResourceTimeline'
import {
  EmptyState,
  ErrorState,
  LoadingState,
  StatusBadge,
} from '../../components/dashboard/StatusBadge'

const EVENT_TYPES = [
  { value: 'baler_breakdown', label: 'Baler Breakdown', target: 'resource' },
  { value: 'truck_breakdown', label: 'Truck Breakdown', target: 'resource' },
  { value: 'resource_maintenance', label: 'Resource Maintenance', target: 'resource' },
  { value: 'buyer_cancellation', label: 'Buyer Cancellation', target: 'buyer' },
  { value: 'buyer_capacity_reduction', label: 'Buyer Capacity Reduction', target: 'buyer' },
  { value: 'weather_disruption', label: 'Weather Disruption', target: 'weather' },
  { value: 'transport_delay', label: 'Transportation Delay', target: 'resource' },
  { value: 'deadline_change', label: 'Field Deadline Change', target: 'field' },
]

export default function Rescue() {
  const { refreshAll } = useDashboard()
  const [plans, setPlans] = useState([])
  const [selectedPlanId, setSelectedPlanId] = useState('')
  const [planDetail, setPlanDetail] = useState(null)
  const [fields, setFields] = useState([])
  const [events, setEvents] = useState([])
  const [activeRevision, setActiveRevision] = useState(null)
  const [loading, setLoading] = useState(true)
  const [running, setRunning] = useState(false)
  const [error, setError] = useState('')

  const [eventType, setEventType] = useState('baler_breakdown')
  const [targetId, setTargetId] = useState('')
  const [disruptionHour, setDisruptionHour] = useState('0')
  const [newCapacityKg, setNewCapacityKg] = useState('5000')
  const [newDeadlineHour, setNewDeadlineHour] = useState('8')
  const [delayHours, setDelayHours] = useState('4')
  const [restrictedHoursText, setRestrictedHoursText] = useState('4, 5')
  const [reason, setReason] = useState('Hydraulic pressure loss reported on field assignment')
  const [isSimulation, setIsSimulation] = useState(true)

  const loadInitial = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const [planList, fldList, evList] = await Promise.all([
        api.plans(false),
        api.fields(),
        api.rescueEvents(true),
      ])
      setPlans(planList)
      setFields(fldList)
      setEvents(evList)
      const preferred = planList.find((p) => p.status === 'active') || planList[0]
      if (preferred) {
        setSelectedPlanId(preferred.id)
        setPlanDetail(await api.planDetail(preferred.id))
      }
      if (evList[0]) {
        setActiveRevision(await api.rescueEventDetail(evList[0].id))
      }
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadInitial()
  }, [loadInitial])

  useEffect(() => {
    if (!selectedPlanId) return
    api.planDetail(selectedPlanId).then(setPlanDetail).catch(() => {})
  }, [selectedPlanId])

  const targetMeta = useMemo(
    () => EVENT_TYPES.find((e) => e.value === eventType) || EVENT_TYPES[0],
    [eventType]
  )

  const targetOptions = useMemo(() => {
    if (!planDetail) return []
    if (eventType === 'baler_breakdown') {
      const seen = new Map()
      planDetail.tasks.forEach((t) => seen.set(t.baler_id, `${t.baler_name} (assigned to ${t.field_name})`))
      return Array.from(seen.entries()).map(([id, label]) => ({ id, label }))
    }
    if (eventType === 'truck_breakdown' || eventType === 'transport_delay') {
      const seen = new Map()
      planDetail.trips.forEach((tr) => seen.set(tr.truck_id, tr.truck_name))
      return Array.from(seen.entries()).map(([id, label]) => ({ id, label }))
    }
    if (eventType === 'resource_maintenance') {
      const seen = new Map()
      planDetail.tasks.forEach((t) => seen.set(t.baler_id, t.baler_name))
      planDetail.trips.forEach((tr) => seen.set(tr.truck_id, tr.truck_name))
      return Array.from(seen.entries()).map(([id, label]) => ({ id, label }))
    }
    if (eventType === 'buyer_cancellation' || eventType === 'buyer_capacity_reduction') {
      const seen = new Map()
      planDetail.tasks.forEach((t) => seen.set(t.buyer_id, t.buyer_name))
      return Array.from(seen.entries()).map(([id, label]) => ({ id, label }))
    }
    if (eventType === 'deadline_change') {
      return planDetail.tasks.map((t) => ({ id: t.field_id, label: t.field_name }))
    }
    return []
  }, [planDetail, eventType])

  const effectiveTargetId = useMemo(() => {
    if (!targetOptions.length) return ''
    return targetOptions.some((o) => o.id === targetId) ? targetId : targetOptions[0].id
  }, [targetOptions, targetId])

  const fieldsById = useMemo(
    () => Object.fromEntries(fields.map((f) => [f.id, f])),
    [fields]
  )

  async function handleTriggerRescue(e) {
    e.preventDefault()
    if (!selectedPlanId) return
    setRunning(true)
    setError('')
    try {
      const parsedHours = restrictedHoursText
        .split(',')
        .map((s) => Number(s.trim()))
        .filter((n) => Number.isInteger(n) && n >= 0)

      const res = await api.reportDisruption({
        plan_id: selectedPlanId,
        event_type: eventType,
        target_entity_type: targetMeta.target,
        target_entity_id: targetMeta.target === 'weather' ? null : effectiveTargetId,
        disruption_hour: Number(disruptionHour),
        new_capacity_kg: eventType === 'buyer_capacity_reduction' ? Number(newCapacityKg) : null,
        new_deadline_hour: eventType === 'deadline_change' ? Number(newDeadlineHour) : null,
        delay_hours: eventType === 'transport_delay' ? Number(delayHours) : null,
        restricted_hours: eventType === 'weather_disruption' ? parsedHours : [],
        reason: reason.trim(),
        is_simulation: isSimulation,
        auto_activate_revised: !isSimulation,
      })
      setActiveRevision(res)
      const [evList, planList] = await Promise.all([api.rescueEvents(true), api.plans(false)])
      setEvents(evList)
      setPlans(planList)
      refreshAll()
    } catch (err) {
      setError(err.message)
    } finally {
      setRunning(false)
    }
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
      <section className="sc-panel">
        <div className="sc-panel-header">
          <div>
            <h2 className="sc-panel-title">Automatic Deadline Rescue Engine</h2>
            <p className="sc-panel-subtitle">
              Report or simulate an operational disruption; the backend re-runs MILP optimization over remaining constraints and validates the revised schedule
            </p>
          </div>
          <StatusBadge
            status={isSimulation ? 'draft' : 'critical'}
            label={isSimulation ? 'Isolated Simulation Mode' : 'Live Operational Mode'}
          />
        </div>

        {loading ? (
          <LoadingState />
        ) : plans.length === 0 ? (
          <EmptyState
            title="No operational plan available to rescue"
            description="Go to Smart Scheduling first and generate (and optionally activate) a collection plan."
          />
        ) : (
          <form onSubmit={handleTriggerRescue} style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
            <div className="sc-form-grid">
              <div className="sc-field">
                <label htmlFor="rsc-plan">Base Plan</label>
                <select id="rsc-plan" className="sc-select" value={selectedPlanId} onChange={(e) => setSelectedPlanId(e.target.value)}>
                  {plans.map((p) => (
                    <option key={p.id} value={p.id}>
                      v{p.version} — {p.status} ({p.cleared_fields_count} fields)
                    </option>
                  ))}
                </select>
              </div>
              <div className="sc-field">
                <label htmlFor="rsc-ev">Disruption Event Type</label>
                <select id="rsc-ev" className="sc-select" value={eventType} onChange={(e) => setEventType(e.target.value)}>
                  {EVENT_TYPES.map((ev) => (
                    <option key={ev.value} value={ev.value}>{ev.label}</option>
                  ))}
                </select>
              </div>
              {targetMeta.target !== 'weather' && (
                <div className="sc-field">
                  <label htmlFor="rsc-target">Assigned Target ({targetMeta.target})</label>
                  <select id="rsc-target" className="sc-select" required value={effectiveTargetId} onChange={(e) => setTargetId(e.target.value)}>
                    {targetOptions.map((o) => (
                      <option key={o.id} value={o.id}>{o.label}</option>
                    ))}
                  </select>
                </div>
              )}
              <div className="sc-field">
                <label htmlFor="rsc-hour">Disruption Hour</label>
                <input id="rsc-hour" type="number" step="0.5" min="0" className="sc-input" value={disruptionHour} onChange={(e) => setDisruptionHour(e.target.value)} />
              </div>
              {eventType === 'buyer_capacity_reduction' && (
                <div className="sc-field">
                  <label htmlFor="rsc-cap">Reduced Demand (kg)</label>
                  <input id="rsc-cap" type="number" min="1" className="sc-input" value={newCapacityKg} onChange={(e) => setNewCapacityKg(e.target.value)} />
                </div>
              )}
              {eventType === 'deadline_change' && (
                <div className="sc-field">
                  <label htmlFor="rsc-dead">New Deadline Hour</label>
                  <input id="rsc-dead" type="number" min="1" className="sc-input" value={newDeadlineHour} onChange={(e) => setNewDeadlineHour(e.target.value)} />
                </div>
              )}
              {eventType === 'transport_delay' && (
                <div className="sc-field">
                  <label htmlFor="rsc-delay">Delay Duration (hours)</label>
                  <input id="rsc-delay" type="number" step="0.5" min="0.5" className="sc-input" value={delayHours} onChange={(e) => setDelayHours(e.target.value)} />
                </div>
              )}
              {eventType === 'weather_disruption' && (
                <div className="sc-field">
                  <label htmlFor="rsc-wh">Restricted Hours (comma-sep)</label>
                  <input id="rsc-wh" className="sc-input" value={restrictedHoursText} onChange={(e) => setRestrictedHoursText(e.target.value)} placeholder="4, 5, 6" />
                </div>
              )}
              <div className="sc-field">
                <label htmlFor="rsc-reason">Disruption Reason</label>
                <input id="rsc-reason" className="sc-input" value={reason} onChange={(e) => setReason(e.target.value)} />
              </div>
            </div>

            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 12 }}>
              <label style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 13 }}>
                <input type="checkbox" checked={isSimulation} onChange={(e) => setIsSimulation(e.target.checked)} />
                <span><strong>Simulation mode</strong> (evaluates real MILP rescue without modifying Supabase resource/buyer records)</span>
              </label>

              <button type="submit" className="sc-btn sc-btn-danger" disabled={running || (!effectiveTargetId && targetMeta.target !== 'weather')}>
                <Zap size={15} /> {running ? 'Running Rescue Optimization...' : 'Trigger Disruption & Auto-Rescue'}
              </button>
            </div>
          </form>
        )}

        {error && <div style={{ marginTop: 12 }}><ErrorState message={error} onRetry={loadInitial} /></div>}
      </section>

      {activeRevision && (
        <section className="sc-panel">
          <div className="sc-panel-header">
            <div>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                <h2 className="sc-panel-title">Rescue Outcome Comparison</h2>
                <StatusBadge status={activeRevision.status} />
                {activeRevision.is_simulation && <StatusBadge status="draft" label="Simulation" />}
                {activeRevision.revised_plan && (
                  <StatusBadge
                    status={activeRevision.revised_plan.validator_passed ? 'optimal' : 'failed'}
                    label={activeRevision.revised_plan.validator_passed ? 'Revised Plan Validated' : 'Validation Failed'}
                  />
                )}
              </div>
              <p className="sc-panel-subtitle">
                {activeRevision.disruption_reason} · {activeRevision.explanation?.summary} ·
                Additional cost: <strong>₹{Number(activeRevision.additional_cost_inr).toLocaleString()}</strong>
              </p>
            </div>
          </div>

          {activeRevision.human_intervention_required && (
            <div className="sc-alert sc-alert-danger" style={{ marginBottom: 14 }}>
              <div style={{ display: 'flex', gap: 8, alignItems: 'flex-start' }}>
                <AlertTriangle size={18} style={{ flexShrink: 0, marginTop: 2 }} />
                <div>
                  <strong>Human Intervention Escalation Required</strong>
                  <div style={{ marginTop: 3 }}>
                    One or more fields cannot be served within remaining deadlines and resource capacities.
                  </div>
                </div>
              </div>
            </div>
          )}

          {activeRevision.rescued_fields?.length > 0 && (
            <div style={{ marginBottom: 18 }}>
              <h3 style={{ margin: '0 0 8px', fontSize: 14 }}>Before-and-After Rescued Assignments</h3>
              <div className="sc-table-wrap">
                <table className="sc-table">
                  <thead>
                    <tr>
                      <th>Field</th>
                      <th>Previous Baler → Replacement</th>
                      <th>Previous Trucks → Replacement</th>
                      <th>Previous Buyer → Replacement</th>
                      <th>Clearance (Orig → Rev)</th>
                      <th>Remaining Slack</th>
                      <th>Δ Cost</th>
                    </tr>
                  </thead>
                  <tbody>
                    {activeRevision.rescued_fields.map((rf) => (
                      <tr key={rf.field_id}>
                        <td><strong>{rf.field_name}</strong></td>
                        <td>{rf.previous_baler} → <strong>{rf.replacement_baler}</strong></td>
                        <td>{(rf.previous_trucks || []).join(', ')} → <strong>{(rf.replacement_trucks || []).join(', ')}</strong></td>
                        <td>{rf.previous_buyer} → <strong>{rf.replacement_buyer}</strong></td>
                        <td className="sc-num">H{rf.original_clearance_hour} → <strong>H{rf.revised_clearance_hour}</strong></td>
                        <td className="sc-num"><strong>{rf.remaining_deadline_slack_hours}h</strong></td>
                        <td className="sc-num">₹{rf.additional_cost_inr}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {activeRevision.unresolved_fields?.length > 0 && (
            <div style={{ marginBottom: 18 }}>
              <h3 style={{ margin: '0 0 8px', fontSize: 14 }}>Unresolved / Infeasible Fields ({activeRevision.unresolved_fields.length})</h3>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                {activeRevision.unresolved_fields.map((uf) => (
                  <div key={uf.field_id} className="sc-alert sc-alert-warning">
                    <div>
                      <strong>{uf.field_name}</strong>
                      <ul style={{ margin: '4px 0 0', paddingLeft: 18 }}>
                        {(uf.reasons || []).map((r, i) => <li key={i}>{r}</li>)}
                      </ul>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {activeRevision.revised_plan?.tasks?.length > 0 && (
            <div>
              <h3 style={{ margin: '0 0 8px', fontSize: 14 }}>Revised Collection Timeline</h3>
              <ResourceTimeline
                tasks={activeRevision.revised_plan.tasks}
                horizonHours={activeRevision.revised_plan.horizon_hours}
                fieldsById={fieldsById}
              />
            </div>
          )}
        </section>
      )}

      <section className="sc-panel">
        <div className="sc-panel-header">
          <div>
            <h2 className="sc-panel-title">Disruption & Rescue History ({events.length})</h2>
          </div>
        </div>
        {events.length === 0 ? (
          <EmptyState title="No disruption events logged yet" icon={ShieldAlert} />
        ) : (
          <div className="sc-table-wrap">
            <table className="sc-table">
              <thead>
                <tr>
                  <th>Reported</th>
                  <th>Event</th>
                  <th>Reason</th>
                  <th>Outcome</th>
                  <th>Mode</th>
                  <th>Inspect</th>
                </tr>
              </thead>
              <tbody>
                {events.map((ev) => (
                  <tr key={ev.id}>
                    <td>{new Date(ev.created_at).toLocaleString()}</td>
                    <td>{ev.event_type}</td>
                    <td>{ev.disruption_reason || '—'}</td>
                    <td><StatusBadge status={ev.status} /></td>
                    <td><StatusBadge status={ev.is_simulation ? 'draft' : 'active'} label={ev.is_simulation ? 'Simulation' : 'Operational'} /></td>
                    <td>
                      <button
                        type="button"
                        className="sc-btn sc-btn-sm"
                        onClick={async () => setActiveRevision(await api.rescueEventDetail(ev.id))}
                      >
                        Compare
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  )
}
