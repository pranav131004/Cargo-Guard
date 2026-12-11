// Test-only settings for the simulator (copied in as secrets.h at build time).
// Fake values: no real network or key.
#pragma once
#define WIFI_SSID      "SimNet"
#define WIFI_PASSWORD  "sim-password"
#define API_BASE_URL   SIM_API_BASE_URL
#define DEVICE_API_KEY "sim-device-key"
#define DEVICE_ID      "ESP32-01"
#ifdef SIM_CONTAINER_ID
#define CONTAINER_ID   SIM_CONTAINER_ID
#endif
