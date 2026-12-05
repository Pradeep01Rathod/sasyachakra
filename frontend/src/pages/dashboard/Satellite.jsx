import { useCallback, useEffect, useState } from 'react'
import { RefreshCw, Satellite as SatIcon } from 'lucide-react'
import { CircleMarker, MapContainer, Popup, TileLayer } from 'react-leaflet'
import 'leaflet/dist/leaflet.css'
import { api } from '../../services/api'
import { useDashboard } from '../../hooks/useDashboardContext'
import {
  EmptyState,
  ErrorState,
  LoadingState,
  ProviderStatus,
  StatCard,
  StatusBadge,
} from '../../components/dashboard/StatusBadge'

export default function Satellite() {
  const { refreshAll } = useDashboard()
  const [source, setSource] = useState('VIIRS_NOAA20_NRT')
  const [days, setDays] = useState(3)
  const [confidence, setConfidence] = useState('')
  const [liveData, setLiveData] = useState(null)
  const [storedHotspots, setStoredHotspots] = useState([])
  const [summary, setSummary] = useState(null)
  const [syncRuns, setSyncRuns] = useState([])
  const [loading, setLoading] = useState(true)
  const [syncing, setSyncing] = useState(false)
  const [fetchingLive, setFetchingLive] = useState(false)
  const [error, setError] = useState('')
  const [feedback, setFeedback] = useState('')

  const loadStored = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const [hs, sum, runs] = await Promise.all([
        api.satelliteHotspots(250),
        api.satelliteSummary(),
        api.satelliteSyncRuns(),
      ])
      setStoredHotspots(hs)
      setSummary(sum)
      setSyncRuns(runs)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadStored()
  }, [loadStored])

  async function handleFetchLive() {
    setFetchingLive(true)
    setError('')
    setFeedback('')
    try {
      const res = await api.satelliteLive(days, source, confidence)
      setLiveData(res)
      setFeedback(
        res.total_hotspots === 0
          ? `NASA FIRMS responded successfully with 0 thermal anomalies in the bounding box over the last ${days} day(s).`
          : `Retrieved ${res.total_hotspots} live observation(s) from NASA FIRMS (${res.source}).`
      )
    } catch (err) {
      setError(err.message)
    } finally {
      setFetchingLive(false)
    }
  }

  async function handleSync() {
    setSyncing(true)
    setError('')
    setFeedback('')
    try {
      const res = await api.satelliteSync(days, source)
      setFeedback(
        `${res.message} — Received ${res.received_hotspots}, inserted ${res.new_hotspots} new (${res.duplicate_hotspots} duplicates skipped).`
      )
      await loadStored()
      refreshAll()
    } catch (err) {
      setError(err.message)
    } finally {
      setSyncing(false)
    }
  }

  const mapHotspots = liveData?.hotspots || storedHotspots
  const filteredHotspots = confidence
    ? mapHotspots.filter((h) => h.confidence === confidence)
    : mapHotspots

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
      <div className="sc-alert sc-alert-info">
        <div>
          <strong>Scientific & Operational Context:</strong> NASA FIRMS provides observed thermal anomalies. They do <strong>not</strong> prove that an individual field is burning and are <strong>never</strong> predictions of future crop residue burning.
        </div>
      </div>

      <section className="sc-panel">
        <div className="sc-panel-header">
          <div>
            <h2 className="sc-panel-title">NASA FIRMS Live Query & Database Sync</h2>
            <p className="sc-panel-subtitle">Distinguishes successful zero-hotspot responses from external API errors</p>
          </div>
          {summary?.latest_sync && (
            <ProviderStatus
              provider="NASA FIRMS"
              status={summary.latest_sync.status}
              timestamp={summary.latest_sync.synced_at}
              note={`${summary.latest_sync.received_count} received`}
            />
          )}
        </div>

        <div className="sc-form-grid">
          <div className="sc-field">
            <label htmlFor="sat-src">Satellite Instrument</label>
            <select id="sat-src" className="sc-select" value={source} onChange={(e) => setSource(e.target.value)}>
              <option value="VIIRS_NOAA20_NRT">NOAA-20 VIIRS NRT</option>
              <option value="VIIRS_NOAA21_NRT">NOAA-21 VIIRS NRT</option>
            </select>
          </div>
          <div className="sc-field">
            <label htmlFor="sat-days">Lookback Days (1-5)</label>
            <select id="sat-days" className="sc-select" value={days} onChange={(e) => setDays(Number(e.target.value))}>
              {[1, 2, 3, 4, 5].map((d) => <option key={d} value={d}>{d} day(s)</option>)}
            </select>
          </div>
          <div className="sc-field">
            <label htmlFor="sat-conf">Confidence Filter</label>
            <select id="sat-conf" className="sc-select" value={confidence} onChange={(e) => setConfidence(e.target.value)}>
              <option value="">All confidence levels</option>
              <option value="high">High</option>
              <option value="nominal">Nominal</option>
              <option value="low">Low</option>
            </select>
          </div>
          <div className="sc-field" style={{ justifyContent: 'flex-end', flexDirection: 'row', alignItems: 'flex-end', gap: 8 }}>
            <button type="button" className="sc-btn" onClick={handleFetchLive} disabled={fetchingLive}>
              <SatIcon size={14} /> {fetchingLive ? 'Fetching...' : 'Fetch Live'}
            </button>
            <button type="button" className="sc-btn sc-btn-primary" onClick={handleSync} disabled={syncing}>
              <RefreshCw size={14} /> {syncing ? 'Syncing...' : 'Sync to Supabase'}
            </button>
          </div>
        </div>

        {feedback && <div className="sc-alert sc-alert-success" style={{ marginTop: 12 }}>{feedback}</div>}
        {error && <div style={{ marginTop: 12 }}><ErrorState message={error} onRetry={loadStored} /></div>}
      </section>

      <div className="sc-stats-grid">
        <StatCard label="Stored Observations" value={summary?.total_hotspots} />
        <StatCard label="High Confidence" value={summary?.high_confidence} />
        <StatCard label="Nominal Confidence" value={summary?.nominal_confidence} />
        <StatCard label="Low Confidence" value={summary?.low_confidence} />
      </div>

      <section className="sc-panel">
        <h2 className="sc-panel-title" style={{ marginBottom: 12 }}>
          Thermal Anomaly Map ({filteredHotspots.length} shown {liveData ? '— Live Query' : '— Stored'})
        </h2>
        <MapContainer center={[30.3, 75.87]} zoom={9} scrollWheelZoom={false} className="sc-map-box">
          <TileLayer
            attribution="&copy; OpenStreetMap contributors"
            url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
          />
          {filteredHotspots.map((hs, idx) => (
            <CircleMarker
              key={hs.id || idx}
              center={[hs.latitude, hs.longitude]}
              radius={6}
              pathOptions={{ color: '#b95b4e', fillColor: '#b95b4e', fillOpacity: 0.85 }}
            >
              <Popup>
                <strong>{hs.source}</strong> · Confidence: {hs.confidence}
                <br />
                FRP: {hs.frp_mw ?? 'N/A'} MW · {new Date(hs.detected_at).toLocaleString()}
              </Popup>
            </CircleMarker>
          ))}
        </MapContainer>
      </section>

      <section className="sc-panel">
        <h2 className="sc-panel-title" style={{ marginBottom: 10 }}>Synchronization History</h2>
        {loading ? (
          <LoadingState />
        ) : syncRuns.length === 0 ? (
          <EmptyState title="No sync runs recorded yet" />
        ) : (
          <div className="sc-table-wrap">
            <table className="sc-table">
              <thead>
                <tr>
                  <th>Synced At</th>
                  <th>Source</th>
                  <th>Days</th>
                  <th>Status</th>
                  <th>Received</th>
                  <th>New Stored</th>
                  <th>Error</th>
                </tr>
              </thead>
              <tbody>
                {syncRuns.map((r) => (
                  <tr key={r.id}>
                    <td>{new Date(r.synced_at).toLocaleString()}</td>
                    <td>{r.source}</td>
                    <td>{r.days}</td>
                    <td><StatusBadge status={r.status} /></td>
                    <td className="sc-num">{r.received_count}</td>
                    <td className="sc-num">{r.inserted_count}</td>
                    <td style={{ color: 'var(--sc-red)' }}>{r.error_message || '—'}</td>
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
