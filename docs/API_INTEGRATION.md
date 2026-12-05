# Sasyachakra — Frontend-to-Backend API Integration Matrix

Base URL: `/api` (proxied in Vite to `http://127.0.0.1:8000` during local development, configurable via `VITE_API_BASE_URL`).

| Feature / Page | UI Action | Frontend `api.js` Method | Backend Endpoint | Notes |
|---|---|---|---|---|
| System Health | Global status badge & Settings | `api.health()` | `GET /api/health` | Checks PostgreSQL connectivity |
| Overview | KPI cards & freshness | `api.dashboardSummary()` | `GET /api/dashboard/summary` | Returns counts, active/draft/intervention plans, freshness |
| Overview / Fields | Operational risk & slack | `api.fieldRisks()` | `GET /api/risk/fields` | Deterministic slack + threshold classification |
| Farmers | List / Search / Create / Edit / Delete / Fields | `farmers`, `createFarmer`, `updateFarmer`, `deleteFarmer`, `farmerFields` | `GET/POST/PUT/DELETE /api/farmers`, `GET /api/farmers/{id}/fields` | 409 returned when deleting farmer with fields |
| Fields | List / Create / Edit / Delete | `fields`, `createField`, `updateField`, `deleteField` | `GET/POST/PUT/DELETE /api/fields` | Tracks `residue_source` (`estimated` vs `farmer_confirmed`) & `remaining_residue_kg` |
| Fleet | CRUD + Status change | `resources`, `createResource`, `updateResource`, `updateResourceStatus`, `deleteResource` | `GET/POST/PUT/DELETE /api/resources`, `PATCH /api/resources/{id}/status` | Setting unavailable/maintenance triggers Rescue Engine if reserved |
| Buyers | CRUD + Status toggle | `buyers`, `createBuyer`, `updateBuyer`, `updateBuyerStatus`, `deleteBuyer` | `GET/POST/PUT/DELETE /api/buyers`, `PATCH /api/buyers/{id}/status` | Setting inactive triggers Rescue Engine if active plan uses buyer |
| Scheduling | Generate / History / Detail / Activate | `generatePlan`, `plans`, `planDetail`, `activatePlan` | `POST /api/optimization/generate`, `GET /api/optimization/plans`, `GET /api/optimization/plans/{id}`, `POST /api/optimization/plans/{id}/activate` | Independent validator & 409 stale-revision protection |
| Progress Tracking | Start / Record Baling / Pickup / Deliver | `operationalTasks`, `startTask`, `recordBaling`, `recordPickup`, `recordDelivery` | `GET /api/operations/tasks`, `POST /api/operations/tasks/{id}/start`, `.../record-baling`, `POST /api/operations/trips/{id}/pickup`, `.../deliver` | Idempotent via `idempotency_key`; updates `remaining_residue_kg` |
| Deadline Rescue | Trigger Disruption / List / Detail | `reportDisruption`, `rescueEvents`, `rescueEventDetail` | `POST /api/rescue/disruptions`, `GET /api/rescue/events`, `GET /api/rescue/events/{id}` | Supports 8 disruption types + isolated simulation mode |
| Satellite | Live / Sync / Stored / Summary / Runs | `satelliteLive`, `satelliteSync`, `satelliteHotspots`, `satelliteSummary`, `satelliteSyncRuns` | `GET /api/satellite/live`, `POST /api/satellite/sync`, `GET /api/satellite/hotspots`, `.../summary`, `.../sync-runs` | Distinguishes 0-observation success from external API failure |
| Weather | Forecast & restrictions | `weatherForecast` | `GET /api/weather/forecast` | Open-Meteo with DB caching (`live`, `cached`, `unavailable`) |
| Routing | Distance/Time matrix | `routingMatrix` | `POST /api/routing/matrix` | OSRM driving matrix with 1.25x Haversine fallback |
| Harvest | Estimate / Manual Confirm / History | `harvestEstimate`, `harvestEstimates` | `POST /api/harvest/estimate`, `GET /api/harvest/estimates` | Never fabricates Sentinel-2 imagery |
| Analytics | Impact KPIs & Benchmark suite | `impactAnalytics`, `runBenchmark` | `GET /api/analytics/impact`, `POST /api/analytics/benchmark` | Recharts visualizations & conditional emission factors |
