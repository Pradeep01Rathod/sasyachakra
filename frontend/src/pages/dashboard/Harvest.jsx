import { useCallback, useEffect, useState } from 'react'
import { Activity, CheckCircle2 } from 'lucide-react'
import { api } from '../../services/api'
import { useDashboard } from '../../hooks/useDashboardContext'
import {
  EmptyState,
  ErrorState,
  LoadingState,
  StatusBadge,
} from '../../components/dashboard/StatusBadge'

export default function Harvest() {
  const { refreshAll } = useDashboard()
  const [fields, setFields] = useState([])
  const [estimatesData, setEstimatesData] = useState(null)
  const [fieldId, setFieldId] = useState('')
  const [sourceType, setSourceType] = useState('manual_confirmed')
  const [confirmedKg, setConfirmedKg] = useState('7500')
  const [ndviPre, setNdviPre] = useState('0.72')
  const [ndviPost, setNdviPost] = useState('0.28')
  const [cloudCover, setCloudCover] = useState('8')
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [feedback, setFeedback] = useState('')

  const loadData = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const [fldList, estData] = await Promise.all([api.fields(), api.harvestEstimates()])
      setFields(fldList)
      setEstimatesData(estData)
      if (fldList[0] && !fieldId) {
        setFieldId(fldList[0].id)
        setConfirmedKg(String(fldList[0].residue_kg))
      }
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [fieldId])

  useEffect(() => {
    loadData()
  }, [loadData])

  async function handleSubmit(e) {
    e.preventDefault()
    setSaving(true)
    setError('')
    setFeedback('')
    try {
      const payload = {
        field_id: fieldId,
        source_type: sourceType,
        confirmed_residue_kg: sourceType === 'manual_confirmed' ? Number(confirmedKg) : null,
        ndvi_pre_harvest: sourceType !== 'manual_confirmed' ? Number(ndviPre) : null,
        ndvi_post_harvest: sourceType !== 'manual_confirmed' ? Number(ndviPost) : null,
        cloud_cover_pct: sourceType !== 'manual_confirmed' ? Number(cloudCover) : null,
      }
      const res = await api.harvestEstimate(payload)
      setFeedback(`${res.distinction} (${Number(res.estimate.estimated_residue_kg).toLocaleString()} kg).`)
      await loadData()
      refreshAll()
    } catch (err) {
      setError(err.message)
    } finally {
      setSaving(false)
    }
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
      <div className="sc-alert sc-alert-warning">
        <div>
          <strong>Sentinel-2 Live Imagery Status:</strong>{' '}
          {estimatesData?.sentinel2_live_status === 'configured'
            ? 'Credentials configured — validated NDVI observations accepted.'
            : 'Live Sentinel-2 L2A imagery acquisition is unavailable (provider credentials not configured). Use Farmer Confirmation or Synthetic Test Fixtures below; fabricated NDVI values are never generated.'}
        </div>
      </div>

      <section className="sc-panel">
        <div className="sc-panel-header">
          <div>
            <h2 className="sc-panel-title">Harvest Confirmation & Agronomic Residue Estimation</h2>
            <p className="sc-panel-subtitle">Distinguishes preliminary crop-parameter estimates from farmer-confirmed quantities</p>
          </div>
          <StatusBadge
            status={estimatesData?.sentinel2_live_status === 'configured' ? 'live' : 'unavailable'}
            label={estimatesData?.sentinel2_live_status === 'configured' ? 'Sentinel-2 Configured' : 'Sentinel-2 Live Unavailable'}
          />
        </div>

        <form onSubmit={handleSubmit} className="sc-form-grid">
          <div className="sc-field">
            <label htmlFor="h-fld">Agricultural Field</label>
            <select
              id="h-fld"
              className="sc-select"
              required
              value={fieldId}
              onChange={(e) => {
                setFieldId(e.target.value)
                const f = fields.find((x) => x.id === e.target.value)
                if (f) setConfirmedKg(String(f.residue_kg))
              }}
            >
              {fields.map((f) => (
                <option key={f.id} value={f.id}>{f.name} ({f.crop_type}, {f.area_hectares} ha)</option>
              ))}
            </select>
          </div>

          <div className="sc-field">
            <label htmlFor="h-src">Source Type</label>
            <select id="h-src" className="sc-select" value={sourceType} onChange={(e) => setSourceType(e.target.value)}>
              <option value="manual_confirmed">Farmer Manual Confirmation</option>
              <option value="synthetic_fixture">Synthetic NDVI Fixture (Test)</option>
              <option value="sentinel2_l2a">Sentinel-2 L2A (Requires Validated NDVI)</option>
            </select>
          </div>

          {sourceType === 'manual_confirmed' ? (
            <div className="sc-field">
              <label htmlFor="h-kg">Confirmed Residue (kg)</label>
              <input id="h-kg" type="number" min="1" className="sc-input" required value={confirmedKg} onChange={(e) => setConfirmedKg(e.target.value)} />
            </div>
          ) : (
            <>
              <div className="sc-field">
                <label htmlFor="h-pre">Pre-Harvest NDVI</label>
                <input id="h-pre" type="number" step="0.01" min="-1" max="1" className="sc-input" value={ndviPre} onChange={(e) => setNdviPre(e.target.value)} />
              </div>
              <div className="sc-field">
                <label htmlFor="h-post">Post-Harvest NDVI</label>
                <input id="h-post" type="number" step="0.01" min="-1" max="1" className="sc-input" value={ndviPost} onChange={(e) => setNdviPost(e.target.value)} />
              </div>
              <div className="sc-field">
                <label htmlFor="h-cloud">Cloud Cover (%)</label>
                <input id="h-cloud" type="number" step="1" min="0" max="100" className="sc-input" value={cloudCover} onChange={(e) => setCloudCover(e.target.value)} />
              </div>
            </>
          )}

          <div className="sc-field" style={{ justifyContent: 'flex-end' }}>
            <button type="submit" className="sc-btn sc-btn-primary" disabled={saving || !fieldId}>
              <CheckCircle2 size={14} /> {saving ? 'Recording...' : 'Submit Estimate'}
            </button>
          </div>
        </form>

        {feedback && <div className="sc-alert sc-alert-success" style={{ marginTop: 12 }}>{feedback}</div>}
        {error && <div style={{ marginTop: 12 }}><ErrorState message={error} onRetry={loadData} /></div>}
      </section>

      <section className="sc-panel">
        <h2 className="sc-panel-title" style={{ marginBottom: 12 }}>Recorded Estimates ({estimatesData?.estimates?.length || 0})</h2>
        {loading ? (
          <LoadingState />
        ) : !estimatesData?.estimates?.length ? (
          <EmptyState title="No harvest estimates recorded yet" icon={Activity} />
        ) : (
          <div className="sc-table-wrap">
            <table className="sc-table">
              <thead>
                <tr>
                  <th>Recorded</th>
                  <th>Crop</th>
                  <th>Source Type</th>
                  <th>NDVI Δ</th>
                  <th>Estimated (kg)</th>
                  <th>Confirmed (kg)</th>
                  <th>Confidence</th>
                  <th>Verified</th>
                </tr>
              </thead>
              <tbody>
                {estimatesData.estimates.map((e) => (
                  <tr key={e.id}>
                    <td>{new Date(e.created_at).toLocaleString()}</td>
                    <td style={{ textTransform: 'capitalize' }}>{e.crop_type}</td>
                    <td>{e.source_type}</td>
                    <td className="sc-num">{e.ndvi_delta ?? '—'}</td>
                    <td className="sc-num">{Number(e.estimated_residue_kg).toLocaleString()}</td>
                    <td className="sc-num">{e.confirmed_residue_kg ? Number(e.confirmed_residue_kg).toLocaleString() : '—'}</td>
                    <td><StatusBadge status={e.verified ? 'completed' : 'draft'} label={e.confidence} /></td>
                    <td>{e.verified ? 'Farmer Confirmed' : 'Preliminary'}</td>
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
