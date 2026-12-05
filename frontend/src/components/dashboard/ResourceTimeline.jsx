export default function ResourceTimeline({ tasks = [], horizonHours = 24, fieldsById = {} }) {
  if (!tasks.length) {
    return (
      <div style={{ fontSize: 13, color: 'var(--sc-muted)', padding: '12px 0' }}>
        No scheduled tasks to display on the timeline.
      </div>
    )
  }

  const maxH = Math.max(
    horizonHours,
    ...tasks.map((t) => Math.ceil(Math.max(t.delivery_hour || 0, t.clearance_hour || 0)))
  )

  const pct = (h) => `${Math.min(100, Math.max(0, (Number(h) / maxH) * 100))}%`
  const widthPct = (s, e) => `${Math.max(1.5, ((Number(e) - Number(s)) / maxH) * 100)}%`

  return (
    <div className="sc-gantt">
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          fontSize: 11,
          color: 'var(--sc-muted)',
          paddingLeft: 192,
        }}
      >
        <span>0h</span>
        <span>{Math.round(maxH * 0.25)}h</span>
        <span>{Math.round(maxH * 0.5)}h</span>
        <span>{Math.round(maxH * 0.75)}h</span>
        <span>{maxH}h</span>
      </div>

      {tasks.map((task) => {
        const deadlineHour = fieldsById[task.field_id]?.deadline_hour
        return (
          <div key={task.id} style={{ display: 'flex', flexDirection: 'column', gap: 6, paddingBottom: 10, borderBottom: '1px solid #eef1ea' }}>
            <div className="sc-gantt-row">
              <div className="sc-gantt-label">
                {task.field_name}
                <div style={{ fontWeight: 400, color: 'var(--sc-muted)', fontSize: 11 }}>
                  {task.baler_name} · {Number(task.assigned_kg).toLocaleString()} kg
                </div>
              </div>
              <div className="sc-gantt-track" title={`Baling ${task.baling_start_hour.toFixed(2)}h – ${task.baling_end_hour.toFixed(2)}h`}>
                <div
                  className="sc-gantt-bar"
                  style={{
                    left: pct(task.baling_start_hour),
                    width: widthPct(task.baling_start_hour, task.baling_end_hour),
                    background: '#153a2c',
                  }}
                >
                  Bale {task.baling_start_hour.toFixed(1)}–{task.baling_end_hour.toFixed(1)}h
                </div>
                {deadlineHour != null && (
                  <div
                    className="sc-gantt-deadline"
                    style={{ left: pct(deadlineHour) }}
                    title={`Field deadline: Hour ${deadlineHour}`}
                  />
                )}
              </div>
            </div>

            {(task.trips || []).map((trip) => (
              <div key={trip.id} className="sc-gantt-row">
                <div className="sc-gantt-label" style={{ paddingLeft: 12, fontWeight: 500, color: 'var(--sc-muted)' }}>
                  Trip #{trip.trip_number}: {trip.truck_name}
                  <div style={{ fontSize: 11 }}>
                    {Number(trip.load_kg).toLocaleString()} kg → {trip.buyer_name}
                  </div>
                </div>
                <div className="sc-gantt-track" title={`Pickup ${trip.pickup_start_hour.toFixed(2)}h → Unload ${trip.unload_end_hour.toFixed(2)}h`}>
                  <div
                    className="sc-gantt-bar"
                    style={{
                      left: pct(trip.pickup_start_hour),
                      width: widthPct(trip.pickup_start_hour, trip.unload_end_hour),
                      background: '#71965d',
                    }}
                  >
                    Haul {trip.pickup_start_hour.toFixed(1)}–{trip.unload_end_hour.toFixed(1)}h
                  </div>
                  {deadlineHour != null && (
                    <div
                      className="sc-gantt-deadline"
                      style={{ left: pct(deadlineHour) }}
                      title={`Field deadline: Hour ${deadlineHour}`}
                    />
                  )}
                </div>
              </div>
            ))}
          </div>
        )
      })}

      <div style={{ display: 'flex', gap: 16, fontSize: 11, color: 'var(--sc-muted)', flexWrap: 'wrap' }}>
        <span><span style={{ display: 'inline-block', width: 10, height: 10, background: '#153a2c', marginRight: 5 }} />Baling interval</span>
        <span><span style={{ display: 'inline-block', width: 10, height: 10, background: '#71965d', marginRight: 5 }} />Truck loading, transport & unload</span>
        <span><span style={{ display: 'inline-block', width: 2, height: 10, background: '#b95b4e', marginRight: 5 }} />Field clearance deadline</span>
      </div>
    </div>
  )
}
