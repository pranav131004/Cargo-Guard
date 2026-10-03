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

## Setting up Supabase Storage (for uploaded X-ray images)

Uploaded X-rays are stored in a Supabase Storage bucket, not on local disk.

1. In your Supabase project, go to **Storage** and create a new bucket named
   `xray-scans` (or any name — just set `SUPABASE_STORAGE_BUCKET` to match).
2. Make the bucket **public** (simplest option, used by `get_public_url()` in
   `storage_service.py`), or keep it private and switch that function to
   `create_signed_url()` instead if you need access control.
3. In **Project Settings -> API**, copy the **Project URL** and the
   **service_role key** (not the anon/public key — this runs server-side and
   needs upload permission).
4. Add these to your `.env`:
   ```
   SUPABASE_URL=https://your-project-ref.supabase.co
   SUPABASE_SERVICE_KEY=your-service-role-key
   SUPABASE_STORAGE_BUCKET=xray-scans
   ```

**Fallback behavior:** if `SUPABASE_URL` / `SUPABASE_SERVICE_KEY` are left empty,
uploads automatically fall back to saving on local disk under `./uploads` (the
original behavior) so the app still works before Storage is configured. Nothing
else needs to change — `upload_scan` in `scans.py` doesn't care which path it
gets back.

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