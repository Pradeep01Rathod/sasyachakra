import { useCallback, useEffect, useMemo, useState } from 'react'
import { Edit2, Eye, Plus, Trash2, X } from 'lucide-react'
import { api } from '../../services/api'
import { useDashboard } from '../../hooks/useDashboardContext'
import {
  ConfirmDialog,
  EmptyState,
  ErrorState,
  LoadingState,
  StatusBadge,
} from '../../components/dashboard/StatusBadge'

const EMPTY_FIELD = {
  farmer_id: '',
  name: '',
  crop_type: 'paddy',
  latitude: '30.275',
  longitude: '75.860',
  area_hectares: '2.0',
  residue_kg: '5000',
  residue_source: 'estimated',
  priority: '1',
  ready_hour: '0',
  deadline_hour: '18',
}

export default function Fields() {
  const { risks, refreshAll } = useDashboard()
  const [fields, setFields] = useState([])
  const [farmers, setFarmers] = useState([])
  const [filterCrop, setFilterCrop] = useState('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [feedback, setFeedback] = useState('')
  const [form, setForm] = useState(EMPTY_FIELD)
  const [editingId, setEditingId] = useState(null)
  const [saving, setSaving] = useState(false)
  const [deleteTarget, setDeleteTarget] = useState(null)
  const [detailField, setDetailField] = useState(null)

  const loadData = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const [fldList, frmList] = await Promise.all([api.fields(), api.farmers()])
      setFields(fldList)
      setFarmers(frmList)
      setForm((prev) => ({
        ...prev,
        farmer_id: prev.farmer_id || frmList[0]?.id || '',
      }))
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadData()
  }, [loadData])

  const farmerNames = useMemo(
    () => Object.fromEntries(farmers.map((f) => [f.id, f.name])),
    [farmers]
  )
  const riskMap = useMemo(
    () => Object.fromEntries((risks?.fields || []).map((r) => [r.field_id, r])),
    [risks]
  )

  const visibleFields = useMemo(() => {
    if (!filterCrop) return fields
    return fields.filter((f) => f.crop_type.toLowerCase() === filterCrop)
  }, [fields, filterCrop])

  async function handleSubmit(e) {
    e.preventDefault()
    setSaving(true)
    setError('')
    setFeedback('')

    const ready = Number(form.ready_hour)
    const deadline = Number(form.deadline_hour)
    if (deadline <= ready) {
      setError('Deadline hour must be strictly greater than ready hour.')
      setSaving(false)
      return
    }

    const resKg = Number(form.residue_kg)
    const payload = {
      farmer_id: form.farmer_id,
      name: form.name.trim(),
      crop_type: form.crop_type.trim().toLowerCase(),
      latitude: Number(form.latitude),
      longitude: Number(form.longitude),
      area_hectares: Number(form.area_hectares),
      residue_kg: resKg,
      residue_source: form.residue_source,
      confirmed_residue_kg: form.residue_source === 'farmer_confirmed' ? resKg : null,
      remaining_residue_kg: editingId ? undefined : resKg,
      priority: Number(form.priority),
      ready_hour: ready,
      deadline_hour: deadline,
    }
    if (payload.remaining_residue_kg === undefined) {
      delete payload.remaining_residue_kg
    }

    try {
      if (editingId) {
        await api.updateField(editingId, payload)
        setFeedback('Field updated successfully.')
      } else {
        await api.createField(payload)
        setFeedback('Agricultural field registered successfully.')
      }
      setEditingId(null)
      setForm({ ...EMPTY_FIELD, farmer_id: farmers[0]?.id || '' })
      await loadData()
      refreshAll()
    } catch (err) {
      setError(err.message)
    } finally {
      setSaving(false)
    }
  }

  async function confirmDelete() {
    if (!deleteTarget) return
    setError('')
    setFeedback('')
    try {
      await api.deleteField(deleteTarget.id)
      setFeedback(`Deleted field "${deleteTarget.name}".`)
      setDeleteTarget(null)
      await loadData()
      refreshAll()
    } catch (err) {
      setDeleteTarget(null)
      setError(err.message)
    }
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
      <section className="sc-panel">
        <div className="sc-panel-header">
          <div>
            <h2 className="sc-panel-title">{editingId ? 'Edit Agricultural Field' : 'Register Agricultural Field'}</h2>
            <p className="sc-panel-subtitle">Distinguish estimated vs farmer-confirmed residue quantities and deadline windows</p>
          </div>
          {editingId && (
            <button
              type="button"
              className="sc-btn sc-btn-sm"
              onClick={() => {
                setEditingId(null)
                setForm({ ...EMPTY_FIELD, farmer_id: farmers[0]?.id || '' })
              }}
            >
              Cancel Edit
            </button>
          )}
        </div>

        <form onSubmit={handleSubmit} className="sc-form-grid">
          <div className="sc-field">
            <label htmlFor="fld-farmer">Farmer</label>
            <select
              id="fld-farmer"
              className="sc-select"
              required
              value={form.farmer_id}
              onChange={(e) => setForm({ ...form, farmer_id: e.target.value })}
            >
              <option value="">Select farmer</option>
              {farmers.map((fm) => (
                <option key={fm.id} value={fm.id}>{fm.name} ({fm.village})</option>
              ))}
            </select>
          </div>
          <div className="sc-field">
            <label htmlFor="fld-name">Field Name</label>
            <input
              id="fld-name"
              className="sc-input"
              required
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
              placeholder="e.g. Sangrur Plot E"
            />
          </div>
          <div className="sc-field">
            <label htmlFor="fld-crop">Crop Type</label>
            <select
              id="fld-crop"
              className="sc-select"
              value={form.crop_type}
              onChange={(e) => setForm({ ...form, crop_type: e.target.value })}
            >
              <option value="paddy">Paddy</option>
              <option value="wheat">Wheat</option>
              <option value="maize">Maize</option>
              <option value="sugarcane">Sugarcane</option>
            </select>
          </div>
          <div className="sc-field">
            <label htmlFor="fld-area">Area (hectares)</label>
            <input
              id="fld-area"
              type="number"
              step="0.1"
              min="0.1"
              className="sc-input"
              required
              value={form.area_hectares}
              onChange={(e) => setForm({ ...form, area_hectares: e.target.value })}
            />
          </div>
          <div className="sc-field">
            <label htmlFor="fld-res">Residue (kg)</label>
            <input
              id="fld-res"
              type="number"
              min="1"
              className="sc-input"
              required
              value={form.residue_kg}
              onChange={(e) => setForm({ ...form, residue_kg: e.target.value })}
            />
          </div>
          <div className="sc-field">
            <label htmlFor="fld-src">Residue Source</label>
            <select
              id="fld-src"
              className="sc-select"
              value={form.residue_source}
              onChange={(e) => setForm({ ...form, residue_source: e.target.value })}
            >
              <option value="estimated">Estimated</option>
              <option value="farmer_confirmed">Farmer Confirmed</option>
            </select>
          </div>
          <div className="sc-field">
            <label htmlFor="fld-lat">Latitude</label>
            <input
              id="fld-lat"
              type="number"
              step="any"
              className="sc-input"
              required
              value={form.latitude}
              onChange={(e) => setForm({ ...form, latitude: e.target.value })}
            />
          </div>
          <div className="sc-field">
            <label htmlFor="fld-lon">Longitude</label>
            <input
              id="fld-lon"
              type="number"
              step="any"
              className="sc-input"
              required
              value={form.longitude}
              onChange={(e) => setForm({ ...form, longitude: e.target.value })}
            />
          </div>
          <div className="sc-field">
            <label htmlFor="fld-ready">Ready Hour</label>
            <input
              id="fld-ready"
              type="number"
              min="0"
              className="sc-input"
              required
              value={form.ready_hour}
              onChange={(e) => setForm({ ...form, ready_hour: e.target.value })}
            />
          </div>
          <div className="sc-field">
            <label htmlFor="fld-dead">Deadline Hour</label>
            <input
              id="fld-dead"
              type="number"
              min="1"
              className="sc-input"
              required
              value={form.deadline_hour}
              onChange={(e) => setForm({ ...form, deadline_hour: e.target.value })}
            />
          </div>
          <div className="sc-field">
            <label htmlFor="fld-prio">Priority (1-5)</label>
            <input
              id="fld-prio"
              type="number"
              min="1"
              max="5"
              className="sc-input"
              required
              value={form.priority}
              onChange={(e) => setForm({ ...form, priority: e.target.value })}
            />
          </div>
          <div className="sc-field" style={{ justifyContent: 'flex-end' }}>
            <button type="submit" className="sc-btn sc-btn-primary" disabled={saving || !farmers.length}>
              <Plus size={15} />
              {saving ? 'Saving...' : editingId ? 'Update Field' : 'Register Field'}
            </button>
          </div>
        </form>
        {feedback && <div className="sc-alert sc-alert-success" style={{ marginTop: 12 }}>{feedback}</div>}
        {error && <div style={{ marginTop: 12 }}><ErrorState message={error} onRetry={loadData} /></div>}
      </section>

      <section className="sc-panel">
        <div className="sc-panel-header">
          <div>
            <h2 className="sc-panel-title">Registered Fields ({visibleFields.length})</h2>
            <p className="sc-panel-subtitle">Click Details to inspect explainable deadline slack and operational risk</p>
          </div>
          <select
            aria-label="Filter by crop"
            className="sc-select"
            style={{ width: 170 }}
            value={filterCrop}
            onChange={(e) => setFilterCrop(e.target.value)}
          >
            <option value="">All crops</option>
            <option value="paddy">Paddy</option>
            <option value="wheat">Wheat</option>
            <option value="maize">Maize</option>
            <option value="sugarcane">Sugarcane</option>
          </select>
        </div>

        {loading ? (
          <LoadingState />
        ) : visibleFields.length === 0 ? (
          <EmptyState title="No agricultural fields found" />
        ) : (
          <div className="sc-table-wrap">
            <table className="sc-table">
              <thead>
                <tr>
                  <th>Field</th>
                  <th>Farmer</th>
                  <th>Crop</th>
                  <th>Registered / Remaining</th>
                  <th>Source</th>
                  <th>Window</th>
                  <th>Status</th>
                  <th>Deadline Risk</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {visibleFields.map((fld) => {
                  const risk = riskMap[fld.id]
                  const rem = fld.remaining_residue_kg ?? fld.residue_kg
                  return (
                    <tr key={fld.id}>
                      <td><strong>{fld.name}</strong></td>
                      <td>{farmerNames[fld.farmer_id] || '—'}</td>
                      <td style={{ textTransform: 'capitalize' }}>{fld.crop_type}</td>
                      <td className="sc-num">
                        {Number(fld.residue_kg).toLocaleString()} / <strong>{Number(rem).toLocaleString()} kg</strong>
                      </td>
                      <td>
                        <StatusBadge
                          status={fld.residue_source === 'farmer_confirmed' ? 'completed' : 'draft'}
                          label={fld.residue_source === 'farmer_confirmed' ? 'Confirmed' : 'Estimated'}
                        />
                      </td>
                      <td className="sc-num">H{fld.ready_hour} → H{fld.deadline_hour}</td>
                      <td><StatusBadge status={fld.status} /></td>
                      <td>
                        {risk ? (
                          <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                            <StatusBadge status={risk.risk_level} />
                            <span style={{ fontSize: 11, color: 'var(--sc-muted)' }}>
                              {risk.deadline_slack_hours != null ? `${risk.deadline_slack_hours}h` : 'N/A'}
                            </span>
                          </div>
                        ) : (
                          '—'
                        )}
                      </td>
                      <td>
                        <div style={{ display: 'flex', gap: 6 }}>
                          <button type="button" className="sc-btn sc-btn-sm" onClick={() => setDetailField(fld)}>
                            <Eye size={13} /> Details
                          </button>
                          <button
                            type="button"
                            className="sc-btn sc-btn-sm"
                            disabled={fld.status !== 'pending' && fld.status !== 'scheduled'}
                            onClick={() => {
                              setEditingId(fld.id)
                              setForm({
                                farmer_id: fld.farmer_id,
                                name: fld.name,
                                crop_type: fld.crop_type,
                                latitude: String(fld.latitude),
                                longitude: String(fld.longitude),
                                area_hectares: String(fld.area_hectares),
                                residue_kg: String(fld.residue_kg),
                                residue_source: fld.residue_source || 'estimated',
                                priority: String(fld.priority || 1),
                                ready_hour: String(fld.ready_hour),
                                deadline_hour: String(fld.deadline_hour),
                              })
                            }}
                          >
                            <Edit2 size={13} />
                          </button>
                          <button
                            type="button"
                            className="sc-btn sc-btn-sm"
                            style={{ color: 'var(--sc-red)' }}
                            disabled={fld.status !== 'pending'}
                            onClick={() => setDeleteTarget(fld)}
                          >
                            <Trash2 size={13} />
                          </button>
                        </div>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {detailField && (
        <div className="sc-backdrop" role="dialog" aria-modal="true" aria-label="Field Details">
          <div className="sc-drawer">
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <h3 style={{ margin: 0 }}>{detailField.name}</h3>
              <button type="button" className="sc-btn sc-btn-sm" onClick={() => setDetailField(null)}>
                <X size={16} />
              </button>
            </div>
            <div className="sc-panel" style={{ padding: 14 }}>
              <div style={{ fontSize: 13, display: 'grid', gap: 6 }}>
                <div><strong>Crop:</strong> {detailField.crop_type}</div>
                <div><strong>Area:</strong> {detailField.area_hectares} ha</div>
                <div><strong>Coordinates:</strong> {detailField.latitude}, {detailField.longitude}</div>
                <div><strong>Remaining Residue:</strong> {Number(detailField.remaining_residue_kg ?? detailField.residue_kg).toLocaleString()} kg</div>
                <div><strong>Deadline:</strong> Hour {detailField.deadline_hour} (Ready Hour {detailField.ready_hour})</div>
              </div>
            </div>
            {riskMap[detailField.id] && (
              <div className="sc-panel" style={{ padding: 14 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 8 }}>
                  <strong>Operational Risk Classification</strong>
                  <StatusBadge status={riskMap[detailField.id].risk_level} />
                </div>
                <div style={{ fontSize: 13 }}>
                  Deadline slack: <strong>{riskMap[detailField.id].deadline_slack_hours ?? 'N/A'}h</strong> ·
                  Est. required time: <strong>{riskMap[detailField.id].estimated_required_hours ?? 'N/A'}h</strong>
                </div>
                <ul style={{ margin: '8px 0 0', paddingLeft: 18, fontSize: 12, color: 'var(--sc-muted)' }}>
                  {riskMap[detailField.id].reasons.map((r, i) => (
                    <li key={i}>{r}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        </div>
      )}

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title="Delete Field"
        message={`Delete "${deleteTarget?.name}"? Fields referenced by collection plans cannot be deleted.`}
        confirmLabel="Delete Field"
        danger
        onConfirm={confirmDelete}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  )
}
