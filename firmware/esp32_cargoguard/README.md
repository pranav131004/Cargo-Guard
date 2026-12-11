# CargoGuard ESP32 firmware (Phase 3: Wi-Fi gateway)

The ESP32 receives the Arduino Uno's sensor JSON on **Serial2** and sends each
reading over Wi-Fi to the CargoGuard backend:

```
Arduino Uno --(SoftwareSerial TX D11, 9600)--> ESP32 GPIO16 (RX2) --Wi-Fi--> POST /sensors/device-readings
   DHT22, MPU6050, GPS, door switch                                            (FastAPI, X-Device-Key)
```

The Arduino sketch is **not changed**. The original receiver behaviour is kept:
the same start-up banner, and every line received is printed between
`========== RECEIVED DATA ==========` markers on the Serial Monitor.

> **Status:** compiled and tested on a PC against simulated ESP32 hardware
> (see *Tests*). The ESP32-to-FastAPI link still has to be tested on the real
> board. Until then, treat hardware integration as **not yet verified**.

## Files

| File | What it is |
|---|---|
| `esp32_cargoguard.ino` | The sketch: Serial2 receiver, Wi-Fi, NTP time, HTTP POST, retries |
| `cargoguard_core.h/.cpp` | Parsing, validation, request body, queue, retry rules (plain C++, unit-tested) |
| `secrets.example.h` | Template for your Wi-Fi, backend address, device key and device id |
| `secrets.h` | **Your copy, never committed** (in `.gitignore`) |
| `test/` | PC tests (ignored by the Arduino IDE) |

## What it does

- **Validates every line** before sending. Malformed JSON (for example a line cut short by
  lost bytes), out-of-range values (same limits as the backend) and boot text
  are printed and skipped with a reason: `[PARSE] skipped (MALFORMED_JSON): ...`.
- **Forwards the Arduino's values unchanged** and adds `device_id` (plus
  `container_id` if set) and `recorded_at` once the clock is set.
  `"gps_valid": false` with `null` latitude/longitude is forwarded as is: the backend ignores
  the position and keeps the last valid one.
- **Wi-Fi drops:** the serial receiver keeps running. Reconnection is
  retried after 10 s, 20 s, then every 30 s. The on-board LED (GPIO 2) is on while
  connected.
- **Backend unreachable or erroring (no connection, timeout, 5xx):** up to 20
  readings wait in memory and are retried after 2, 4, 8, 16 s, and then every 30 s. When more readings
  arrive, the oldest waiting one is dropped.
- **Backend rejects a reading (401, 404, 409, 422):** it is logged with a hint and
  dropped, because sending it again would fail the same way.
- **Time stamps:** the ESP32 gets UTC time from NTP (`pool.ntp.org`) after Wi-Fi
  connects. Before that, readings carry no `recorded_at` and the backend uses its
  own time. Such a reading is only sent while fresh (≤ 3 s), so an old reading is
  never stored with the wrong time.
- **Door changes** are sent at once.
- **Every reading is sent** by default (1 per second ≈ 86,400 rows per day). For long
  runs, set `POST_INTERVAL_MS` (for example `10000` for one reading every 10 s). Door changes still go
  out immediately.

Serial Monitor tags: `[CONFIG]`, `[WIFI]`, `[TIME]`, `[PARSE]`, `[QUEUE]`,
`[DOOR]`, `[API] <code>: <hint>`, `[STATS]` (every 60 s).

## Setup (laptop, Windows)

1. **Arduino IDE → Boards Manager:** install **esp32 by Espressif Systems**
   (2.x or 3.x). No extra libraries are needed.
2. **Settings:** in this folder, copy `secrets.example.h` to `secrets.h` and fill in:
   - `WIFI_SSID` / `WIFI_PASSWORD`: a **2.4 GHz** network (a phone hotspot works).
   - `API_BASE_URL`: `http://<laptop IP>:8000`. Get the IP with `ipconfig`
     (IPv4 Address of the Wi-Fi adapter on that same network). Not
     `localhost` or `127.0.0.1`: that would point to the ESP32 itself. Use `http://` only.
   - `DEVICE_API_KEY`: the same value as `DEVICE_API_KEY` in `cargoguard-backend\.env`.
   - `DEVICE_ID`: for example `ESP32-01`. It must be registered in CargoGuard (step 4).
   - `CONTAINER_ID`: leave `""` to use the container the device is registered to.
3. **Start the backend so the ESP32 can reach it:**
   ```powershell
   cd "C:\Cargo Guard\cargoguard-backend"
   .\.venv\Scripts\activate
   uvicorn app.main:app --host 0.0.0.0 --port 8000
   ```
   If Windows Firewall asks, allow Python on **private networks**. Check from your phone
   (on the same Wi-Fi): `http://<laptop IP>:8000/docs` should open.
4. **Register the device and link it** (once, as an officer in `/docs`):
   - `POST /containers/devices` with `{"device_id": "ESP32-01", "container_id": "<container UUID>"}`
   - the container needs an **active shipment**: `POST /containers/{container_id}/assign` with `{"shipment_id": "<UUID>"}`
   - `migration_sensor_imu.sql` must already be applied (Phase 2).
5. **Upload:** Tools → Board → **ESP32 Dev Module**, choose the COM port, Upload.
   (If upload hangs on "Connecting...", hold the BOOT button.) Disconnect the
   Arduino TX → GPIO16 wire while uploading if the upload fails.
6. **Serial Monitor at 9600 baud.** Expected:
   ```
   CARGOGUARD ESP32 RECEIVER
   [CONFIG] device ESP32-01, sending to http://192.168.1.50:8000/sensors/device-readings
   Waiting for Arduino sensor data...
   [WIFI] connecting to "MyWifi" (attempt 1)
   [WIFI] connected, IP 192.168.1.77, signal -58 dBm
   ========== RECEIVED DATA ==========
   {"temperature":28.30, ...}
   ===================================
   [API] 201: stored by CargoGuard
   ```
7. **Check in CargoGuard:** `GET /containers/{id}/digital-twin` should show
   `device_status: ONLINE` and the latest reading.

## Error codes in `[API]`

| Code | Meaning | What to do |
|---|---|---|
| 201 | stored | nothing to do |
| -1 (connection refused) | backend not reachable | wrong IP, backend not running, missing `--host 0.0.0.0`, firewall, different Wi-Fi |
| -11 (read timeout) | backend too slow | retried automatically |
| 401 | wrong `DEVICE_API_KEY` | make `secrets.h` match `.env` |
| 404 | device not registered / container not found | step 4 |
| 409 | device not linked to a container, or container has no active shipment | step 4 |
| 422 | values rejected | see the response printed after it |
| 503 | backend has no `DEVICE_API_KEY` set | set it in `.env`, restart uvicorn (retried automatically) |

## Wiring reminder

Arduino D11 (TX, 5 V) → **voltage divider** → ESP32 GPIO16 (RX2, 3.3 V).
**Common GND** between the Arduino and ESP32. GPIO17 (TX2) is not used.

## Known limits

- HTTP only (no TLS). This is fine on a local network for the demo; use HTTPS for a real deployment.
- While a request is in progress (normally under 0.2 s, at most ~8 s if the backend hangs),
  incoming lines wait in a 2 KB UART buffer. Their time stamp is taken when they
  are read, so in that case it can be up to a few seconds late.
- The waiting queue is in RAM: readings that were not sent yet are lost if the ESP32 restarts.

## Tests (no ESP32 needed)

```bash
bash firmware/esp32_cargoguard/test/run_tests.sh        # Linux / macOS / WSL / Git Bash with g++
```

This runs unit tests of the core (parser, payload, queue, retry rules), then runs the
**real sketch** against simulated Serial2, Wi-Fi, NTP and backend: boot banner, malformed
lines, Wi-Fi down at boot or mid-run, long outages, 500/422/401/timeouts, a slow
backend, door changes, thinning with Arduino timing jitter, `millis()` rollover, and
missing or invalid settings. It also writes `test/golden_payloads.json`, the exact
bodies the firmware sends. The backend test
`cargoguard-backend/tests/test_firmware_contract.py` replays those bodies against the
real endpoint. If the firmware's output changes, run with `--update-golden`, then run
the backend tests.
