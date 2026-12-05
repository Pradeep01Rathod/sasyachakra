
import { Link } from 'react-router-dom'
import '../styles/home.css'

export default function Home() {
  return (
    <main className="sc-home">

      <section className="sc-hero">

        <div className="sc-content">

          <p className="sc-label">
            SMART AGRICULTURE. SUSTAINABLE FUTURE.
          </p>

          <h1 className="sc-title">
            Turning Crop
            <br />
            Waste Into <span>New</span>
            <br />
            <span>Possibilities.</span>
          </h1>

          <p className="sc-description">
            Connecting farmers, biomass buyers and
            logistics through intelligent agricultural
            residue management.
          </p>

          <div className="sc-buttons">

            <Link
              to="/solution"
              className="sc-btn sc-primary"
            >
              Discover Our Solution ↗
            </Link>

            <Link
              to="/solution#mission"
              className="sc-btn sc-secondary"
              onClick={() => {
                requestAnimationFrame(() => {
                  document.getElementById('mission')
                    ?.scrollIntoView()
                })
              }}
            >
              Explore Our Mission
            </Link>

          </div>

          <p className="sc-footer-label">
            01 — A BETTER WAY TO MANAGE CROP RESIDUE
          </p>

        </div>

      </section>

    </main>
  )
}
