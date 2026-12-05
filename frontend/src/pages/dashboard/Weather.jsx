import { useCallback, useEffect, useState } from 'react'
import { CloudRain, RefreshCw } from 'lucide-react'
import { api } from '../../services/api'
import { useDashboard } from '../../hooks/useDashboardContext'
import {
  EmptyState,
  ErrorState,
  LoadingState,
  ProviderStatus,
  StatusBadge,
} from '../../components/dashboard/StatusBadge'

export default function Weather() {
  const { refreshAll } = useDashboard()
  const [forecast, setForecast] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [lat, setLat] = useState('30.285')
  const [lon, setLon] = useState('75.870')
  const [horizon, setHorizon] = useState(24)

  const loadWeather = useCallback(async (force = false) => {
    setLoading(true)
    setError('')
    try {
      const data = await api.weatherForecast(Number(lat), Number(lon), Number(horizon), force)
      setForecast(data)
      if (force) refreshAll()
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [lat, lon, horizon, refreshAll])

  useEffect(() => {
    loadWeather(false)
  }, [loadWeather])

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
      <section className="sc-panel">
        <div className="sc-panel-header">
          <div>
            <h2 className="sc-panel-title">Open-Meteo Regional Weather Intelligence</h2>
            <p className="sc-panel-subtitle">
              Identifies precipitation and wind-speed disruption hours for collection scheduling
            </p>
          </div>
          {forecast && (
            <ProviderStatus
              provider={forecast.provider}
              status={forecast.source_status}
              timestamp={forecast.fetched_at}
            />
          )}
        </div>

        <div className="sc-form-grid">
          <div className="sc-field">
            <label htmlFor="w-lat">Latitude</label>
            <input id="w-lat" type="number" step="any" className="sc-input" value={lat} onChange={(e) => setLat(e.target.value)} />
          </div>
          <div className="sc-field">
            <label htmlFor="w-lon">Longitude</label>
            <input id="w-lon" type="number" step="any" className="sc-input" value={lon} onChange={(e) => setLon(e.target.value)} />
          </div>
          <div className="sc-field">
            <label htmlFor="w-hr">Forecast Horizon</label>
            <select id="w-hr" className="sc-select" value={horizon} onChange={(e) => setHorizon(Number(e.target.value))}>
              <option value={24}>24 hours</option>
              <option value={48}>48 hours</option>
              <option value={72}>72 hours</option>
            </select>
          </div>
          <div className="sc-field" style={{ justifyContent: 'flex-end', flexDirection: 'row', alignItems: 'flex-end', gap: 8 }}>
            <button type="button" className="sc-btn sc-btn-primary" onClick={() => loadWeather(true)} disabled={loading}>
              <RefreshCw size={14} /> {loading ? 'Fetching...' : 'Refresh Live Forecast'}
            </button>
          </div>
        </div>

        {error && <div style={{ marginTop: 12 }}><ErrorState message={error} onRetry={() => loadWeather(true)} /></div>}
      </section>

      {loading ? (
        <LoadingState />
      ) : forecast?.source_status === 'unavailable' ? (
        <div className="sc-alert sc-alert-danger">
          <div>
            <strong>Live Weather Unavailable:</strong> {forecast.error || 'Provider unreachable.'}
            <div style={{ marginTop: 4 }}>{forecast.disclaimer}</div>
          </div>
        </div>
      ) : !forecast?.hourly?.length ? (
        <EmptyState title="No hourly forecast returned" icon={CloudRain} />
      ) : (
        <>
          <div className={`sc-alert ${forecast.disruption_flags?.has_disruption ? 'sc-alert-warning' : 'sc-alert-success'}`}>
            <div>
              {forecast.disruption_flags?.has_disruption ? (
                <>
                  <strong>Weather Restriction Alert:</strong> Restricted operational hours detected at{' '}
                  {forecast.disruption_flags.restricted_hours.map((h) => `H${h}`).join(', ')}.
                </>
              ) : (
                <>
                  <strong>No Weather Threshold Violations:</strong> Precipitation and wind remain below operational restriction thresholds across the {horizon}h window.
                </>
              )}
            </div>
          </div>

          <section className="sc-panel">
            <h2 className="sc-panel-title" style={{ marginBottom: 12 }}>Hourly Forecast Matrix</h2>
            <div className="sc-table-wrap">
              <table className="sc-table">
                <thead>
                  <tr>
                    <th>Rel Hour</th>
                    <th>Timestamp (UTC)</th>
                    <th>Temp (°C)</th>
                    <th>Rain Prob (%)</th>
                    <th>Precip (mm)</th>
                    <th>Wind (km/h)</th>
                    <th>Scheduling Status</th>
                  </tr>
                </thead>
                <tbody>
                  {forecast.hourly.map((h) => {
                    const restricted = (forecast.disruption_flags?.restricted_hours || []).includes(h.relative_hour)
                    return (
                      <tr key={h.relative_hour}>
                        <td className="sc-num">H{h.relative_hour}</td>
                        <td>{h.timestamp}</td>
                        <td className="sc-num">{h.temperature_c ?? '—'}</td>
                        <td className="sc-num">{h.precipitation_probability ?? '—'}%</td>
                        <td className="sc-num">{h.precipitation_mm ?? '—'}</td>
                        <td className="sc-num">{h.wind_speed_kmph ?? '—'}</td>
                        <td>
                          <StatusBadge
                            status={restricted ? 'critical' : 'available'}
                            label={restricted ? 'Restricted' : 'Clear'}
                          />
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}
    </div>
  )
}
