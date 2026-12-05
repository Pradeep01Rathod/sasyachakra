# Sasyachakra

**Every field has a deadline. Every residue has a destination.**

Sasyachakra is a full-stack, deadline-aware crop residue logistics and **Automatic Deadline Rescue** platform built with React, Vite, FastAPI, Supabase PostgreSQL, and SciPy Mixed-Integer Linear Programming (MILP).

---

## The Problem

Farmers face a narrow operational window between harvesting one crop and preparing fields for the next cultivation cycle. Even when balers, trucks, and biomass buyers exist in a region, residue collection frequently fails due to baler breakdowns, truck delays, buyer cancellations, hourly plant intake caps, crop incompatibility, or weather disruptions. When logistics coordination breaks down, farmers face pressure to burn crop residue.

## Core Innovation: Automatic Deadline Rescue Engine

Unlike static agricultural marketplaces, Sasyachakra acts as a real-time operational coordinator:
1. Generates constraint-validated multi-resource schedules using **SciPy MILP (`scipy.optimize.milp`)**.
2. Detects reported disruptions (baler/truck breakdown, maintenance, buyer cancellation/capacity drop, weather restriction, transport delay, deadline change).
3. Preserves genuinely recorded completed/in-progress work and unaffected assignments.
4. Re-optimizes feasible replacement schedules respecting remaining deadlines, travel times, and hourly buyer intake limits.
5. Validates the revised schedule independently across 25 hard constraints and escalates genuinely impossible fields for human intervention rather than making false promises.

---

## Technology Stack

- **Frontend:** React 19, Vite 8, React Router 7, Leaflet & React Leaflet, Recharts, Lucide React, CSS Modules.
- **Backend:** Python 3.12, FastAPI, SQLAlchemy 2, Alembic, Pydantic v2, SciPy (HiGHS MILP), NumPy, HTTPX.
- **Database:** Supabase PostgreSQL (with Row Level Security enabled and non-destructive versioned migrations).
- **External Intelligence:**
  - **NASA FIRMS** (`VIIRS_NOAA20_NRT`, `VIIRS_NOAA21_NRT`) observed thermal anomalies.
  - **Open-Meteo** hourly temperature, precipitation, and wind forecasts with DB caching.
  - **OSRM** driving distance matrix with clearly labeled `1.25x` Haversine road-factor fallback.
  - **Harvest Estimation:** Crop-specific ICAR/MNRE baseline parameters, manual farmer confirmation, and Sentinel-2 L2A NDVI validation interface.

---

## Quick Start (Windows PowerShell)

### 1. Environment Configuration
Copy `backend/.env.example` to `backend/.env` and fill in your credentials:
```env
DB_HOST=
DB_PORT=5432
DB_NAME=postgres
DB_USER=
DB_PASSWORD=
NASA_API_KEY=
```
> Never commit `.env` or embed credentials in frontend files.

### 2. Backend Setup & Startup (Port `8000`)
```powershell
cd C:\sasyachakra\backend
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m alembic upgrade head
python -m uvicorn app.main:app --reload
```

### 3. Frontend Setup & Startup (Port `5173`)
```powershell
cd C:\sasyachakra\frontend
npm ci
npm run dev
```

### 4. Key URLs
- **Application:** `http://localhost:5173/`
- **Command Centre:** `http://localhost:5173/dashboard`
- **Backend Health (via Vite proxy):** `http://localhost:5173/api/health`
- **Swagger OpenAPI Docs:** `http://127.0.0.1:8000/docs`

---

## Demo Dataset

`backend/scripts/seed_demo.py` seeds an idempotent synthetic Punjab scenario (`21,000 kg` total residue):
- **Fields (4):** Demo Paddy Field A (`7,500 kg`, H24), Demo Paddy Field B (`4,500 kg`, H10), Demo Wheat Field C (`6,000 kg`, H16), Demo Maize Field D (`3,000 kg`, H12 — intentionally incompatible with paddy/wheat buyers).
- **Resources (4):** Baler A (`2,500 kg/hr`), Baler B (`2,000 kg/hr`), Truck A (`4,000 kg/load`), Truck B (`5,000 kg/load`).
- **Buyers (2):** Demo Biomass Plant (`20,000 kg` demand, `5,000 kg/hr`), Demo Pellet Plant (`10,000 kg` demand, `3,000 kg/hr`).

---

## Testing

### Backend (Isolated In-Memory SQLite + Mocked External APIs)
```powershell
cd C:\sasyachakra\backend
.\.venv\Scripts\python.exe -m compileall app
.\.venv\Scripts\python.exe -m pytest -p no:cacheprovider -v
```

### Frontend Lint & Production Build
```powershell
cd C:\sasyachakra\frontend
npm run lint
npm run build
```

---

## Documentation
- [Recovery Audit](docs/RECOVERY_AUDIT.md)
- [Implementation Status](docs/IMPLEMENTATION_STATUS.md)
- [Architecture Overview](docs/ARCHITECTURE.md)
- [API Integration Matrix](docs/API_INTEGRATION.md)
- [Optimization & Rescue Formulation](docs/OPTIMIZATION.md)
- [Hackathon Demo Script](docs/DEMO_SCRIPT.md)

## Known Limitations & Security Notice
- Live Sentinel-2 L2A satellite imagery fetching requires configured Copernicus/Sentinel credentials; without credentials, manual farmer confirmation and synthetic test fixtures are supported without fabricating NDVI imagery.
- The current operational backend runs in local demonstration mode without user authentication or RBAC; add authentication/authorization before deploying on a public network.
