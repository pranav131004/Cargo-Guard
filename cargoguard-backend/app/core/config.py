from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str
    jwt_secret: str
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 1440
    upload_dir: str = "./uploads"
    frontend_origin: str = "http://localhost:5173"

    # ESP32 sensor devices send readings with this key in the X-Device-Key
    # header (POST /sensors/device-readings). Empty = endpoint switched off.
    device_api_key: str = ""

    # Supabase Storage — used to store uploaded X-ray images instead of
    # the local ./uploads folder. supabase_service_key must be the
    # service_role key (Project Settings -> API), not the anon key,
    # since uploads happen server-side.
    supabase_url: str = ""
    supabase_service_key: str = ""
    supabase_storage_bucket: str = "xray-scans"

    # YOLOv8 detection (real model, weights are NOT stored in Git).
    # yolo_model_path: full path to a COPY of your trained .pt file.
    # yolo_device: "" = auto (GPU if available), or "cpu", or "0" for first GPU.
    yolo_model_path: str = ""
    yolo_conf_threshold: float = 0.25
    yolo_iou_threshold: float = 0.45
    yolo_img_size: int = 640
    yolo_device: str = ""

    # Model 2: general cargo items (phones, laptops, tablets, power banks,
    # liquids, lighters...). Runs ALONGSIDE the YOLO model above, never
    # instead of it. Used only for invoice matching: it never changes the
    # risk score, the verdict or the prohibited-item screening.
    # cargo_model_path: full path to the Model 2 .pt file. Empty = Model 2 off.
    # cargo_model_name: name shown to officers, e.g.
    #   "LDXray YOLOv8 (fine-tuned, 6 classes)".
    cargo_model_path: str = ""
    cargo_model_name: str = ""
    cargo_model_conf_threshold: float = 0.25
    # Model 2 detections below this are listed as low_confidence and never
    # used to claim a match or an undeclared item.
    invoice_cargo_min_confidence: float = 0.5

    # Final screening verdict (SAFE / SUSPICIOUS / MANUAL_INSPECTION).
    # A prohibited item at or above this confidence makes the scan SUSPICIOUS;
    # below it (but still detected) the scan goes to MANUAL_INSPECTION.
    verdict_suspicious_confidence: float = 0.5

    # SSIM comparison with a reference scan (Ram's ssim-module).
    # The reference is an image sent with the upload; else, for a
    # DESTINATION_INSPECTION scan, the shipment's first baseline scan; else
    # (scan without a stage) the shipment's earliest earlier scan.
    # Set ssim_enabled=false to skip it.
    ssim_enabled: bool = True
    ssim_diff_threshold: int = 50
    ssim_min_area: int = 100

    # In-transit sensor event analysis (GET /shipments/{id}/sensor-events).
    # Readings outside these limits become events for the officer.
    # Events are evidence only; tune the limits to your sensors.
    sensor_temp_min_c: float = 0.0
    sensor_temp_max_c: float = 45.0
    sensor_humidity_max_percent: float = 85.0
    # Tilt in degrees from the MPU6050 (a 1/0 tilt switch never passes 15)
    sensor_tilt_max: float = 15.0
    # Vibration: when calculated by the backend from raw MPU6050 values it is
    # | |a| - 1 g | in m/s^2 (see sensor_imu.py). Older devices that send a
    # ready-made "vibration" value use their own unit (check that firmware).
    sensor_vibration_max: float = 2.0
    # No reading for longer than this -> DATA_GAP event
    sensor_data_gap_minutes: float = 30.0
    # Staying within sensor_stop_radius_m for longer than this -> LONG_STOP
    sensor_stop_minutes: float = 60.0
    sensor_stop_radius_m: float = 200.0
    # Detect and store sensor events after every new reading
    # (POST /shipments/{id}/sensor-events/process does the same on demand).
    sensor_events_auto_process: bool = True
    # ...but at most once per shipment in this many seconds, because each run
    # reads all of the shipment's readings. A reading that opens or closes the
    # door is always processed at once. 0 = after every reading.
    sensor_events_min_interval_seconds: float = 30.0

    # Raw MPU6050 processing (app/services/sensor_imu.py). Accelerometer in
    # m/s^2. These are STARTING POINTS: calibrate them with your own
    # stationary readings (see README "MPU6050 calibration").
    # Direction of gravity, in sensor axes, when the container stands
    # normally ("x,y,z"; only the direction matters). Default: z axis up.
    sensor_imu_rest_vector: str = "0,0,1"
    # Tilt is only calculated when |a| is within this many m/s^2 of 1 g;
    # otherwise the sensor is accelerating and the gravity direction (and so
    # the tilt) cannot be read from one sample.
    sensor_imu_static_tolerance_ms2: float = 1.5
    # |a| below this (m/s^2) is not plausible for a container on the ground
    # (sensor fault / free fall): vibration and tilt are not calculated.
    sensor_imu_min_magnitude_ms2: float = 2.0
    # HIGH_VIBRATION / HIGH_TILT from backend-calculated values need this many
    # back-to-back readings over the limit, so one bump is not an event.
    # (Values sent ready-made by older devices keep the old rule: 1 reading.)
    sensor_imu_min_consecutive: int = 3

    # Device status in the Digital Twin, from the time since the device was
    # last seen: ONLINE up to device_online_seconds, STALE up to
    # device_offline_seconds, OFFLINE after that (or never seen).
    device_online_seconds: int = 60
    device_offline_seconds: int = 300
    # Sensor events shown in GET /containers/{id}/digital-twin
    digital_twin_recent_events: int = 10

    # Database connections this backend may hold (PostgreSQL only). Keep
    # pool + overflow below the Supabase pooler limit (15 in session mode), so
    # another client or a reloading server still finds a free connection.
    db_pool_size: int = 5
    db_max_overflow: int = 5
    db_pool_timeout_seconds: int = 30
    # Give up connecting to the database after this many seconds (PostgreSQL),
    # so a lost internet connection fails fast instead of hanging requests.
    db_connect_timeout_seconds: int = 10

    # Combined lifecycle assessment (GET /shipments/{id}/inspection-report):
    # baseline vs destination SSIM similarity (%) below this is an X-ray change.
    lifecycle_ssim_review_below: float = 90.0

    # Invoice vs X-ray comparison (extra information only; it never
    # changes the risk score or verdict). YOLO detections below this
    # confidence are listed as low_confidence and never used to claim
    # a match or an undeclared item.
    invoice_yolo_min_confidence: float = 0.5
    # Invoice line weights vs shipment declared weight: allowed difference.
    invoice_weight_tolerance: float = 0.10

    # Gayatri's Invoice AI (PaddleOCR + Gemini). Used only by
    # POST /shipments/{id}/invoice/upload. The key can also be set in the
    # repo-root .env, which invoice_ai reads itself. Never commit it.
    gemini_api_key: str = ""
    gemini_model: str = ""
    invoice_upload_max_mb: int = 15

    class Config:
        env_file = ".env"


settings = Settings()
