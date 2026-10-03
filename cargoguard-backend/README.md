# CargoGuard Backend

FastAPI backend for the CargoGuard customs inspection system.

## What's implemented

- **Auth**: register / login / me — JWT-based (`/auth/*`)
- **Shipments**: create + list + get declared cargo info (`/shipments/*`)
- **Scans**: upload X-ray image → detect items → assess risk → return full result (`/scans/*`)
- **Dashboard**: summary stats for the officer dashboard (`/dashboard/summary`)
- **History**: record and list inspection decisions (`/inspections`, `/history`)

Detection is currently **mocked** (`app/services/detection_service.py`) since the YOLOv8
model isn't trained yet. It returns realistic random detections so the whole pipeline
(upload → detect → cross-check → risk score → dashboard) works end-to-end today.
The risk engine (`app/services/risk_engine.py`) is real, simple, rule-based logic —
not mocked — so risk scores respond meaningfully to whatever the detector returns.

## Setup

1. Create a Supabase project (or any Postgres instance).
2. Run `schema.sql` in the Supabase SQL editor (or `psql`) to create tables.
3. Copy `.env.example` to `.env` and fill in your `DATABASE_URL` and a random `JWT_SECRET`.
4. Install dependencies:
   ```
   pip install -r requirements.txt
   ```
5. Run the server:
   ```
   uvicorn app.main:app --reload
   ```
6. Open http://localhost:8000/docs for interactive Swagger API docs — this is the
   fastest way to test endpoints and see exact request/response shapes for the
   frontend team to match.

## Swapping in the real YOLOv8 model later

Only one file needs to change: `app/services/detection_service.py`.
Replace the body of `run_detection()` with real inference. Every router and the
risk engine only depend on the function's return shape (list of dicts with
`item_label`, `confidence`, `bbox_x/y/width/height`, `is_prohibited`), so nothing
downstream breaks.

## Folder structure

```
app/
  core/         # config, JWT security, auth dependency
  models/       # SQLAlchemy ORM models (mirrors schema.sql)
  schemas/      # Pydantic request/response shapes
  routers/      # auth, shipments, scans, dashboard, history
  services/     # detection_service (mock YOLOv8), risk_engine
  database.py
  main.py
schema.sql       # run this in Supabase to create tables
requirements.txt
.env.example
```
