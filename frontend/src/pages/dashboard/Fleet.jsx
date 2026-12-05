import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, Edit2, Plus, Tractor, Trash2, Truck } from 'lucide-react'
import { api } from '../../services/api'
import { useDashboard } from '../../hooks/useDashboardContext'
import {
  ConfirmDialog,
  EmptyState,
  ErrorState,
  LoadingState,
  StatusBadge,
} from '../../components/dashboard/StatusBadge'

const EMPTY_RES = {
  name: '',
  resource_type: 'baler',
  operator_name: '',
  latitude: '30.265',
  longitude: '75.855',
  processing_kg_per_hour: '2200',
  load_capacity_kg: '4500',
  travel_speed_kmph: '25',
  cost_per_hour: '750',
  available_from_hour: '0',
  available_until_hour: '24',
}

export default function Fleet() {
  const { refreshAll } = useDashboard()
  const [resources, setResources] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [feedback, setFeedback] = useState('')
  const [rescueNotice, setRescueNotice] = useState(null)
  const [form, setForm] = useState(EMPTY_RES)
  const [editingId, setEditingId] = useState(null)
  const [saving, setSaving] = useState(false)
  const [busyId, setBusyId] = useState(null)
  const [deleteTarget, setDeleteTarget] = useState(null)

  const loadResources = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      setResources(await api.resources())
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadResources()
  }, [loadResources])

  async function handleSubmit(e) {
    e.preventDefault()
    setSaving(true)
    setError('')
    setFeedback('')
    const isBaler = form.resource_type === 'baler'
    const payload = {
      name: form.name.trim(),
      resource_type: form.resource_type,
      operator_name: form.operator_name.trim(),
      latitude: Number(form.latitude),
      longitude: Number(form.longitude),
      processing_kg_per_hour: isBaler ? Number(form.processing_kg_per_hour) : null,
      load_capacity_kg: isBaler ? null : Number(form.load_capacity_kg),
      travel_speed_kmph: Number(form.travel_speed_kmph),
      cost_per_hour: Number(form.cost_per_hour),
      available_from_hour: Number(form.available_from_hour),
      available_until_hour: Number(form.available_until_hour),
      status: 'available',
    }
    try {
      if (editingId) {
        await api.updateResource(editingId, payload)
        setFeedback('Resource updated.')
      } else {
        await api.createResource(payload)
        setFeedback('Machinery resource registered.')
      }
      setEditingId(null)
      setForm(EMPTY_RES)
      await loadResources()
      refreshAll()
    } catch (err) {
      setError(err.message)
    } finally {
      setSaving(false)
    }
  }

  async function handleStatusChange(res, nextStatus) {
    setBusyId(res.id)
    setError('')
    setFeedback('')
    setRescueNotice(null)
    try {
      const updated = await api.updateResourceStatus(res.id, nextStatus, true)
      if (updated.active_plan_affected && updated.rescue_revision_id) {
        setRescueNotice({
          resourceName: res.name,
          status: updated.rescue_status,
          revisionId: updated.rescue_revision_id,
        })
      } else {
        setFeedback(`${res.name} status updated to ${nextStatus}.`)
      }
      await loadResources()
      refreshAll()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusyId(null)
    }
  }

  async function confirmDelete() {
    if (!deleteTarget) return
    try {
      await api.deleteResource(deleteTarget.id)
      setFeedback(`Deleted ${deleteTarget.name}.`)
      setDeleteTarget(null)
      await loadResources()
      refreshAll()
    } catch (err) {
      setDeleteTarget(null)
      setError(err.message)
    }
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
      {rescueNotice && (
        <div className={`sc-alert ${rescueNotice.status === 'infeasible' ? 'sc-alert-danger' : 'sc-alert-warning'}`}>
          <div>
            <strong>Automatic Deadline Rescue Triggered for {rescueNotice.resourceName}</strong>
            <div style={{ marginTop: 3 }}>
              Status change affected an active schedule. Rescue outcome: <strong>{rescueNotice.status}</strong> (Revision {rescueNotice.revisionId.slice(0, 8)}).
            </div>
          </div>
          <Link to="/dashboard/rescue" className="sc-btn sc-btn-sm">
            Inspect Rescue Comparison <ArrowRight size={13} />
          </Link>
        </div>
      )}

      <section className="sc-panel">
        <div className="sc-panel-header">
          <div>
            <h2 className="sc-panel-title">{editingId ? 'Edit Machinery / Truck' : 'Register Baler or Truck'}</h2>
            <p className="sc-panel-subtitle">Availability status changes on assigned resources automatically invoke the Deadline Rescue Engine</p>
          </div>
          {editingId && (
            <button type="button" className="sc-btn sc-btn-sm" onClick={() => { setEditingId(null); setForm(EMPTY_RES) }}>
              Cancel Edit
            </button>
          )}
        </div>

        <form onSubmit={handleSubmit} className="sc-form-grid">
          <div className="sc-field">
            <label htmlFor="res-name">Resource Name</label>
            <input id="res-name" className="sc-input" required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="e.g. Baler C" />
          </div>
          <div className="sc-field">
            <label htmlFor="res-type">Type</label>
            <select
              id="res-type"
              className="sc-select"
              disabled={Boolean(editingId)}
              value={form.resource_type}
              onChange={(e) => setForm({ ...form, resource_type: e.target.value })}
            >
              <option value="baler">Baler</option>
              <option value="truck">Truck</option>
            </select>
          </div>
          <div className="sc-field">
            <label htmlFor="res-op">Operator / Driver</label>
            <input id="res-op" className="sc-input" required value={form.operator_name} onChange={(e) => setForm({ ...form, operator_name: e.target.value })} placeholder="Operator name" />
          </div>
          {form.resource_type === 'baler' ? (
            <div className="sc-field">
              <label htmlFor="res-rate">Processing (kg/hr)</label>
              <input id="res-rate" type="number" min="1" className="sc-input" required value={form.processing_kg_per_hour} onChange={(e) => setForm({ ...form, processing_kg_per_hour: e.target.value })} />
            </div>
          ) : (
            <div className="sc-field">
              <label htmlFor="res-cap">Load Capacity (kg)</label>
              <input id="res-cap" type="number" min="1" className="sc-input" required value={form.load_capacity_kg} onChange={(e) => setForm({ ...form, load_capacity_kg: e.target.value })} />
            </div>
          )}
          <div className="sc-field">
            <label htmlFor="res-speed">Speed (km/h)</label>
            <input id="res-speed" type="number" step="0.1" min="1" className="sc-input" required value={form.travel_speed_kmph} onChange={(e) => setForm({ ...form, travel_speed_kmph: e.target.value })} />
          </div>
          <div className="sc-field">
            <label htmlFor="res-cost">Cost (₹/hr)</label>
            <input id="res-cost" type="number" min="0" className="sc-input" required value={form.cost_per_hour} onChange={(e) => setForm({ ...form, cost_per_hour: e.target.value })} />
          </div>
          <div className="sc-field">
            <label htmlFor="res-lat">Base Latitude</label>
            <input id="res-lat" type="number" step="any" className="sc-input" required value={form.latitude} onChange={(e) => setForm({ ...form, latitude: e.target.value })} />
          </div>
          <div className="sc-field">
            <label htmlFor="res-lon">Base Longitude</label>
            <input id="res-lon" type="number" step="any" className="sc-input" required value={form.longitude} onChange={(e) => setForm({ ...form, longitude: e.target.value })} />
          </div>
          <div className="sc-field">
            <label htmlFor="res-from">Available From (h)</label>
            <input id="res-from" type="number" min="0" className="sc-input" required value={form.available_from_hour} onChange={(e) => setForm({ ...form, available_from_hour: e.target.value })} />
          </div>
          <div className="sc-field">
            <label htmlFor="res-until">Available Until (h)</label>
            <input id="res-until" type="number" min="1" className="sc-input" required value={form.available_until_hour} onChange={(e) => setForm({ ...form, available_until_hour: e.target.value })} />
          </div>
          <div className="sc-field" style={{ justifyContent: 'flex-end' }}>
            <button type="submit" className="sc-btn sc-btn-primary" disabled={saving}>
              <Plus size={15} /> {saving ? 'Saving...' : editingId ? 'Update Resource' : 'Add Resource'}
            </button>
          </div>
        </form>
        {feedback && <div className="sc-alert sc-alert-success" style={{ marginTop: 12 }}>{feedback}</div>}
        {error && <div style={{ marginTop: 12 }}><ErrorState message={error} onRetry={loadResources} /></div>}
      </section>

      <section className="sc-panel">
        <div className="sc-panel-header">
          <div>
            <h2 className="sc-panel-title">Fleet Inventory ({resources.length})</h2>
            <p className="sc-panel-subtitle">Switch status to test automatic deadline rescue on active schedules</p>
          </div>
        </div>
        {loading ? (
          <LoadingState />
        ) : resources.length === 0 ? (
          <EmptyState title="No machinery resources registered" />
        ) : (
          <div className="sc-grid-2">
            {resources.map((r) => (
              <article key={r.id} className="sc-panel" style={{ padding: 16 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 12 }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                    {r.resource_type === 'baler' ? <Tractor size={22} /> : <Truck size={22} />}
                    <div>
                      <strong>{r.name}</strong>
                      <div style={{ fontSize: 12, color: 'var(--sc-muted)' }}>
                        {r.resource_type.toUpperCase()} · {r.operator_name}
                      </div>
                    </div>
                  </div>
                  <StatusBadge status={r.status} />
                </div>

                <div style={{ marginTop: 12, fontSize: 13, display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 6 }}>
                  <div>
                    Capacity:{' '}
                    <strong>
                      {r.resource_type === 'baler'
                        ? `${Number(r.processing_kg_per_hour).toLocaleString()} kg/hr`
                        : `${Number(r.load_capacity_kg).toLocaleString()} kg/load`}
                    </strong>
                  </div>
                  <div>Cost: <strong>₹{r.cost_per_hour}/hr</strong></div>
                  <div>Speed: <strong>{r.travel_speed_kmph} km/h</strong></div>
                  <div>Window: <strong>H{r.available_from_hour}–H{r.available_until_hour}</strong></div>
                </div>

                <div style={{ marginTop: 14, display: 'flex', gap: 8, alignItems: 'center', justifyContent: 'space-between' }}>
                  <select
                    aria-label={`Status of ${r.name}`}
                    className="sc-select"
                    style={{ width: 160 }}
                    value={r.status}
                    disabled={busyId === r.id}
                    onChange={(e) => handleStatusChange(r, e.target.value)}
                  >
                    <option value="available">Available</option>
                    <option value="unavailable">Unavailable</option>
                    <option value="maintenance">Maintenance</option>
                  </select>
                  <div style={{ display: 'flex', gap: 6 }}>
                    <button
                      type="button"
                      className="sc-btn sc-btn-sm"
                      onClick={() => {
                        setEditingId(r.id)
                        setForm({
                          name: r.name,
                          resource_type: r.resource_type,
                          operator_name: r.operator_name,
                          latitude: String(r.latitude),
                          longitude: String(r.longitude),
                          processing_kg_per_hour: String(r.processing_kg_per_hour || 2200),
                          load_capacity_kg: String(r.load_capacity_kg || 4500),
                          travel_speed_kmph: String(r.travel_speed_kmph),
                          cost_per_hour: String(r.cost_per_hour),
                          available_from_hour: String(r.available_from_hour),
                          available_until_hour: String(r.available_until_hour),
                        })
                      }}
                    >
                      <Edit2 size={13} /> Edit
                    </button>
                    <button
                      type="button"
                      className="sc-btn sc-btn-sm"
                      style={{ color: 'var(--sc-red)' }}
                      onClick={() => setDeleteTarget(r)}
                    >
                      <Trash2 size={13} />
                    </button>
                  </div>
                </div>
              </article>
            ))}
          </div>
        )}
      </section>

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title="Delete Resource"
        message={`Delete "${deleteTarget?.name}"? Resources referenced by plans cannot be deleted.`}
        confirmLabel="Delete"
        danger
        onConfirm={confirmDelete}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  )
}
