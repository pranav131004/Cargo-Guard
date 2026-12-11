// =============================================================================
// CargoGuard ESP32 settings - TEMPLATE
// =============================================================================
// 1. Copy this file to secrets.h (same folder).
// 2. Fill in your values in secrets.h.
// secrets.h is in .gitignore: never commit real Wi-Fi passwords or keys.
// =============================================================================
#pragma once

// Wi-Fi the ESP32 joins (2.4 GHz; must reach the laptop running the backend)
#define WIFI_SSID      "YOUR_WIFI_NAME"
#define WIFI_PASSWORD  "YOUR_WIFI_PASSWORD"

// Backend address as seen from the ESP32: the laptop's IP on that Wi-Fi
// (Windows: `ipconfig` -> IPv4 Address), port 8000, http:// only, no path.
// The backend must run with: uvicorn app.main:app --host 0.0.0.0 --port 8000
#define API_BASE_URL   "http://YOUR_LAPTOP_IP:8000"

// Same value as DEVICE_API_KEY in cargoguard-backend/.env
#define DEVICE_API_KEY "YOUR_DEVICE_API_KEY"

// Must match a device registered in CargoGuard (POST /containers/devices)
#define DEVICE_ID      "ESP32-01"

// Optional: container number (e.g. "CONT-001"). Leave "" to let the backend
// use the container the device is registered to.
#define CONTAINER_ID   ""

// Optional tuning (defaults shown):
// #define POST_INTERVAL_MS   0      // 0 = every reading (1/s); e.g. 10000 = ~1 per 10 s (door changes: always at once)
// #define HTTP_TIMEOUT_MS    4000
// #define UNTIMED_MAX_AGE_MS 3000   // readings without NTP time older than this are not sent
// #define STATUS_LED_PIN     2      // -1 = no LED
