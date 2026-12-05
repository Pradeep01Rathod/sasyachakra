# Sasyachakra — Architecture Overview

```text
+-------------------------------------------------------------------------+
|                        Frontend (React 19 + Vite)                       |
|  Marketing Site (/ , /#solution, /#mission)                             |
|  Command Centre (/dashboard/*):                                         |
|   Overview | Farmers | Fields | Fleet | Buyers | Scheduling | Rescue    |
|   Satellite (FIRMS) | Weather | Harvest | Analytics | Settings          |
|  Central API Client (src/services/api.js) -> Vite Proxy (/api -> :8000) |
+------------------------------------+------------------------------------+
                                     |
                                     v
+-------------------------------------------------------------------------+
|                       Backend (FastAPI + Pydantic v2)                   |
|  Routers: farmers, fields, resources, buyers, satellite, weather,       |
|           routing, harvest, operations, risk, optimization, rescue,     |
|           analytics, dashboard                                          |
+--------------------+-----------------------------------+----------------+
                     |                                   |
                     v                                   v
+--------------------------------------+  +-------------------------------+
|  Decision & Optimization Engines     |  |  External Intelligence        |
|  - SciPy MILP Optimizer (HiGHS)      |  |  - NASA FIRMS VIIRS NRT CSV   |
|  - 25-Check Schedule Validator       |  |  - Open-Meteo Hourly Forecast |
|  - Automatic Deadline Rescue Engine  |  |  - OSRM Matrix + 1.25x        |
|  - Explainable Risk Engine           |  |    Haversine Fallback         |
|  - Fair Greedy Benchmarks (EDF/Near) |  |  - Crop Residue Estimator     |
+--------------------+-----------------+  +-------------------------------+
                     |
                     v
+-------------------------------------------------------------------------+
|             Database Layer (SQLAlchemy 2 + Alembic Migrations)          |
|  Supabase PostgreSQL (Row Level Security enabled on all 18 tables)      |
|  Core: farmers, fields, resources, buyers, fire_hotspots                |
|  Ops:  optimization_runs, collection_plans, collection_tasks,           |
|        transportation_trips, resource_reservations,                     |
|        resource_reservation_slots, disruption_events, rescue_revisions, |
|        collection_progress_events                                       |
|  Intel: weather_observations, satellite_sync_runs, harvest_estimates,   |
|         impact_analytics_records                                        |
+-------------------------------------------------------------------------+
```

## Security & Row Level Security (RLS) Note
- All PostgreSQL tables have `ENABLE ROW LEVEL SECURITY` active via Alembic migrations `0001` and `0002`.
- Direct backend connections via `psycopg` use privileged database credentials configured in `backend/.env` (excluded from Git).
- Public Supabase `anon` / client-side REST access is blocked by default when RLS has no permissive policies.
- For public internet deployment of the FastAPI server, add JWT authentication and role-based access control (RBAC) before exposing stakeholder or mutation endpoints.
