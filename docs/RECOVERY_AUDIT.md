# Sasyachakra — Recovery Audit Report

**Audit Date:** 2026-12-06  
**Workspace:** `C:\sasyachakra`

## 1. Baseline Inspection Results

### What Worked Initially
- FastAPI server configuration (`app/main.py`) and Supabase PostgreSQL connection via `psycopg` and SQLAlchemy (`app/core/database.py`).
- Core stakeholder tables (`farmers`, `fields`, `resources`, `buyers`, `fire_hotspots`) present in Supabase with preserved demo dataset (`4` farmers, `4` fields totaling `21,000 kg`, `2` balers, `2` trucks, `2` biomass buyers).
- NASA FIRMS live CSV fetch and parsing (`app/services/firms_service.py`).
- Frontend Vite dev proxy (`/api -> http://127.0.0.1:8000`) and production `vite build`.
- Approved marketing design assets: `frontend/public/images/farmland.jpg`, `Home.jsx`, and `Solution.jsx` (`Solution.module.css`).

### Confirmed Original & Audit-Identified Defects
1. **Duplicate Pydantic schema (`backend/app/schemas/buyer.py`)**: Entire module duplicated twice in the same file (repaired).
2. **Empty `backend/.env.example`**: Contained 0 bytes with no documented environment keys (repaired).
3. **Database migration gap**: `init_db()` relied solely on `Base.metadata.create_all` with no versioned Alembic migrations. Adding `residue_source`, `confirmed_residue_kg`, `remaining_residue_kg`, `priority`, and `updated_at` to `FarmField` required non-destructive `ADD COLUMN` migrations (repaired in `0001_initial_operational.py`; extending for progress tracking in `0002_progress_and_metadata.py`).
4. **Zero remaining residue falsy fallback (`or field["residue_kg"]`)**: Treating `remaining_residue_kg == 0` as falsy causes completed/cleared fields (`0 kg` remaining) to revert to full `residue_kg` and be re-scheduled (fixing across `optimizer.py`, `constraints.py`, `risk_engine.py`, `benchmarks.py`, `scheduler.py`, `dashboard.py`, `analytics.py`).
5. **Independent schedule validator (`constraints.py`) gaps**: Validator did not enforce minimum field-to-buyer transportation duration, loading/unloading durations, depot-to-first-field travel, inter-field baler travel, buyer-to-next-field truck repositioning, trip-to-task field consistency, planning horizon, or persisted weather restrictions.
6. **Failed operational rescue handling (`rescue_engine.py`)**:
   - When real operational rescue failed (`infeasible`), the invalidated operational `CollectionPlan` remained `status="active"` with stale reservations.
   - Progress was assumed from `delivery_hour <= disruption_hour` rather than actual recorded operational progress.
   - Reservation slot deletion in `activate_plan` needed strict scoping and consistent slot-interval checks.
7. **Missing collection progress tracking**: No endpoints existed to record actual baling, truck pickup, and buyer delivery progress idempotently.
8. **Benchmark greedy baselines (`benchmarks.py`)**: Nearest Compatible Buyer and Earliest Deadline First returned `0 kg` on the standard demo scenario because trip loads were not capped to buyer hourly intake capacity (`3,000 kg/hr` at Pellet Plant vs `4,000 kg` truck) and alternative compatible buyers were not attempted systematically.
9. **Frontend legacy `Operations.jsx` & API mismatch**:
   - `Operations.jsx` (1,909 lines) was the legacy monolithic `App.jsx` ("Residue, reimagined" + floating straw bale SVG), calling non-existent `api.satellite()`.
   - `index.css` contained Vite starter CSS (`#root { width: 1126px; text-align: center; }`) colliding with page layouts.
   - `landing.css` was empty; `Home.jsx` and `Solution.jsx` had broken anchor/route links (`/#command-centre`, `/#home`).
   - Command Centre subpages (`Overview`, `Farmers`, `Fields`, `Fleet`, `Buyers`, `Satellite`, `Weather`, `Harvest`, `Scheduling`, `Rescue`, `Analytics`, `Settings`) did not exist yet.

## 2. Preservation Commitments
- Existing Supabase records in `farmers`, `fields`, `resources`, `buyers` must never be dropped or overwritten by destructive test fixtures.
- Existing `farmland.jpg`, `Turning Crop Waste Into New Possibilities.` hero, and forest-green `Solution` (`Predict`, `Match`, `Collect`, `Earn`) design must be preserved.
- `.env` must remain untracked and excluded via `.gitignore`.
