import { useMemo, useState } from 'react'
import {
  CircleMarker,
  MapContainer,
  Polyline,
  Popup,
  TileLayer,
  useMap,
} from 'react-leaflet'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'

const RISK_COLORS = {
  low: '#3f7d47',
  moderate: '#71965d',
  high: '#d19c4b',
  critical: '#b95b4e',
  infeasible: '#8b1e16',
}

function FitBoundsControl({ points }) {
  const map = useMap()
  const handleFit = () => {
    if (!points.length) return
    const bounds = L.latLngBounds(points)
    map.fitBounds(bounds, { padding: [36, 36], maxZoom: 13 })
  }
  return (
    <button
      type="button"
      className="sc-btn sc-btn-sm"
      onClick={handleFit}
      style={{ position: 'absolute', top: 10, right: 10, zIndex: 500 }}
    >
      Fit Bounds
    </button>
  )
}

export default function OperationsMap({
  fields = [],
  resources = [],
  buyers = [],
  hotspots = [],
  risksByFieldId = {},
  plan = null,
}) {
  const [layers, setLayers] = useState({
    fields: true,
    resources: true,
    buyers: true,
    hotspots: true,
    routes: true,
  })

  const fieldMap = useMemo(() => Object.fromEntries(fields.map((f) => [f.id, f])), [fields])
  const buyerMap = useMemo(() => Object.fromEntries(buyers.map((b) => [b.id, b])), [buyers])

  const allPoints = useMemo(() => {
    const pts = []
    if (layers.fields) fields.forEach((f) => pts.push([f.latitude, f.longitude]))
    if (layers.resources) resources.forEach((r) => pts.push([r.latitude, r.longitude]))
    if (layers.buyers) buyers.forEach((b) => pts.push([b.latitude, b.longitude]))
    if (layers.hotspots) hotspots.slice(0, 50).forEach((h) => pts.push([h.latitude, h.longitude]))
    return pts
  }, [fields, resources, buyers, hotspots, layers])

  const routeLines = useMemo(() => {
    if (!layers.routes || !plan?.tasks?.length) return []
    const lines = []
    for (const t of plan.tasks) {
      const f = fieldMap[t.field_id]
      const b = buyerMap[t.buyer_id]
      if (f && b) {
        lines.push({
          id: t.id,
          positions: [
            [f.latitude, f.longitude],
            [b.latitude, b.longitude],
          ],
          label: `${f.name} -> ${b.name} (${t.assigned_kg.toLocaleString()} kg)`,
        })
      }
    }
    return lines
  }, [layers.routes, plan, fieldMap, buyerMap])

  const toggle = (key) => setLayers((prev) => ({ ...prev, [key]: !prev[key] }))

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 12, alignItems: 'center', fontSize: 12 }}>
        <label style={{ display: 'flex', alignItems: 'center', gap: 5, cursor: 'pointer' }}>
          <input type="checkbox" checked={layers.fields} onChange={() => toggle('fields')} />
          <span style={{ color: '#3f7d47', fontWeight: 600 }}>● Fields ({fields.length})</span>
        </label>
        <label style={{ display: 'flex', alignItems: 'center', gap: 5, cursor: 'pointer' }}>
          <input type="checkbox" checked={layers.resources} onChange={() => toggle('resources')} />
          <span style={{ color: '#34607a', fontWeight: 600 }}>● Machinery ({resources.length})</span>
        </label>
        <label style={{ display: 'flex', alignItems: 'center', gap: 5, cursor: 'pointer' }}>
          <input type="checkbox" checked={layers.buyers} onChange={() => toggle('buyers')} />
          <span style={{ color: '#d19c4b', fontWeight: 600 }}>● Buyers ({buyers.length})</span>
        </label>
        <label style={{ display: 'flex', alignItems: 'center', gap: 5, cursor: 'pointer' }}>
          <input type="checkbox" checked={layers.hotspots} onChange={() => toggle('hotspots')} />
          <span style={{ color: '#b95b4e', fontWeight: 600 }}>● NASA FIRMS ({hotspots.length})</span>
        </label>
        <label style={{ display: 'flex', alignItems: 'center', gap: 5, cursor: 'pointer' }}>
          <input type="checkbox" checked={layers.routes} onChange={() => toggle('routes')} />
          <span style={{ color: '#153a2c', fontWeight: 600 }}>— Planned Routes</span>
        </label>
      </div>

      <div style={{ position: 'relative' }}>
        <MapContainer
          center={[30.285, 75.87]}
          zoom={11}
          scrollWheelZoom={false}
          className="sc-map-box"
        >
          <TileLayer
            attribution="&copy; OpenStreetMap contributors"
            url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
          />
          <FitBoundsControl points={allPoints} />

          {routeLines.map((line) => (
            <Polyline
              key={line.id}
              positions={line.positions}
              pathOptions={{ color: '#153a2c', weight: 2.5, dashArray: '6 5' }}
            >
              <Popup>{line.label}</Popup>
            </Polyline>
          ))}

          {layers.fields &&
            fields.map((f) => {
              const risk = risksByFieldId[f.id]
              const color = RISK_COLORS[risk?.risk_level] || '#71965d'
              return (
                <CircleMarker
                  key={f.id}
                  center={[f.latitude, f.longitude]}
                  radius={9}
                  pathOptions={{ color, fillColor: color, fillOpacity: 0.85 }}
                >
                  <Popup>
                    <strong>{f.name}</strong>
                    <br />
                    Crop: {f.crop_type} · Residue: {Number(f.residue_kg).toLocaleString()} kg
                    <br />
                    Deadline: Hour {f.deadline_hour} · Status: {f.status}
                    {risk && (
                      <>
                        <br />
                        Risk: <strong>{risk.risk_level.toUpperCase()}</strong> (slack:{' '}
                        {risk.deadline_slack_hours ?? 'N/A'}h)
                      </>
                    )}
                  </Popup>
                </CircleMarker>
              )
            })}

          {layers.resources &&
            resources.map((r) => (
              <CircleMarker
                key={r.id}
                center={[r.latitude, r.longitude]}
                radius={7}
                pathOptions={{
                  color: r.status === 'available' ? '#34607a' : '#8c8c8c',
                  fillColor: r.status === 'available' ? '#34607a' : '#8c8c8c',
                  fillOpacity: 0.85,
                }}
              >
                <Popup>
                  <strong>{r.name}</strong> ({r.resource_type})
                  <br />
                  Status: {r.status} · Operator: {r.operator_name}
                  <br />
                  Registered base coordinates (not live GPS)
                </Popup>
              </CircleMarker>
            ))}

          {layers.buyers &&
            buyers.map((b) => (
              <CircleMarker
                key={b.id}
                center={[b.latitude, b.longitude]}
                radius={8}
                pathOptions={{
                  color: '#d19c4b',
                  fillColor: '#d19c4b',
                  fillOpacity: 0.85,
                }}
              >
                <Popup>
                  <strong>{b.name}</strong> ({b.buyer_type})
                  <br />
                  Demand: {Number(b.demand_kg).toLocaleString()} kg · ₹{b.price_per_kg}/kg
                  <br />
                  Crops: {(b.accepted_crops || []).join(', ')}
                </Popup>
              </CircleMarker>
            ))}

          {layers.hotspots &&
            hotspots.map((hs, idx) => (
              <CircleMarker
                key={hs.id || `hs-${idx}`}
                center={[hs.latitude, hs.longitude]}
                radius={5}
                pathOptions={{
                  color: '#b95b4e',
                  fillColor: '#b95b4e',
                  fillOpacity: 0.85,
                }}
              >
                <Popup>
                  <strong>NASA FIRMS Thermal Observation</strong>
                  <br />
                  Source: {hs.source} · Confidence: {hs.confidence}
                  <br />
                  Detected: {new Date(hs.detected_at).toLocaleString()}
                  <br />
                  <em>Regional thermal anomaly — not field-level burning proof.</em>
                </Popup>
              </CircleMarker>
            ))}
        </MapContainer>
      </div>

      <div style={{ fontSize: 12, color: 'var(--sc-muted)' }}>
        Coordinates reflect registered field, base depot, and plant locations (not live vehicle GPS telemetry). Route lines depict planned field-to-buyer assignments.
      </div>
    </div>
  )
}
