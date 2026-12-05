
import { useEffect, useState } from 'react'

import {
  ArrowUpRight,
  ArrowDown,
  Menu,
  X,
  Sprout,
  Wheat,
  Tractor,
  Truck,
  Factory,
  Satellite,
  ShieldCheck,
  RefreshCw,
} from 'lucide-react'

import {
  MapContainer,
  TileLayer,
  CircleMarker,
  Popup,
} from 'react-leaflet'

import { api } from './services/api'

import 'leaflet/dist/leaflet.css'
import './index.css'


// ==========================================
// NUMBER FORMATTING
// ==========================================

const number = (value) =>
  Number(value).toLocaleString('en-IN')


// ==========================================
// BIOMASS HERO ILLUSTRATION
// ==========================================

function BiomassObject() {
  return (
    <svg
      className="biomass-object"
      viewBox="0 0 440 440"
      role="img"
      aria-label="Agricultural straw bale"
    >
      <defs>
        <linearGradient id="straw" x2="1" y2="1">
          <stop stopColor="#e3c98a" />
          <stop offset=".5" stopColor="#b79a57" />
          <stop offset="1" stopColor="#6d5429" />
        </linearGradient>

        <pattern
          id="fibres"
          width="21"
          height="18"
          patternUnits="userSpaceOnUse"
        >
          <path
            d="M0 4L21 9 M0 12L19 17 M4 0L21 4"
            stroke="#fff0b0"
            strokeWidth="1"
            opacity=".45"
          />

          <path
            d="M2 6L18 2 M0 16L21 11"
            stroke="#56401d"
            opacity=".5"
          />
        </pattern>
      </defs>

      <g transform="rotate(-18 220 220)">
        <path
          d="M108 106 L294 91 Q354 92 358 151
             L358 282 Q356 327 301 343
             L126 352 Z"
          fill="url(#straw)"
        />

        <path
          d="M108 106 L294 91 Q354 92 358 151
             L358 282 Q356 327 301 343
             L126 352 Z"
          fill="url(#fibres)"
        />

        <ellipse
          cx="126"
          cy="229"
          rx="92"
          ry="123"
          fill="#c3a76b"
        />

        {Array.from({ length: 19 }, (_, i) => (
          <ellipse
            key={i}
            cx="126"
            cy="229"
            rx={5 + i * 4.5}
            ry={7 + i * 6}
            fill="none"
            stroke={i % 2 ? '#765b2d' : '#ebd39a'}
            strokeWidth="2.8"
          />
        ))}

        <ellipse
          cx="126"
          cy="229"
          rx="92"
          ry="123"
          fill="url(#fibres)"
        />
      </g>
    </svg>
  )
}


// ==========================================
// MAIN APPLICATION
// ==========================================

function App() {

  const [menuOpen, setMenuOpen] = useState(false)
  const [loading, setLoading] = useState(true)
  const [errors, setErrors] = useState([])
  const [connected, setConnected] = useState(false)

  const [data, setData] = useState({
    farmers: null,
    fields: null,
    resources: null,
    buyers: null,
  })

  const [satellite, setSatellite] = useState(null)
  const [satelliteError, setSatelliteError] = useState('')
  const [satelliteLoading, setSatelliteLoading] = useState(false)

  const [busy, setBusy] = useState(null)
  const [actionMessage, setActionMessage] = useState('')


// ==========================================
// LOAD BACKEND DATA
// ==========================================

  async function loadData() {

    setLoading(true)

    const keys = [
      'farmers',
      'fields',
      'resources',
      'buyers',
      'health',
    ]

    const results = await Promise.allSettled(
      keys.map(key => api[key]())
    )

    const next = {}
    const failures = []

    results.forEach((result, index) => {

      const key = keys[index]

      if (key === 'health') {
        setConnected(result.status === 'fulfilled')
        return
      }

      if (
        result.status === 'fulfilled' &&
        Array.isArray(result.value)
      ) {
        next[key] = result.value
      } else {
        next[key] = null
        failures.push(key)
      }

    })

    setData(next)
    setErrors(failures)
    setLoading(false)

  }


  useEffect(() => {

    document.title =
      'Sasyachakra — Nothing wasted. Everything renewed.'

    loadData()

  }, [])


// ==========================================
// LIVE NASA SATELLITE DATA
// ==========================================

  async function loadSatellite() {

    setSatelliteLoading(true)
    setSatelliteError('')
    setSatellite(null)

    try {

      const result = await api.satellite()

      setSatellite(result)

    } catch (error) {

      setSatelliteError(error.message)

    } finally {

      setSatelliteLoading(false)

    }

  }


// ==========================================
// UPDATE MACHINERY STATUS
// ==========================================

  async function changeStatus(resource, status) {

    setBusy(resource.id)
    setActionMessage('')

    try {

      await api.updateResourceStatus(
        resource.id,
        status
      )

      await loadData()

      setActionMessage(
        `${resource.name}: status updated successfully.`
      )

    } catch (error) {

      setActionMessage(
        `Update failed: ${error.message}`
      )

    } finally {

      setBusy(null)

    }

  }


// ==========================================
// REGISTER AGRICULTURAL FIELD
// ==========================================

  async function registerField(event) {

    event.preventDefault()

    setActionMessage('')

    const form = event.currentTarget

    const values = Object.fromEntries(
      new FormData(form)
    )

    const payload = {

      farmer_id: values.farmer_id,
      name: values.name,
      crop_type: values.crop_type.trim().toLowerCase(),

      latitude: Number(values.latitude),
      longitude: Number(values.longitude),

      area_hectares: Number(values.area_hectares),
      residue_kg: Number(values.residue_kg),

      ready_hour: Number(values.ready_hour),
      deadline_hour: Number(values.deadline_hour),

    }

    if (payload.deadline_hour <= payload.ready_hour) {

      setActionMessage(
        'Deadline hour must be greater than ready hour.'
      )

      return

    }

    setBusy('field')

    try {

      await api.createField(payload)

      form.reset()

      await loadData()

      setActionMessage(
        'Agricultural field registered successfully.'
      )

    } catch (error) {

      setActionMessage(
        `Registration failed: ${error.message}`
      )

    } finally {

      setBusy(null)

    }

  }


// ==========================================
// CALCULATE LIVE STATISTICS
// ==========================================

  const fields = data.fields ?? []

  const resources = data.resources ?? []

  const buyers = data.buyers ?? []

  const residue = fields.reduce(
    (total, field) => total + field.residue_kg,
    0
  )

  const balers = resources.filter(
    item => item.resource_type === 'baler'
  )

  const trucks = resources.filter(
    item => item.resource_type === 'truck'
  )

  const hotspots = satellite?.hotspots ?? []


// ==========================================
// WEBSITE INTERFACE
// ==========================================

  return (

    <>

      {/* ==================================
          NAVIGATION
      ================================== */}

      <header
        className="navigation"
        style={menuOpen ? { position: 'fixed' } : undefined}
      >

        <button
          className="nav-menu"
          onClick={() => setMenuOpen(!menuOpen)}
          aria-expanded={menuOpen}
          aria-label="Toggle navigation menu"
        >

          {menuOpen
            ? <X size={19} />
            : <Menu size={19} />
          }

          {menuOpen ? 'CLOSE' : 'MENU'}

        </button>


        <a href="#" className="brand">

          <Sprout
            size={30}
            strokeWidth={1.4}
          />

          <span>Sasyachakra</span>

        </a>


        <a
          href="#operations"
          className="nav-cta"
          onClick={() => setMenuOpen(false)}
        >

          COMMAND CENTRE

          <ArrowUpRight size={17} />

        </a>

      </header>


      {menuOpen && (

        <nav className="menu-overlay">

          {[
            ['Home', '#'],
            ['The challenge', '#challenge'],
            ['Our technology', '#technology'],
            ['Live operations', '#operations'],
            ['Satellite intelligence', '#satellite'],
            ['Deadline rescue', '#rescue'],
          ].map(([label, href], index) => (

            <a
              key={href}
              href={href}
              onClick={() => setMenuOpen(false)}
            >

              <small>0{index + 1}</small>

              {label}

              <ArrowUpRight />

            </a>

          ))}

        </nav>

      )}


      <main>


        {/* ==================================
            CINEMATIC HERO SECTION
        ================================== */}

        <section className="hero">

          <div className="hero-light" />

          <div className="hero-grain" />


          <div className="hero-heading">

            <span className="eyebrow">

              AGRICULTURAL INTELLIGENCE — 01

            </span>

            <h1>

              Residue,<br />

              reimagined.

            </h1>

          </div>


          <div className="hero-scene">

            <div className="pedestal pedestal-left" />

            <div className="pedestal pedestal-right" />

            <BiomassObject />

          </div>


          <div className="hero-bottom">

            <div>

              <h2>

                For the farmer.<br />

                For the future.

              </h2>

              <p>

                Deadline-driven crop residue management.
                Turning agricultural waste into opportunity.

              </p>

            </div>


            <a
              className="round-button"
              href="#challenge"
              aria-label="Explore Sasyachakra"
            >

              <ArrowDown size={25} />

            </a>


            <a
              href="#operations"
              className="pill light"
            >

              EXPLORE PLATFORM

              <ArrowUpRight size={17} />

            </a>

          </div>

        </section>


        {/* ==================================
            PROBLEM STATEMENT
        ================================== */}

        <section
          id="challenge"
          className="editorial"
        >

          <span className="eyebrow">

            02 / THE CHALLENGE

          </span>


          <h2>

            The harvest ends.<br />

            <span>The deadline begins.</span>

          </h2>


          <div className="editorial-bottom">

            <Wheat
              size={70}
              strokeWidth={0.8}
            />

            <p>

              Farmers need to prepare their fields for
              the next crop. Machinery, transportation
              and biomass buyers must come together
              before that limited window closes.

            </p>

            <p>

              The challenge isn't just agricultural
              waste. It's getting the right resources
              to the right field at the right time.

            </p>

          </div>

        </section>


        {/* ==================================
            TECHNOLOGY SHOWCASE
        ================================== */}

        <section
          id="technology"
          className="technology"
        >

          <span className="eyebrow">

            03 / OUR APPROACH

          </span>

          <h2>

            Everything has<br />

            a second life.

          </h2>


          <div className="process-grid">

            {[

              {
                icon: Wheat,
                title: 'Identify.',
                text:
                  'Register residue quantities, crop types, agricultural fields and clearance deadlines.',
              },

              {
                icon: Tractor,
                title: 'Coordinate.',
                text:
                  'Connect available balers, trucks and compatible biomass buyers.',
              },

              {
                icon: ShieldCheck,
                title: 'Rescue.',
                text:
                  'Planned automatic rescheduling when a collection operation fails.',
              },

            ].map((item, index) => (

              <article
                key={item.title}
                className="process-card"
              >

                <span>0{index + 1}</span>

                <item.icon
                  size={46}
                  strokeWidth={1}
                />

                <h3>{item.title}</h3>

                <p>{item.text}</p>

              </article>

            ))}

          </div>


          <a
            href="#operations"
            className="pill light"
          >

            VIEW LIVE OPERATIONS

            <ArrowUpRight size={17} />

          </a>

        </section>


        {/* ==================================
            LIVE OPERATIONS DASHBOARD
        ================================== */}

        <section
          id="operations"
          className="operations"
        >

          <div className="section-heading">

            <div>

              <span className="eyebrow">

                04 / OPERATIONS INTELLIGENCE

              </span>

              <h2>Ground reality.</h2>

              <p>

                Live records from our Supabase
                demonstration database.

              </p>

            </div>


            <div className="controls">

              <span className="connection">

                <i
                  className={
                    connected ? 'online' : 'offline'
                  }
                />

                {loading
                  ? 'CHECKING CONNECTION'
                  : connected
                    ? 'BACKEND CONNECTED'
                    : 'BACKEND OFFLINE'
                }

              </span>


              <button
                className="pill"
                onClick={loadData}
                disabled={loading || busy !== null}
              >

                <RefreshCw size={16} />

                {loading ? 'LOADING' : 'REFRESH'}

              </button>

            </div>

          </div>


          {errors.length > 0 && (

            <p className="notice">

              Unable to load: {errors.join(', ')}.
              Check whether your FastAPI server is running.

            </p>

          )}


          {/* LIVE STATISTICS */}

          <div className="statistics">

            {[

              [
                'Registered fields',
                data.fields?.length,
                '',
              ],

              [
                'Crop residue',
                data.fields ? residue / 1000 : null,
                't',
              ],

              [
                'Balers',
                data.resources ? balers.length : null,
                '',
              ],

              [
                'Trucks',
                data.resources ? trucks.length : null,
                '',
              ],

              [
                'Biomass buyers',
                data.buyers?.length,
                '',
              ],

            ].map(([label, value, unit]) => (

              <article
                className="stat"
                key={label}
              >

                <span>{label}</span>

                <strong>

                  {value == null ? '—' : number(value)}

                  <small>{unit}</small>

                </strong>

              </article>

            ))}

          </div>


          {/* ==================================
              INTERACTIVE AGRICULTURAL MAP
          ================================== */}

          <div className="map-panel">

            <div className="panel-heading">

              <h3>Agricultural network.</h3>

              <span>DEMO REGION / PUNJAB</span>

            </div>


            <MapContainer

              center={[30.285, 75.87]}

              zoom={11}

              scrollWheelZoom={false}

              className="field-map"

            >

              <TileLayer

                attribution="&copy; OpenStreetMap contributors"

                url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"

              />


              {/* AGRICULTURAL FIELDS */}

              {fields.map(field => (

                <CircleMarker

                  key={field.id}

                  center={[
                    field.latitude,
                    field.longitude,
                  ]}

                  radius={9}

                  pathOptions={{
                    color: '#404f1d',
                    fillColor: '#83934b',
                    fillOpacity: 0.85,
                  }}

                >

                  <Popup>

                    <b>{field.name}</b>

                    <br />

                    Crop: {field.crop_type}

                    <br />

                    Residue: {number(field.residue_kg)} kg

                    <br />

                    Deadline hour: {field.deadline_hour}

                  </Popup>

                </CircleMarker>

              ))}


              {/* BALERS AND TRUCKS */}

              {resources.map(resource => (

                <CircleMarker

                  key={resource.id}

                  center={[
                    resource.latitude,
                    resource.longitude,
                  ]}

                  radius={7}

                  pathOptions={{
                    color: '#315b75',
                    fillOpacity: 0.85,
                  }}

                >

                  <Popup>

                    <b>{resource.name}</b>

                    <br />

                    Type: {resource.resource_type}

                    <br />

                    Status: {resource.status}

                  </Popup>

                </CircleMarker>

              ))}


              {/* BIOMASS BUYERS */}

              {buyers.map(buyer => (

                <CircleMarker

                  key={buyer.id}

                  center={[
                    buyer.latitude,
                    buyer.longitude,
                  ]}

                  radius={8}

                  pathOptions={{
                    color: '#ad7e32',
                    fillOpacity: 0.85,
                  }}

                >

                  <Popup>

                    <b>{buyer.name}</b>

                    <br />

                    Demand: {number(buyer.demand_kg)} kg

                    <br />

                    Price: ₹{buyer.price_per_kg}/kg

                  </Popup>

                </CircleMarker>

              ))}


              {/* NASA SATELLITE HOTSPOTS */}

              {hotspots.map((hotspot, index) => (

                <CircleMarker

                  key={`hotspot-${index}`}

                  center={[
                    hotspot.latitude,
                    hotspot.longitude,
                  ]}

                  radius={6}

                  pathOptions={{
                    color: '#b94836',
                    fillColor: '#b94836',
                    fillOpacity: 0.9,
                  }}

                >

                  <Popup>

                    <b>NASA FIRMS Observation</b>

                    <br />

                    Confidence: {hotspot.confidence}

                    <br />

                    {hotspot.detected_at}

                  </Popup>

                </CircleMarker>

              ))}

            </MapContainer>


            <div className="map-legend">

              <span>● Fields</span>

              <span>● Machinery</span>

              <span>● Buyers</span>

              <span>● Satellite observations</span>

            </div>

          </div>


          {/* ==================================
              AGRICULTURAL FIELD MANAGEMENT
          ================================== */}

          <div className="panel-heading">

            <h3>Every field matters.</h3>

            <span>AGRICULTURAL FIELDS</span>

          </div>


          <div className="table-wrap">

            <table>

              <thead>

                <tr>

                  <th>Field</th>

                  <th>Crop</th>

                  <th>Residue</th>

                  <th>Deadline</th>

                  <th>Status</th>

                </tr>

              </thead>


              <tbody>

                {fields.map(field => (

                  <tr key={field.id}>

                    <td>{field.name}</td>

                    <td>{field.crop_type}</td>

                    <td>

                      {number(field.residue_kg)} kg

                    </td>

                    <td>Hour {field.deadline_hour}</td>

                    <td>{field.status}</td>

                  </tr>

                ))}


                {fields.length === 0 && (

                  <tr>

                    <td colSpan={5}>

                      {loading
                        ? 'Loading agricultural fields...'
                        : data.fields === null
                          ? 'Field data unavailable.'
                          : 'No agricultural fields registered.'
                      }

                    </td>

                  </tr>

                )}

              </tbody>

            </table>

          </div>


          {/* ==================================
              NEW FIELD REGISTRATION
          ================================== */}

          <details className="registration">

            <summary>Register a new field</summary>


            <form onSubmit={registerField}>

              <select
                name="farmer_id"
                aria-label="Select farmer"
                required
              >

                <option value="">

                  Select farmer

                </option>


                {(data.farmers ?? []).map(farmer => (

                  <option
                    key={farmer.id}
                    value={farmer.id}
                  >

                    {farmer.name}

                  </option>

                ))}

              </select>


              <input

                name="name"

                aria-label="Field name"

                placeholder="Field name"

                required

              />


              <input

                name="crop_type"

                aria-label="Crop type"

                placeholder="Crop type"

                required

              />


              <input

                name="latitude"

                aria-label="Latitude"

                type="number"

                step="any"

                min="-90"

                max="90"

                placeholder="Latitude"

                required

              />


              <input

                name="longitude"

                aria-label="Longitude"

                type="number"

                step="any"

                min="-180"

                max="180"

                placeholder="Longitude"

                required

              />


              <input

                name="area_hectares"

                aria-label="Area in hectares"

                type="number"

                step="any"

                min="0.01"

                placeholder="Area in hectares"

                required

              />


              <input

                name="residue_kg"

                aria-label="Residue in kilograms"

                type="number"

                min="1"

                step="1"

                placeholder="Residue in kg"

                required

              />


              <input

                name="ready_hour"

                aria-label="Ready hour"

                type="number"

                min="0"

                step="1"

                placeholder="Ready hour"

                defaultValue="0"

                required

              />


              <input

                name="deadline_hour"

                aria-label="Deadline hour"

                type="number"

                min="1"

                step="1"

                placeholder="Deadline hour"

                required

              />


              <button

                className="pill"

                type="submit"

                disabled={
                  busy !== null ||
                  loading ||
                  !data.farmers?.length
                }

              >

                {busy === 'field'
                  ? 'REGISTERING...'
                  : 'REGISTER FIELD'
                }

                <ArrowUpRight size={16} />

              </button>

            </form>


            <p className="muted" role="status">

              {actionMessage}

            </p>

          </details>


          {/* ==================================
              MACHINERY MANAGEMENT
          ================================== */}

          <div className="panel-heading">

            <h3>Resources in motion.</h3>

            <span>MACHINERY FLEET</span>

          </div>


          <div className="resource-grid">

            {resources.map(resource => (

              <article

                className="resource-card"

                key={resource.id}

              >

                {resource.resource_type === 'baler'

                  ? <Tractor
                      size={36}
                      strokeWidth={1.2}
                    />

                  : <Truck
                      size={36}
                      strokeWidth={1.2}
                    />

                }


                <h4>{resource.name}</h4>


                <p>

                  {resource.resource_type === 'baler'

                    ? `${number(
                        resource.processing_kg_per_hour
                      )} kg/hr`

                    : `${number(
                        resource.load_capacity_kg
                      )} kg/load`

                  }

                </p>


                <small>

                  ₹{resource.cost_per_hour}/hour

                </small>


                <small>

                  Available:

                  Hour {resource.available_from_hour}
                  {' – '}
                  {resource.available_until_hour}

                </small>


                <select

                  aria-label={`Status of ${resource.name}`}

                  value={resource.status}

                  disabled={busy !== null || loading}

                  onChange={event =>

                    changeStatus(
                      resource,
                      event.target.value
                    )

                  }

                >

                  <option value="available">

                    Available

                  </option>

                  <option value="unavailable">

                    Unavailable

                  </option>

                  <option value="maintenance">

                    Maintenance

                  </option>

                </select>

              </article>

            ))}

          </div>


          <p className="muted">

            Machinery status updates are saved to
            Supabase through FastAPI. Automatic
            rescheduling is under development.

          </p>


          <p className="muted" role="status">

            {actionMessage}

          </p>


          {/* ==================================
              BIOMASS BUYER MANAGEMENT
          ================================== */}

          <div className="panel-heading">

            <h3>Waste becomes value.</h3>

            <span>BIOMASS BUYERS</span>

          </div>


          <div className="resource-grid">

            {buyers.map(buyer => (

              <article

                className="resource-card"

                key={buyer.id}

              >

                <Factory
                  size={36}
                  strokeWidth={1.2}
                />


                <h4>{buyer.name}</h4>


                <p>

                  {number(buyer.demand_kg)} kg demand

                </p>


                <p>

                  ₹{buyer.price_per_kg}/kg

                </p>


                <small>

                  Intake capacity:

                  {number(buyer.intake_kg_per_hour)} kg/hr

                </small>


                <small>

                  Accepted crops:

                  {' '}

                  {(buyer.accepted_crops ?? []).join(', ')}

                </small>


                <small>Status: {buyer.status}</small>

              </article>

            ))}

          </div>

        </section>


        {/* ==================================
            SATELLITE INTELLIGENCE
        ================================== */}

        <section

          id="satellite"

          className="satellite-section"

        >

          <div>

            <span className="eyebrow">

              05 / EARTH OBSERVATION

            </span>


            <h2>

              A different<br />

              perspective.

            </h2>


            <p>

              Environmental intelligence powered by
              real NASA FIRMS satellite observations.

            </p>


            <button

              className="pill light"

              onClick={loadSatellite}

              disabled={satelliteLoading}

            >

              <Satellite size={19} />

              {satelliteLoading

                ? 'FETCHING DATA'

                : 'FETCH LIVE DATA'

              }

              <ArrowUpRight size={17} />

            </button>

          </div>


          <div className="satellite-visual">

            <div className="orbit orbit-one" />

            <div className="orbit orbit-two" />

            <div className="orbit orbit-three" />


            <Satellite

              size={100}

              strokeWidth={0.75}

            />


            <div className="satellite-result">

              <strong>

                {satellite?.total_hotspots ?? '—'}

              </strong>

              <span>OBSERVED HOTSPOTS</span>

            </div>

          </div>


          {satelliteError && (

            <p className="satellite-notice">

              Satellite data unavailable:

              {' '}

              {satelliteError}.

              Verify that the satellite API router
              is integrated into FastAPI.

            </p>

          )}


          {satellite && (

            <p className="satellite-notice">

              Source: {satellite.source}

              {' · '}

              Retrieved:

              {' '}

              {new Date(
                satellite.fetched_at
              ).toLocaleString()}

              {' · '}

              {satellite.total_hotspots === 0

                ? 'No thermal anomalies returned for the selected region and period.'

                : 'Satellite observations are displayed on the agricultural map.'

              }

            </p>

          )}


          <p className="satellite-notice">

            Thermal anomaly observations are not
            predictions of future crop burning.

          </p>

        </section>


        {/* ==================================
            AUTOMATIC DEADLINE RESCUE
        ================================== */}

        <section

          id="rescue"

          className="editorial"

        >

          <span className="eyebrow">

            06 / OUR CORE INNOVATION

          </span>


          <h2>

            When plans fail.<br />

            <span>We find another way.</span>

          </h2>


          <div className="editorial-bottom">

            <ShieldCheck

              size={85}

              strokeWidth={0.8}

            />


            <p>

              Our proposed Automatic Deadline Rescue
              Engine will evaluate alternative balers,
              trucks and compatible biomass buyers
              when a collection operation is disrupted.

            </p>


            <div>

              <p>

                Designed to recover feasible collection
                schedules before agricultural deadlines
                are missed.

              </p>


              <p className="muted">

                Optimization and automatic rescue
                functionality are under development.

              </p>

            </div>

          </div>


          <div style={{ marginTop: '35px' }}>

            <a

              href="#operations"

              className="pill"

            >

              VIEW CURRENT RESOURCES

              <ArrowUpRight size={17} />

            </a>

          </div>

        </section>


        {/* ==================================
            FOOTER
        ================================== */}

        <footer>

          <Sprout

            size={45}

            strokeWidth={1.2}

          />


          <h2>

            Nothing wasted.<br />

            Everything renewed.

          </h2>


          <div className="footer-bottom">

            <span>© 2026 SASYACHAKRA</span>

            <span>

              SUSTAINABLE AGRICULTURAL INTELLIGENCE

            </span>


            <a href="#">

              BACK TO TOP ↑

            </a>

          </div>

        </footer>


      </main>

    </>

  )

}


// ==========================================
// SINGLE DEFAULT EXPORT
// ==========================================

export default App
