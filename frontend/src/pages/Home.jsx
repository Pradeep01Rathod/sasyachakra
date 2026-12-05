import { useEffect } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { ArrowUpRight, Sprout } from 'lucide-react'
import Solution from './Solution'
import '../styles/home.css'

export default function Home() {
  const { hash } = useLocation()

  useEffect(() => {
    document.title = 'Sasyachakra — Every field has a deadline. Every residue has a destination.'
    if (hash) {
      const targetId = hash.replace('#', '')
      if (targetId === 'command-centre') return
      requestAnimationFrame(() => {
        document.getElementById(targetId)?.scrollIntoView({ behavior: 'smooth' })
      })
    }
  }, [hash])

  return (
    <div className="sc-home">
      <header className="sc-top-nav">
        <a href="#home" className="sc-nav-brand">
          <Sprout size={22} strokeWidth={1.6} style={{ color: '#95ad6a' }} />
          <span>Sasyachakra</span>
        </a>
        <nav className="sc-nav-links" aria-label="Primary navigation">
          <a href="#solution">Our Solution</a>
          <a href="#mission">Our Mission</a>
          <Link to="/dashboard" className="sc-nav-cta">
            Command Centre <ArrowUpRight size={15} />
          </Link>
        </nav>
      </header>

      <main>
        <section id="home" className="sc-hero">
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
              <a
                href="#solution"
                className="sc-btn sc-primary"
              >
                Discover Our Solution ↗
              </a>

              <a
                href="#mission"
                className="sc-btn sc-secondary"
              >
                Explore Our Mission
              </a>
            </div>

            <p className="sc-footer-label">
              01 — A BETTER WAY TO MANAGE CROP RESIDUE
            </p>
          </div>
        </section>

        <Solution embedded />
      </main>
    </div>
  )
}
