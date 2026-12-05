import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  AlertTriangle,
  ArrowRight,
  CalendarClock,
  CheckCircle2,
  Factory,
  ShieldAlert,
  Tractor,
  Truck,
  Users,
  Wheat,
} from 'lucide-react'
import { useDashboard } from '../../hooks/useDashboardContext'
import { api } from '../../services/api'
import OperationsMap from '../../components/dashboard/OperationsMap'
import {
  ErrorState,
  LoadingState,
  StatCard,
  StatusBadge,
} from '../../components/dashboard/StatusBadge'

const fmt = (n) => (n == null ? null : Number(n).toLocaleString('en-IN'))

export default function Overview() {
  const { summary, risks, error: ctxError, loading: ctxLoading, refreshAll } = useDashboard()
  const [fields, setFields] = useState([])
  const [resources, setResources] = useState([])
  const [buyers, setBuyers] = useState([])
  const [hotspots, setHotspots] = useState([])
  const [activePlanDetail, setActivePlanDetail] = useState(null)
  const [mapError, setMapError] = useState('')
  const [mapLoading, setMapLoading] = useState(true)

  const loadMapData = useCallback(async () => {
    setMapLoading(true)
    setMapError('')
    const [fRes, rRes, bRes, hRes] = await Promise.allSettled([
      api.fields(),
      api.resources(),
      api.buyers(),
      api.satelliteHotspots(150),
    ])
    if (fRes.status === 'fulfilled') setFields(fRes.value)
    if (rRes.status === 'fulfilled') setResources(rRes.value)
    if (bRes.status === 'fulfilled') setBuyers(bRes.value)
    if (hRes.status === 'fulfilled') setHotspots(hRes.value)

    if (fRes.status === 'rejected' || rRes.status === 'rejected' || bRes.status === 'rejected') {
      setMapError('One or more geospatial entity endpoints failed to load.')
    }
    setMapLoading(false)
  }, [])

  useEffect(() => {
    loadMapData()
  }, [loadMapData])

  useEffect(() => {
    const pid = summary?.active_plan?.id || summary?.latest_draft_plan?.id
    if (!pid) {
      setActivePlanDetail(null)
      return
    }
    let cancelled = false
    api
      .planDetail(pid)
      .then((d) => {
        if (!cancelled) setActivePlanDetail(d)
      })
      .catch(() => {
        if (!cancelled) setActivePlanDetail(null)
      })
    return () => {
      cancelled = true
    }
  }, [summary?.active_plan?.id, summary?.latest_draft_plan?.id])

  const risksByFieldId = useMemo(
    () => Object.fromEntries((risks?.fields || []).map((f) => [f.field_id, f])),
    [risks]
  )

  const c = summary?.counts

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
      {ctxError && <ErrorState message={ctxError} onRetry={refreshAll} />}

      {summary?.intervention_required_plan && (
        <div className="sc-alert sc-alert-danger">
          <div>
            <strong>Operational Plan Requires Human Intervention</strong>
            <div style={{ marginTop: 3 }}>
              Plan v{summary.intervention_required_plan.version} was invalidated due to a disruption with unresolved field deadlines.
            </div>
          </div>
          <Link to="/dashboard/rescue" className="sc-btn sc-btn-danger sc-btn-sm">
            Review in Deadline Rescue <ArrowRight size={14} />
          </Link>
        </div>
      )}

      <div className="sc-stats-grid">
        <StatCard label="Registered Farmers" value={c ? fmt(c.registered_farmers) : null} icon={Users} />
        <StatCard
          label="Agricultural Fields"
          value={c ? fmt(c.agricultural_fields) : null}
          meta={c ? `${c.pending_operations} pending/scheduled` : ''}
          icon={Wheat}
        />
        <StatCard
          label="Registered Residue"
          value={c ? fmt(c.total_residue_kg) : null}
          unit="kg"
          meta={c ? `${fmt(c.remaining_residue_kg)} kg remaining` : ''}
          icon={Wheat}
        />
        <StatCard
          label="Balers Available"
          value={c ? `${c.available_balers} / ${c.total_balers}` : null}
          icon={Tractor}
        />
        <StatCard
          label="Trucks Available"
          value={c ? `${c.available_trucks} / ${c.total_trucks}` : null}
          icon={Truck}
        />
        <StatCard
          label="Active Buyers"
          value={c ? `${c.active_buyers} / ${c.total_buyers}` : null}
          icon={Factory}
        />
        <StatCard
          label="Critical / Infeasible Risk"
          value={c ? fmt(c.critical_risk_fields) : null}
          meta={c ? `${c.fields_approaching_deadlines} approaching <=6h` : ''}
          icon={AlertTriangle}
        />
        <StatCard
          label="Planned vs Completed"
          value={c ? `${fmt(c.scheduled_collection_kg)} kg` : null}
          meta={c ? `${fmt(c.completed_collection_kg)} kg delivered` : ''}
          icon={CheckCircle2}
        />
        <StatCard
          label="Unresolved Disruptions"
          value={c ? fmt(c.unresolved_disruptions) : null}
          meta={c ? `${c.historical_disruptions} historical · ${c.rescued_fields} rescued field(s)` : ''}
          icon={ShieldAlert}
        />
      </div>

      <div className="sc-grid-2">
        <section className="sc-panel">
          <div className="sc-panel-header">
            <div>
              <h2 className="sc-panel-title">Active Plan & Schedule Status</h2>
              <p className="sc-panel-subtitle">Real-time distinction between draft, active, and intervention plans</p>
            </div>
            <Link to="/dashboard/scheduling" className="sc-btn sc-btn-primary sc-btn-sm">
              <CalendarClock size={14} /> Open Scheduler
            </Link>
          </div>
          {ctxLoading && !summary ? (
            <LoadingState />
          ) : summary?.active_plan ? (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8, fontSize: 13 }}>
              <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
                <strong>Operational Plan v{summary.active_plan.version}</strong>
                <StatusBadge status={summary.active_plan.status} />
                <StatusBadge
                  status={summary.active_plan.validator_passed ? 'optimal' : 'failed'}
                  label={summary.active_plan.validator_passed ? 'Validator Passed' : 'Validation Failed'}
                />
              </div>
              <div style={{ color: 'var(--sc-muted)' }}>
                Cleared fields: <strong>{summary.active_plan.cleared_fields_count}</strong> · Unserved fields:{' '}
                <strong>{summary.active_plan.unserved_fields_count}</strong>
              </div>
            </div>
          ) : summary?.latest_draft_plan ? (
            <div className="sc-alert sc-alert-info">
              <div>
                <strong>Draft Plan v{summary.latest_draft_plan.version} Ready</strong>
                <div style={{ marginTop: 2 }}>
                  Draft plans are not operationally active until validated and activated.
                </div>
              </div>
              <Link to="/dashboard/scheduling" className="sc-btn sc-btn-sm">
                Review & Activate
              </Link>
            </div>
          ) : (
            <div style={{ fontSize: 13, color: 'var(--sc-muted)' }}>
              No active operational plan yet. Generate a MILP collection schedule in Smart Scheduling.
            </div>
          )}
        </section>

        <section className="sc-panel">
          <div className="sc-panel-header">
            <div>
              <h2 className="sc-panel-title">Latest Automatic Deadline Rescue</h2>
              <p className="sc-panel-subtitle">Event-driven rescheduling audit</p>
            </div>
            <Link to="/dashboard/rescue" className="sc-btn sc-btn-sm">
              <ShieldAlert size={14} /> Rescue Console
            </Link>
          </div>
          {summary?.latest_rescue ? (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8, fontSize: 13 }}>
              <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
                <StatusBadge status={summary.latest_rescue.status} />
                <span style={{ color: 'var(--sc-muted)' }}>
                  {new Date(summary.latest_rescue.created_at).toLocaleString()}
                </span>
              </div>
              <div>{summary.latest_rescue.summary}</div>
            </div>
          ) : (
            <div style={{ fontSize: 13, color: 'var(--sc-muted)' }}>
              No operational rescue events recorded yet. Test disruption recovery in the Deadline Rescue console.
            </div>
          )}
        </section>
      </div>

      <section className="sc-panel">
        <div className="sc-panel-header">
          <div>
            <h2 className="sc-panel-title">Regional Agricultural Operations Map</h2>
            <p className="sc-panel-subtitle">
              Fields colored by deadline risk, machinery depots, biomass buyers, planned routes, and stored NASA FIRMS observations
            </p>
          </div>
          <button type="button" className="sc-btn sc-btn-sm" onClick={loadMapData} disabled={mapLoading}>
            Reload Map Layers
          </button>
        </div>

        {mapError && <ErrorState message={mapError} onRetry={loadMapData} />}
        {mapLoading ? (
          <LoadingState message="Loading map coordinates..." />
        ) : (
          <OperationsMap
            fields={fields}
            resources={resources}
            buyers={buyers}
            hotspots={hotspots}
            risksByFieldId={risksByFieldId}
            plan={activePlanDetail}
          />
        )}
      </section>
    </div>
  )
}
