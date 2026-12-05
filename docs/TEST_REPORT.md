# Sasyachakra — Test & Verification Report

## 1. Backend Compilation & Automated Suite (`pytest`)
Command:
```powershell
cd C:\sasyachakra\backend
.\.venv\Scripts\python.exe -m compileall app
.\.venv\Scripts\python.exe -m pytest -p no:cacheprovider -v
```
- **Environment:** Isolated in-memory SQLite (`DATABASE_URL=sqlite://`) with mocked HTTPX external providers.
- **Result:** `22 passed in 21.78s` across:
  - `tests/test_crud_and_validation.py` (3 tests)
  - `tests/test_external_intelligence.py` (4 tests)
  - `tests/test_optimization_and_rescue.py` (8 tests)
  - `tests/test_regressions_and_progress.py` (7 tests)

## 2. Frontend Lint & Production Build
Commands:
```powershell
cd C:\sasyachakra\frontend
npm run lint
npm run build
```
- **Oxlint:** `0 errors` (15 React compiler warnings) across 25 files.
- **Vite Build:** `dist/` built cleanly in `1.16s` (2,884 modules transformed).

## 3. Live Full-Stack & Browser Verification (`http://localhost:5173/`)
- **Proxy Health (`GET /api/health`):** `200 OK` (`Supabase PostgreSQL`, `connection: successful`).
- **Landing & Marketing (`/`):** `farmland.jpg` hero, `#solution` forest-green grid, `#mission` section, and mobile layout (`390x844`) verified.
- **Command Centre (`/dashboard/*`):** All workspace & intelligence pages loaded with `0` JavaScript console errors and `0` HTTP `>= 400` network responses.
- **MILP Scheduling:** Plan v1 generated (`optimal`, `Validator Passed`, `3` cleared / `18,000 kg`, `1` incompatible maize unserved).
- **Rescue Simulation:** Baler A breakdown simulation computed `rescued` revision via Baler B (`+₹359.5`) with validated revised timeline without mutating Supabase records.
- **Benchmarks:** Nearest Compatible Buyer (`18,000 kg`, `₹41,146.71` net, `0.47 ms`), Earliest Deadline First (`18,000 kg`, `₹41,019.61` net, `0.27 ms`), Sasyachakra MILP (`18,000 kg`, `₹41,003.08` net, `1678.83 ms`), all `Passed` validation.
