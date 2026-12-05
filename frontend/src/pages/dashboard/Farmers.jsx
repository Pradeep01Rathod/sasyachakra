import { useCallback, useEffect, useState } from 'react'
import { Edit2, Eye, Plus, Search, Trash2, X } from 'lucide-react'
import { api } from '../../services/api'
import { useDashboard } from '../../hooks/useDashboardContext'
import {
  ConfirmDialog,
  EmptyState,
  ErrorState,
  LoadingState,
  StatusBadge,
} from '../../components/dashboard/StatusBadge'

const EMPTY_FORM = {
  name: '',
  phone: '',
  village: '',
  district: 'Sangrur',
  state: 'Punjab',
}

export default function Farmers() {
  const { refreshAll } = useDashboard()
  const [farmers, setFarmers] = useState([])
  const [search, setSearch] = useState('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [form, setForm] = useState(EMPTY_FORM)
  const [editingId, setEditingId] = useState(null)
  const [saving, setSaving] = useState(false)
  const [feedback, setFeedback] = useState('')
  const [deleteTarget, setDeleteTarget] = useState(null)
  const [drawerFarmer, setDrawerFarmer] = useState(null)
  const [farmerFields, setFarmerFields] = useState([])

  const loadFarmers = useCallback(async (q = '') => {
    setLoading(true)
    setError('')
    try {
      const list = await api.farmers(q)
      setFarmers(list)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadFarmers('')
  }, [loadFarmers])

  async function handleSubmit(e) {
    e.preventDefault()
    setSaving(true)
    setFeedback('')
    setError('')
    try {
      const payload = {
        name: form.name.trim(),
        phone: form.phone.trim() || null,
        village: form.village.trim(),
        district: form.district.trim(),
        state: form.state.trim(),
      }
      if (editingId) {
        await api.updateFarmer(editingId, payload)
        setFeedback('Farmer profile updated successfully.')
      } else {
        await api.createFarmer(payload)
        setFeedback('Farmer registered successfully.')
      }
      setForm(EMPTY_FORM)
      setEditingId(null)
      await loadFarmers(search)
      refreshAll()
    } catch (err) {
      setError(err.message)
    } finally {
      setSaving(false)
    }
  }

  async function openFieldsDrawer(farmer) {
    setDrawerFarmer(farmer)
    setFarmerFields([])
    try {
      const list = await api.farmerFields(farmer.id)
      setFarmerFields(list)
    } catch (err) {
      setError(err.message)
    }
  }

  async function confirmDelete() {
    if (!deleteTarget) return
    setError('')
    setFeedback('')
    try {
      await api.deleteFarmer(deleteTarget.id)
      setFeedback(`Deleted farmer "${deleteTarget.name}".`)
      setDeleteTarget(null)
      await loadFarmers(search)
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
            <h2 className="sc-panel-title">{editingId ? 'Edit Farmer Profile' : 'Register New Farmer'}</h2>
            <p className="sc-panel-subtitle">Stakeholder registry persisted in Supabase PostgreSQL</p>
          </div>
          {editingId && (
            <button
              type="button"
              className="sc-btn sc-btn-sm"
              onClick={() => {
                setEditingId(null)
                setForm(EMPTY_FORM)
              }}
            >
              Cancel Edit
            </button>
          )}
        </div>

        <form onSubmit={handleSubmit} className="sc-form-grid">
          <div className="sc-field">
            <label htmlFor="farmer-name">Full Name</label>
            <input
              id="farmer-name"
              className="sc-input"
              required
              minLength={2}
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
              placeholder="e.g. Gurpreet Singh"
            />
          </div>
          <div className="sc-field">
            <label htmlFor="farmer-phone">Phone (optional)</label>
            <input
              id="farmer-phone"
              className="sc-input"
              value={form.phone}
              onChange={(e) => setForm({ ...form, phone: e.target.value })}
              placeholder="e.g. +91-98XXXXXXXX"
            />
          </div>
          <div className="sc-field">
            <label htmlFor="farmer-village">Village</label>
            <input
              id="farmer-village"
              className="sc-input"
              required
              value={form.village}
              onChange={(e) => setForm({ ...form, village: e.target.value })}
              placeholder="Village"
            />
          </div>
          <div className="sc-field">
            <label htmlFor="farmer-district">District</label>
            <input
              id="farmer-district"
              className="sc-input"
              required
              value={form.district}
              onChange={(e) => setForm({ ...form, district: e.target.value })}
              placeholder="District"
            />
          </div>
          <div className="sc-field">
            <label htmlFor="farmer-state">State</label>
            <input
              id="farmer-state"
              className="sc-input"
              required
              value={form.state}
              onChange={(e) => setForm({ ...form, state: e.target.value })}
              placeholder="State"
            />
          </div>
          <div className="sc-field" style={{ justifyContent: 'flex-end' }}>
            <button type="submit" className="sc-btn sc-btn-primary" disabled={saving}>
              <Plus size={15} />
              {saving ? 'Saving...' : editingId ? 'Save Changes' : 'Register Farmer'}
            </button>
          </div>
        </form>
        {feedback && <div className="sc-alert sc-alert-success" style={{ marginTop: 12 }}>{feedback}</div>}
        {error && <div style={{ marginTop: 12 }}><ErrorState message={error} onRetry={() => loadFarmers(search)} /></div>}
      </section>

      <section className="sc-panel">
        <div className="sc-panel-header">
          <div>
            <h2 className="sc-panel-title">Registered Farmers ({farmers.length})</h2>
            <p className="sc-panel-subtitle">Search by name, village, or district</p>
          </div>
          <form
            onSubmit={(e) => {
              e.preventDefault()
              loadFarmers(search)
            }}
            style={{ display: 'flex', gap: 8 }}
          >
            <input
              className="sc-input"
              style={{ width: 220 }}
              placeholder="Search farmers..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
            <button type="submit" className="sc-btn sc-btn-sm">
              <Search size={14} /> Search
            </button>
          </form>
        </div>

        {loading ? (
          <LoadingState />
        ) : farmers.length === 0 ? (
          <EmptyState title="No farmers match your search" description="Register a new farmer above or clear the search query." />
        ) : (
          <div className="sc-table-wrap">
            <table className="sc-table">
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Village</th>
                  <th>District</th>
                  <th>State</th>
                  <th>Phone</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {farmers.map((f) => (
                  <tr key={f.id}>
                    <td><strong>{f.name}</strong></td>
                    <td>{f.village}</td>
                    <td>{f.district}</td>
                    <td>{f.state}</td>
                    <td style={{ color: 'var(--sc-muted)' }}>{f.phone ? 'On file (masked)' : '—'}</td>
                    <td>
                      <div style={{ display: 'flex', gap: 6 }}>
                        <button type="button" className="sc-btn sc-btn-sm" onClick={() => openFieldsDrawer(f)}>
                          <Eye size={13} /> Fields
                        </button>
                        <button
                          type="button"
                          className="sc-btn sc-btn-sm"
                          onClick={() => {
                            setEditingId(f.id)
                            setForm({
                              name: f.name,
                              phone: f.phone || '',
                              village: f.village,
                              district: f.district,
                              state: f.state,
                            })
                          }}
                        >
                          <Edit2 size={13} /> Edit
                        </button>
                        <button
                          type="button"
                          className="sc-btn sc-btn-sm"
                          style={{ color: 'var(--sc-red)' }}
                          onClick={() => setDeleteTarget(f)}
                        >
                          <Trash2 size={13} />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {drawerFarmer && (
        <div className="sc-backdrop" role="dialog" aria-modal="true" aria-label="Farmer Fields">
          <div className="sc-drawer">
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <h3 style={{ margin: 0 }}>{drawerFarmer.name} — Fields</h3>
              <button type="button" className="sc-btn sc-btn-sm" onClick={() => setDrawerFarmer(null)}>
                <X size={16} />
              </button>
            </div>
            <div style={{ fontSize: 13, color: 'var(--sc-muted)' }}>
              {drawerFarmer.village}, {drawerFarmer.district}, {drawerFarmer.state}
            </div>
            {farmerFields.length === 0 ? (
              <EmptyState title="No fields registered for this farmer" />
            ) : (
              farmerFields.map((fld) => (
                <div key={fld.id} className="sc-panel" style={{ padding: 14 }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <strong>{fld.name}</strong>
                    <StatusBadge status={fld.status} />
                  </div>
                  <div style={{ fontSize: 12, color: 'var(--sc-muted)', marginTop: 6 }}>
                    Crop: {fld.crop_type} · Residue: {Number(fld.residue_kg).toLocaleString()} kg · Deadline: Hour {fld.deadline_hour}
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      )}

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title="Delete Farmer Record"
        message={`Delete "${deleteTarget?.name}"? Farmers with registered agricultural fields cannot be deleted.`}
        confirmLabel="Delete Farmer"
        danger
        onConfirm={confirmDelete}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  )
}
