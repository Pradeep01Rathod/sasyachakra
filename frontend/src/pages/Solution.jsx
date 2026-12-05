
import { Link } from 'react-router-dom'

import {
  ArrowUpRight,
  ArrowLeft,
} from 'lucide-react'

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


export default function Solution() {
  return (
    <div className={styles.page}>

      {/* SOLUTION SECTION */}

      <section className={styles.section}>

        <div className={styles.container}>

          {/* CENTERED HEADING */}

          <div className={styles.heading}>

            <p className={styles.label}>
              INTRODUCING SASYA CHARKA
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
              Sasya Charka aims to bring farmers, buyers,
              machinery providers and transport services
              together on one platform.
            </p>

          </div>


          {/* PREDICT - MATCH - COLLECT - EARN */}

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


      {/* MISSION SECTION */}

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
            Sasyachakra connects farmers, machinery
            operators, transportation providers and
            biomass buyers through intelligent
            agricultural residue management.
          </p>

          <p className={styles.missionText}>
            Our proposed Automatic Deadline Rescue
            Engine will identify alternative collection
            plans when an existing operation fails.
          </p>


          <div className={styles.actions}>

            <Link
              to="/#command-centre"
              className={styles.primary}
            >
              Launch Command Centre
              <ArrowUpRight size={16} />
            </Link>

            <Link
              to="/#home"
              className={styles.secondary}
            >
              <ArrowLeft size={16} />
              Back to Home
            </Link>

          </div>


          <small className={styles.status}>
            Live stakeholder management is available.
            Automatic optimization and deadline rescue
            are under development.
          </small>

        </div>

      </section>

    </div>
  )
}
