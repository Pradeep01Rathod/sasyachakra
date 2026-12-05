import { useEffect } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { ArrowLeft, ArrowUpRight } from 'lucide-react'
import styles from '../styles/Solution.module.css'

const steps = [
  {
    number: '01',
    title: 'Predict',
    description:
      'Estimate agricultural residue availability.',
  },
  {
    number: '02',
    title: 'Match',
    description:
      'Connect farmers with suitable buyers.',
  },
  {
    number: '03',
    title: 'Collect',
    description:
      'Coordinate machinery and transportation.',
  },
  {
    number: '04',
    title: 'Earn',
    description:
      'Help farmers find value in crop residue.',
  },
]

export default function Solution({ embedded = false }) {
  const { hash } = useLocation()

  useEffect(() => {
    if (!embedded && hash === '#mission') {
      requestAnimationFrame(() => {
        document.getElementById('mission')?.scrollIntoView({ behavior: 'smooth' })
      })
    }
  }, [embedded, hash])

  return (
    <div className={styles.page}>
      <section id="solution" className={styles.section}>
        <div className={styles.container}>
          <div className={styles.heading}>
            <p className={styles.label}>
              INTRODUCING SASYACHAKRA
            </p>

            <h2 className={styles.title}>
              From agricultural waste to{' '}
              <span className={styles.highlight}>
                valuable
                <br className={styles.desktopBreak} />
                {' '}resources.
              </span>
            </h2>

            <p className={styles.description}>
              Sasyachakra brings farmers, biomass buyers,
              machinery operators and transport providers
              together on one deadline-driven platform.
            </p>
          </div>

          <div className={styles.grid}>
            {steps.map((step) => (
              <article
                key={step.number}
                className={styles.card}
              >
                <span className={styles.number}>
                  {step.number}
                </span>

                <h3 className={styles.cardTitle}>
                  {step.title}
                </h3>

                <p className={styles.cardDescription}>
                  {step.description}
                </p>
              </article>
            ))}
          </div>
        </div>
      </section>

      <section
        id="mission"
        className={styles.mission}
      >
        <div className={styles.container}>
          <p className={styles.label}>
            OUR CORE INNOVATION
          </p>

          <h2 className={styles.missionTitle}>
            Every field has a deadline.
            <br />
            <span className={styles.highlight}>
              Every residue has a destination.
            </span>
          </h2>

          <p className={styles.missionText}>
            Sasyachakra coordinates farmers, balers,
            trucks and biomass buyers using constraint-based
            mathematical optimization.
          </p>

          <p className={styles.missionText}>
            Our Automatic Deadline Rescue Engine detects
            resource breakdowns or buyer cancellations,
            re-optimizes feasible replacement schedules,
            and escalates impossible deadlines transparently.
          </p>

          <div className={styles.actions}>
            <Link
              to="/dashboard"
              className={styles.primary}
            >
              Launch Command Centre
              <ArrowUpRight size={16} />
            </Link>

            {embedded ? (
              <a
                href="#home"
                className={styles.secondary}
              >
                <ArrowLeft size={16} />
                Back to Top
              </a>
            ) : (
              <Link
                to="/"
                className={styles.secondary}
              >
                <ArrowLeft size={16} />
                Back to Home
              </Link>
            )}
          </div>

          <small className={styles.status}>
            Powered by FastAPI, Supabase PostgreSQL, SciPy MILP scheduling,
            NASA FIRMS observations, Open-Meteo weather checks, and Automatic Deadline Rescue.
          </small>
        </div>
      </section>
    </div>
  )
}
