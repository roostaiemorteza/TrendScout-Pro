# TrendScout Pro

TrendScout Pro helps marketplace sellers understand contribution profitability and explore pricing decisions across products. It models purchase, shipping, packaging and other costs alongside VAT and marketplace commission.

The application supports spreadsheet import and validation, product profitability analysis, individual and batch price recommendations, scenario comparison, and Excel reports. The public demo uses 56 fictional products and is read-only: uploads, edits, saved scenarios and settings changes are disabled. Calculations and scenario comparisons remain available without storing visitor data.

**Live demo:** [trendscout-pro.onrender.com](https://trendscout-pro.onrender.com/) — Explore synthetic data in a read-only demo with pricing, scenario comparison, and Excel reports.

![Dashboard](docs/images/1440-dashboard-viewport.png)
![Pricing](docs/images/1440-pricing.png)
![Scenario](docs/images/1440-scenario.png)
![Mobile dashboard](docs/images/360-dashboard-viewport.png)

## Architecture

```mermaid
flowchart LR
    UI[React and TypeScript] --> API[FastAPI API]
    API --> Engine[Decimal financial engine]
    API --> DB[SQLite]
    API --> XLSX[Excel import and reports]
    Demo[Synthetic demo data] --> DB
```

The demo initializes an isolated in-memory SQLite database. The backend enforces the read-only policy independently of the UI. Local mode supports a user-managed SQLite database. Frontend: React, Vite, TypeScript and Recharts. Backend: Python 3.12, FastAPI, SQLAlchemy and openpyxl.

## Pricing example

For synthetic product `DEMO-0005` with a 20% target margin, the existing calculation produces a suggested gross price of 487.85 TRY against a saved gross price of 360 TRY, an increase of 127.85 TRY. Results depend on the product inputs; no financial values are hardcoded in the application.

## Local installation

Python 3.12 and Node.js 22 are recommended. From the repository root:

```sh
python -m venv .venv
# Activate .venv using your shell's activation command
python -m pip install -r trendscout_pro/backend/requirements-dev.txt
cd trendscout_pro/frontend
npm ci
npm run build
cd ../..
```

To run the safe demo locally, set `TRENDSCOUT_DEMO=1` in your shell and run:

```sh
python -m uvicorn trendscout_pro.backend.app.main:app --host 127.0.0.1 --port 8001
```

Open `http://127.0.0.1:8001`. The health endpoint is `/health`. For local writable mode, set `TRENDSCOUT_DATABASE_PATH` to a new absolute path in a directory you control, unset `TRENDSCOUT_DEMO`, and initialize the schema before starting the same server command:

```sh
python -m alembic -c trendscout_pro/backend/alembic.ini upgrade head
```

Keep local writable mode bound to localhost and never point tests at an operational database.

## Tests

```sh
python -m pytest -q trendscout_pro/backend/tests trendscout_pro/tests
cd trendscout_pro/frontend
npm run typecheck
npm test
npm run build
```

The Playwright workflows require Chromium, a local frontend and a backend configured with an empty disposable migrated database. Set `TRENDSCOUT_E2E_DISPOSABLE_DB=1` only after verifying that isolation, then run `npm run test:e2e`. These workflows make changes and must never point at an operational database.

## Docker and Render

The root Dockerfile builds the frontend with Node 22 and runs FastAPI on Python 3.12. The image explicitly forces public demo mode at startup. Render can build it from the repository root using its Docker runtime. The included `render.yaml` specifies a free web service, `/health` and `TRENDSCOUT_DEMO=1`; the application binds `0.0.0.0` to the supplied `PORT`. No external database, disk, paid API or key is required. The live Render demo has been checked for health, synthetic read-only data, pricing, stateless scenarios, Excel reports, and rejection of write requests. Uploads, edits, and saved scenarios are unavailable in demo mode.

## Limitations

This is a synthetic, read-only portfolio demo, not a production service. It has bounded request sizes and concurrency but no distributed rate limiting or authentication. Free hosting can spin down and is subject to platform limits. Verify dependencies, security and the actual hosted image before sharing publicly. Python dependencies are version-ranged, not locked. No software license is granted by this README; third-party dependencies retain their own licenses. See [third-party notices](THIRD_PARTY_NOTICES.md) for the locally resolved dependency inventory and remaining attribution gaps.

Maintainer: Morteza Roostaie
