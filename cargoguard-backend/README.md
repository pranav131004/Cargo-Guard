# CargoGuard Backend

FastAPI backend for the CargoGuard customs inspection system.

## What's implemented

- **Auth**: register / login / me — JWT-based (`/auth/*`)
- **Shipments**: create + list + get declared cargo info (`/shipments/*`)
- **Scans**: upload X-ray image → detect items → assess risk → return full result (`/scans/*`)
- **Dashboard**: summary stats for the officer dashboard (`/dashboard/summary`)
- **History**: record and list inspection decisions (`/inspections`, `/history`)

Detection uses the **real YOLOv8 model** (`app/services/detection_service.py`),
trained on OPIXray with 5 classes: `Folding_Knife`, `Multi-tool_Knife`, `Scissor`,
`Straight_Knife`, `Utility_Knife` (all treated as prohibited). The weights file is
**not** in Git; set `YOLO_MODEL_PATH` in `.env` (see below). If the weights are
missing, `POST /scans/upload` returns **503** with a clear message (no fake results).
The risk engine (`app/services/risk_engine.py`) is simple, rule-based logic.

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

## YOLOv8 model weights

1. Copy your trained weights (e.g. `last.pt` or the final `best.pt`) to a folder
   **outside** the repo. Never commit `.pt` files and never point this at the
   original training checkpoint in Google Drive; use a copy.
2. In `.env` set:
   ```
   YOLO_MODEL_PATH=C:\CargoGuard_models\yolo_copy.pt
   YOLO_CONF_THRESHOLD=0.25
   ```
3. Swapping to a newer checkpoint later = replace the file and restart the server.
   No code change needed.

Boxes are returned as **top-left** `bbox_x`, `bbox_y` plus `bbox_width`,
`bbox_height`, all normalised 0-1 (the format the DB and frontend expect).

Run the unit tests (no database or weights needed):
```
python -m pytest tests -v
```

## Model 2 (general cargo items)

Model 2 runs **next to** the YOLO model above, never instead of it.

- Model 1 (`YOLO_MODEL_PATH`, OPIXray): prohibited knives and scissors.
  Drives the risk score and the verdict, exactly as before.
- Model 2 (`CARGO_MODEL_PATH`): ordinary goods such as phones, laptops,
  tablets, power banks, liquids and lighters. Used **only** to check invoice
  lines. It never changes the risk score, the verdict or the
  baseline/destination diff. Invoice lines no model can see stay
  NEEDS_VERIFICATION ("not verified"), never "missing".

Setup:
1. Run `migration_cargo_model_runs.sql` once in the Supabase SQL editor
   (adds the new `cargo_model_runs` table; nothing existing changes).
2. In `.env` set:
   ```
   CARGO_MODEL_PATH=C:\CargoGuard_models\model2\cargo_model2_best.pt
   CARGO_MODEL_NAME=LDXray YOLOv8 (fine-tuned, 6 classes)
   ```
   Model 2 is YOLOv8 fine-tuned on an LDXray subset with 6 classes:
   Mobile_Phone, Powerbank, Laptop, Tablet, Liquid_Container,
   Nonmetallic_Lighter.
3. Restart the server. To swap in newer weights later, change both lines and
   restart. No code change: the categories Model 2 can check are read from
   the weights' own class names.

Leave `CARGO_MODEL_PATH` empty to switch Model 2 off. If its weights are
missing or broken, scans still upload; the response shows
`cargo_detections.status = "failed"` and matching uses YOLO only.

The scan response has a new `cargo_detections` field (Model 2 boxes, same box
format). `invoice_comparison.detection_sources` shows `["YOLO", "CARGO_MODEL"]`
when Model 2 ran.

## Folder structure

```
app/
  core/         # config, JWT security, auth dependency
  models/       # SQLAlchemy ORM models (mirrors schema.sql)
  schemas/      # Pydantic request/response shapes
  routers/      # auth, shipments, scans, dashboard, history
  services/     # detection_service (YOLOv8), risk_engine
  database.py
  main.py
schema.sql       # run this in Supabase to create tables
requirements.txt
.env.example
```
## ESP32 sensor readings

The ESP32 posts to `POST /sensors/device-readings` with no officer login.
It sends the shared key from `DEVICE_API_KEY` (backend `.env`) in the
`X-Device-Key` header.

Before first use on an existing database, run `migration_sensor_tilt.sql`
once in the Supabase SQL editor (it adds the `tilt` column).

```
POST /sensors/device-readings
X-Device-Key: <DEVICE_API_KEY>
Content-Type: application/json

{"container_id": "CONT-001", "device_id": "ESP32-01",
 "temperature": 24.5, "humidity": 60, "latitude": 19.07, "longitude": 72.87,
 "door_status": "CLOSED", "vibration": 0.2, "tilt": 3.5}
```

- `container_id` is the container number (or its UUID). The container must be
  registered and have an active shipment (the reading is linked to it).
- `device_id` is optional; if sent, it must be a registered IoT device of that container.
- Every sensor value is optional (a broken sensor can be left out), but at
  least one is needed. Missing ones are listed in `missing_fields`, and the
  reading is saved with `data_quality = "partial"`.
- `door_status` is `"OPEN"` or `"CLOSED"`. `tilt` can be degrees or `true`/`false`.
- Errors: 401 wrong key, 503 key not set on server, 404 unknown container/device,
  409 container has no active shipment, 422 bad or empty values.

### Actual hardware payload (Arduino Uno -> ESP32 -> backend)

Run `migration_sensor_imu.sql` once in the Supabase SQL editor **before**
starting this backend (it adds `accel_x/y/z`, `gyro_x/y/z`, `gps_valid` to
`sensor_readings`; rollback: `migration_sensor_imu_rollback.sql`).

The ESP32 forwards the Arduino JSON and adds its `device_id`:

```
POST /sensors/device-readings
X-Device-Key: <DEVICE_API_KEY>

{"device_id": "ESP32-01", "temperature": 28.3, "humidity": 63.2,
 "ax": 0.12, "ay": -0.05, "az": 9.79, "gx": -1.96, "gy": 0.40, "gz": 0.10,
 "door_status": "CLOSED", "gps_valid": false, "latitude": null, "longitude": null}
```

- `container_id` may be left out when the device is registered and linked to
  a container (`POST /containers/devices`); the reading goes to that
  container's active shipment. Unregistered device -> 404, device not linked
  and no `container_id` -> 409.
- Units: `ax/ay/az` m/s^2, `gx/gy/gz` deg/s, `door_status` OPEN/CLOSED/UNKNOWN.
- GPS: a position is used only with a fix (`gps_valid` not false), both
  coordinates, in range and not 0,0. Otherwise lat/lon are stored empty with
  `gps_valid=false` and the container keeps its last valid position.
- The response lists `missing_fields` and `notes` (why something was ignored).
- Older payloads (`vibration`, `tilt`, `container_id`) still work.

Vibration and tilt are calculated by the backend (`app/services/sensor_imu.py`):

```
|a|        = sqrt(ax^2 + ay^2 + az^2)                 (m/s^2)
vibration  = | |a| - 9.80665 |                        (m/s^2; 0 at rest)
tilt       = acos(a . r / (|a| |r|))                  (degrees; r = SENSOR_IMU_REST_VECTOR)
```

Tilt is not calculated while the sensor accelerates (vibration above
`SENSOR_IMU_STATIC_TOLERANCE_MS2`), and neither value when |a| is implausible
(< `SENSOR_IMU_MIN_MAGNITUDE_MS2`). HIGH_VIBRATION / HIGH_TILT from these
values need `SENSOR_IMU_MIN_CONSECUTIVE` readings in a row over the limit.

#### MPU6050 calibration (do this before trusting the limits)

1. Mount the sensor in the container, leave it completely still for 2 minutes
   with the ESP32 sending readings.
2. Average the stored values (Supabase SQL editor, read-only):
   ```sql
   SELECT avg(accel_x) ax, avg(accel_y) ay, avg(accel_z) az,
          avg(sqrt(accel_x^2 + accel_y^2 + accel_z^2)) magnitude,
          avg(vibration_level) vibration, count(*) n
   FROM sensor_readings
   WHERE device_id = 'ESP32-01' AND accel_x IS NOT NULL
     AND recorded_at > now() - interval '2 minutes';
   ```
3. `magnitude` should be close to 9.81. Put the averaged direction in `.env`,
   e.g. `SENSOR_IMU_REST_VECTOR=0.12,-0.05,9.79`, so tilt reads ~0 when upright.
4. The resting `vibration` is your noise floor: keep `SENSOR_VIBRATION_MAX`
   well above it.

`GET /containers/{id}/digital-twin` returns the stored twin fields unchanged
plus the live view: active shipment, latest reading (all sensors, raw
accelerometer/gyroscope, vibration, tilt, GPS validity), last known valid
location, device status ONLINE/STALE/OFFLINE (`DEVICE_ONLINE_SECONDS`,
`DEVICE_OFFLINE_SECONDS`), sensor data status and recent sensor events.

