import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, Edit2, Factory, Plus, Trash2 } from 'lucide-react'
import { api } from '../../services/api'
import { useDashboard } from '../../hooks/useDashboardContext'
import {
  ConfirmDialog,
  EmptyState,
  ErrorState,
  LoadingState,
  StatusBadge,
} from '../../components/dashboard/StatusBadge'

const EMPTY_BUYER = {
  name: '',
  buyer_type: 'bioenergy',
  contact_person: '',
  phone: '',
  latitude: '30.335',
  longitude: '75.910',
  accepted_crops: 'paddy, wheat',
  demand_kg: '12000',
  intake_kg_per_hour: '4000',
  price_per_kg: '2.9',
  available_from_hour: '0',
  available_until_hour: '24',
}

export default function Buyers() {
  const { refreshAll } = useDashboard()
  const [buyers, setBuyers] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [feedback, setFeedback] = useState('')
  const [rescueNotice, setRescueNotice] = useState(null)
  const [form, setForm] = useState(EMPTY_BUYER)
  const [editingId, setEditingId] = useState(null)
  const [saving, setSaving] = useState(false)
  const [deleteTarget, setDeleteTarget] = useState(null)

  const loadBuyers = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      setBuyers(await api.buyers())
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadBuyers()
  }, [loadBuyers])

  async function handleSubmit(e) {
    e.preventDefault()
    setSaving(true)
    setError('')
    setFeedback('')
    const crops = form.accepted_crops
      .split(',')
      .map((s) => s.trim().toLowerCase())
      .filter(Boolean)

    const payload = {
      name: form.name.trim(),
      buyer_type: form.buyer_type,
      contact_person: form.contact_person.trim() || null,
      phone: form.phone.trim() || null,
      latitude: Number(form.latitude),
      longitude: Number(form.longitude),
      accepted_crops: crops,
      demand_kg: Number(form.demand_kg),
      intake_kg_per_hour: Number(form.intake_kg_per_hour),
      price_per_kg: Number(form.price_per_kg),
      available_from_hour: Number(form.available_from_hour),
      available_until_hour: Number(form.available_until_hour),
      status: 'active',
    }
    try {
      if (editingId) {
        await api.updateBuyer(editingId, payload)
        setFeedback('Buyer updated.')
      } else {
        await api.createBuyer(payload)
        setFeedback('Biomass buyer registered.')
      }
      setEditingId(null)
      setForm(EMPTY_BUYER)
      await loadBuyers()
      refreshAll()
    } catch (err) {
      setError(err.message)
    } finally {
      setSaving(false)
    }
  }

  async function toggleStatus(buyer, nextStatus) {
    setError('')
    setFeedback('')
    setRescueNotice(null)
    try {
      const res = await api.updateBuyerStatus(buyer.id, nextStatus, true)
      if (res.active_plan_affected && res.rescue_revision_id) {
        setRescueNotice({
          buyerName: buyer.name,
          status: res.rescue_status,
          revisionId: res.rescue_revision_id,
        })
      } else {
        setFeedback(`${buyer.name} status updated to ${nextStatus}.`)
      }
      await loadBuyers()
      refreshAll()
    } catch (err) {
      setError(err.message)
    }
  }

  async function confirmDelete() {
    if (!deleteTarget) return
    try {
      await api.deleteBuyer(deleteTarget.id)
      setFeedback(`Deleted buyer "${deleteTarget.name}".`)
      setDeleteTarget(null)
      await loadBuyers()
      refreshAll()
    } catch (err) {
      setDeleteTarget(null)
      setError(err.message)
    }
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
      {rescueNotice && (
        <div className="sc-alert sc-alert-warning">
          <div>
            <strong>Buyer Cancellation Triggered Automatic Rescue ({rescueNotice.buyerName})</strong>
            <div style={{ marginTop: 2 }}>
              Outcome: <strong>{rescueNotice.status}</strong> (Revision {rescueNotice.revisionId.slice(0, 8)}).
            </div>
          </div>
          <Link to="/dashboard/rescue" className="sc-btn sc-btn-sm">
            View Rescue <ArrowRight size={13} />
          </Link>
        </div>
      )}

      <section className="sc-panel">
        <div className="sc-panel-header">
          <div>
            <h2 className="sc-panel-title">{editingId ? 'Edit Biomass Buyer' : 'Register Biomass Buyer'}</h2>
            <p className="sc-panel-subtitle">Specify accepted residue crops, intake limits, pricing, and operating hours</p>
          </div>
          {editingId && (
            <button type="button" className="sc-btn sc-btn-sm" onClick={() => { setEditingId(null); setForm(EMPTY_BUYER) }}>
              Cancel Edit
            </button>
          )}
        </div>

        <form onSubmit={handleSubmit} className="sc-form-grid">
          <div className="sc-field">
            <label htmlFor="b-name">Plant / Unit Name</label>
            <input id="b-name" className="sc-input" required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="e.g. Malwa Bioenergy" />
          </div>
          <div className="sc-field">
            <label htmlFor="b-type">Industry Type</label>
            <select id="b-type" className="sc-select" value={form.buyer_type} onChange={(e) => setForm({ ...form, buyer_type: e.target.value })}>
              <option value="bioenergy">Biomass Power Plant</option>
              <option value="pellet">Pellet Manufacturing Unit</option>
              <option value="paper">Paper Industry</option>
              <option value="biogas">Bio-CNG / Biogas Facility</option>
            </select>
          </div>
          <div className="sc-field">
            <label htmlFor="b-crops">Accepted Crops (comma-sep)</label>
            <input id="b-crops" className="sc-input" required value={form.accepted_crops} onChange={(e) => setForm({ ...form, accepted_crops: e.target.value })} placeholder="paddy, wheat" />
          </div>
          <div className="sc-field">
            <label htmlFor="b-demand">Total Demand (kg)</label>
            <input id="b-demand" type="number" min="1" className="sc-input" required value={form.demand_kg} onChange={(e) => setForm({ ...form, demand_kg: e.target.value })} />
          </div>
          <div className="sc-field">
            <label htmlFor="b-intake">Intake Rate (kg/hr)</label>
            <input id="b-intake" type="number" min="1" className="sc-input" required value={form.intake_kg_per_hour} onChange={(e) => setForm({ ...form, intake_kg_per_hour: e.target.value })} />
          </div>
          <div className="sc-field">
            <label htmlFor="b-price">Purchase Price (₹/kg)</label>
            <input id="b-price" type="number" step="0.1" min="0" className="sc-input" required value={form.price_per_kg} onChange={(e) => setForm({ ...form, price_per_kg: e.target.value })} />
          </div>
          <div className="sc-field">
            <label htmlFor="b-lat">Latitude</label>
            <input id="b-lat" type="number" step="any" className="sc-input" required value={form.latitude} onChange={(e) => setForm({ ...form, latitude: e.target.value })} />
          </div>
          <div className="sc-field">
            <label htmlFor="b-lon">Longitude</label>
            <input id="b-lon" type="number" step="any" className="sc-input" required value={form.longitude} onChange={(e) => setForm({ ...form, longitude: e.target.value })} />
          </div>
          <div className="sc-field">
            <label htmlFor="b-from">Open From (h)</label>
            <input id="b-from" type="number" min="0" className="sc-input" required value={form.available_from_hour} onChange={(e) => setForm({ ...form, available_from_hour: e.target.value })} />
          </div>
          <div className="sc-field">
            <label htmlFor="b-until">Open Until (h)</label>
            <input id="b-until" type="number" min="1" className="sc-input" required value={form.available_until_hour} onChange={(e) => setForm({ ...form, available_until_hour: e.target.value })} />
          </div>
          <div className="sc-field" style={{ justifyContent: 'flex-end' }}>
            <button type="submit" className="sc-btn sc-btn-primary" disabled={saving}>
              <Plus size={15} /> {saving ? 'Saving...' : editingId ? 'Update Buyer' : 'Register Buyer'}
            </button>
          </div>
        </form>
        {feedback && <div className="sc-alert sc-alert-success" style={{ marginTop: 12 }}>{feedback}</div>}
        {error && <div style={{ marginTop: 12 }}><ErrorState message={error} onRetry={loadBuyers} /></div>}
      </section>

      <section className="sc-panel">
        <div className="sc-panel-header">
          <div>
            <h2 className="sc-panel-title">Registered Biomass Buyers ({buyers.length})</h2>
          </div>
        </div>
        {loading ? (
          <LoadingState />
        ) : buyers.length === 0 ? (
          <EmptyState title="No biomass buyers registered" />
        ) : (
          <div className="sc-grid-2">
            {buyers.map((b) => (
              <article key={b.id} className="sc-panel" style={{ padding: 16 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                    <Factory size={22} />
                    <div>
                      <strong>{b.name}</strong>
                      <div style={{ fontSize: 12, color: 'var(--sc-muted)', textTransform: 'capitalize' }}>{b.buyer_type}</div>
                    </div>
                  </div>
                  <StatusBadge status={b.status} />
                </div>
                <div style={{ marginTop: 12, fontSize: 13, display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 6 }}>
                  <div>Demand: <strong>{Number(b.demand_kg).toLocaleString()} kg</strong></div>
                  <div>Intake: <strong>{Number(b.intake_kg_per_hour).toLocaleString()} kg/hr</strong></div>
                  <div>Price: <strong>₹{b.price_per_kg}/kg</strong></div>
                  <div>Window: <strong>H{b.available_from_hour}–H{b.available_until_hour}</strong></div>
                </div>
                <div style={{ marginTop: 8, fontSize: 12, color: 'var(--sc-muted)' }}>
                  Accepted crops: <strong>{(b.accepted_crops || []).join(', ')}</strong>
                </div>
                <div style={{ marginTop: 14, display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <select
                    aria-label={`Status of ${b.name}`}
                    className="sc-select"
                    style={{ width: 150 }}
                    value={b.status}
                    onChange={(e) => toggleStatus(b, e.target.value)}
                  >
                    <option value="active">Active</option>
                    <option value="inactive">Inactive</option>
                  </select>
                  <div style={{ display: 'flex', gap: 6 }}>
                    <button
                      type="button"
                      className="sc-btn sc-btn-sm"
                      onClick={() => {
                        setEditingId(b.id)
                        setForm({
                          name: b.name,
                          buyer_type: b.buyer_type,
                          contact_person: b.contact_person || '',
                          phone: b.phone || '',
                          latitude: String(b.latitude),
                          longitude: String(b.longitude),
                          accepted_crops: (b.accepted_crops || []).join(', '),
                          demand_kg: String(b.demand_kg),
                          intake_kg_per_hour: String(b.intake_kg_per_hour),
                          price_per_kg: String(b.price_per_kg),
                          available_from_hour: String(b.available_from_hour),
                          available_until_hour: String(b.available_until_hour),
                        })
                      }}
                    >
                      <Edit2 size={13} /> Edit
                    </button>
                    <button
                      type="button"
                      className="sc-btn sc-btn-sm"
                      style={{ color: 'var(--sc-red)' }}
                      onClick={() => setDeleteTarget(b)}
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
        title="Delete Buyer"
        message={`Delete "${deleteTarget?.name}"? Buyers referenced by active plans cannot be deleted.`}
        confirmLabel="Delete"
        danger
        onConfirm={confirmDelete}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  )
}
