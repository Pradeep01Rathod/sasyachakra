# Sasyachakra — Hackathon Demonstration Script

## Scene 1 — Landing & Problem Statement (`/`)
1. Open `http://localhost:5173/`.
2. Show the farmland hero (**"Turning Crop Waste Into New Possibilities."**) and scroll through **Our Solution** (`Predict`, `Match`, `Collect`, `Earn`) and **Our Mission** (**"Every field has a deadline. Every residue has a destination."**).
3. Explain the real-world operational coordination problem: farmers face tight post-harvest clearance windows before sowing the next crop, and breakdowns or buyer cancellations cause residue burning when rescheduling fails.

## Scene 2 — Command Centre Overview (`/dashboard`)
1. Click **Launch Command Centre**.
2. Point out **Backend Connected**, real Supabase PostgreSQL records (`4` fields, `21,000 kg` total residue, `2` balers, `2` trucks, `2` biomass buyers), risk-colored Leaflet map markers, and real-time operational alerts.

## Scene 3 — Environmental Intelligence (`/dashboard/satellite` & `/dashboard/weather`)
1. Open **Satellite (FIRMS)** and fetch live VIIRS thermal observations; emphasize that thermal anomalies are regional context, **not** field-level burning accusations or AI predictions.
2. Open **Weather Risk** to view Open-Meteo hourly precipitation/wind thresholds and restricted scheduling hours.

## Scene 4 — MILP Collection Plan (`/dashboard/scheduling`)
1. Open **Smart Scheduling** and click **Generate Plan**.
2. Show the SciPy MILP solver output: `3` feasible fields (`18,000 kg`: Paddy Field A, Paddy Field B, Wheat Field C) scheduled with multi-trip truck routing (`7,500 kg` Field A split across 2 truck trips), `Independent Validator Passed`, Gantt timeline, and **Demo Maize Field D** (`3,000 kg`) honestly explained as unserved due to crop incompatibility.
3. Click **Activate Plan** to lock slot-level resource reservations in PostgreSQL.

## Scene 5 & 6 — Automatic Deadline Rescue (`/dashboard/rescue`)
1. Open **Deadline Rescue** (keep **Simulation mode** checked for a repeatable non-destructive demo, or uncheck for live operational mutation).
2. Select an assigned baler (e.g., `Baler A` or `Baler B`) and click **Trigger Disruption & Auto-Rescue**.
3. Show the before-and-after replacement table, updated clearance hours, remaining deadline slack, additional cost, and validated revised Gantt timeline.

## Scene 7 — Impossible Rescue & Human Escalation
1. In **Machinery Fleet** (`/dashboard/fleet`) or **Deadline Rescue**, demonstrate when both balers are unavailable: the engine honestly returns `infeasible`, invalidates affected pending tasks (`intervention_required`), releases stale reservations, and raises a Human Intervention Escalation alert.

## Scene 8 — Analytics & Algorithmic Benchmarks (`/dashboard/analytics`)
1. Open **Impact & Benchmarks** and click **Run Benchmark Suite**.
2. Show calculated metrics and Recharts visualizations comparing **Nearest Compatible Buyer**, **Earliest Deadline First**, and **Sasyachakra MILP Optimizer** under identical hard constraints.
