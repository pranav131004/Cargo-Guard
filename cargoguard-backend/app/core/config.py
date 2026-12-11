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
    #   "HiXray YOLOv8-L (pretrained stand-in)" or "LDXray YOLOv8-L (fine-tuned)".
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
    # Vibration in the unit the ESP32 sends (check your firmware)
    sensor_vibration_max: float = 2.0
    # No reading for longer than this -> DATA_GAP event
    sensor_data_gap_minutes: float = 30.0
    # Staying within sensor_stop_radius_m for longer than this -> LONG_STOP
    sensor_stop_minutes: float = 60.0
    sensor_stop_radius_m: float = 200.0
    # Detect and store sensor events after every new reading
    # (POST /shipments/{id}/sensor-events/process does the same on demand).
    sensor_events_auto_process: bool = True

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
