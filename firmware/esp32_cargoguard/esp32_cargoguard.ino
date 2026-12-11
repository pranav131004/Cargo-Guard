// =============================================================================
// CargoGuard ESP32 - sensor gateway
// =============================================================================
// Receives the Arduino Uno's JSON lines on Serial2 (GPIO16 RX2, 9600 baud),
// prints them exactly like the original receiver sketch, validates them, and
// sends them over Wi-Fi to the CargoGuard backend:
//
//     POST <API_BASE_URL>/sensors/device-readings
//     X-Device-Key: <DEVICE_API_KEY>
//     {"device_id": "...", "temperature": ..., "ax": ..., ..., "recorded_at": "..."}
//
// - No extra libraries: only the ESP32 board package (WiFi, HTTPClient, time).
// - Wi-Fi, server address, device key and device id live in secrets.h
//   (NOT committed; copy secrets.example.h).
// - Never blocks the serial receiver while Wi-Fi reconnects.
// - Malformed / out-of-range lines are skipped (and logged), never sent.
// - While the backend is unreachable, up to 20 readings wait in memory and are
//   retried with increasing delays. Readings are time-stamped once the ESP32
//   has internet time (NTP); a reading WITHOUT a time stamp is only sent while
//   it is fresh, so the backend never records it at the wrong time.
// - By default every reading is sent (the Arduino sends one per second). With
//   POST_INTERVAL_MS set, readings are thinned out; door changes are always
//   sent immediately.
// =============================================================================
#include <WiFi.h>
#include <HTTPClient.h>
#include <time.h>

#include "cargoguard_core.h"

#if __has_include("secrets.h")
#include "secrets.h"
#else
#error "secrets.h missing: copy secrets.example.h to secrets.h and fill in your Wi-Fi and backend details"
#endif

// ---- optional settings (override them in secrets.h) -------------------------
#ifndef CONTAINER_ID
#define CONTAINER_ID ""            // "" = backend uses the device's registered container
#endif
#ifndef POST_INTERVAL_MS
#define POST_INTERVAL_MS 0         // 0 = send every reading (Arduino sends 1 per second);
#endif                             // e.g. 10000 = one reading per ~10 s (door changes: immediately)
#ifndef HTTP_TIMEOUT_MS
#define HTTP_TIMEOUT_MS 4000
#endif
#ifndef UNTIMED_MAX_AGE_MS
#define UNTIMED_MAX_AGE_MS 3000    // readings without NTP time older than this are not sent
#endif
#ifndef STATUS_LED_PIN
#define STATUS_LED_PIN 2           // on-board LED: on = Wi-Fi connected; -1 = no LED
#endif
#ifndef NTP_SERVER_1
#define NTP_SERVER_1 "pool.ntp.org"
#endif
#ifndef NTP_SERVER_2
#define NTP_SERVER_2 "time.google.com"
#endif
#ifndef STATS_INTERVAL_MS
#define STATS_INTERVAL_MS 60000
#endif

#define RXD2 16
#define TXD2 17

static const char* SENSOR_PATH = "/sensors/device-readings";
static const long long MIN_VALID_EPOCH = 1700000000LL;  // Nov 2023: earlier = clock not set

static cg::LineAssembler assembler;
static cg::PayloadQueue queue;

static char apiUrl[192];
static bool configOk = false;
static bool wifiWasConnected = false;
static bool ntpStarted = false;
// Retry timing as "elapsed since X >= wait": safe across the millis() rollover
static uint32_t wifiAttempt = 0;
static uint32_t wifiTriedMs = 0;
static uint32_t wifiWaitMs = 0;   // 0 = try now
static uint32_t sendAttempt = 0;
static uint32_t sendFailedMs = 0;
static uint32_t sendWaitMs = 0;   // 0 = send now
static uint32_t lastQueuedMs = 0;
static bool queuedBefore = false;
static int lastDoor = cg::DOOR_NOT_SENT;
static uint32_t lastStatsMs = 0;

static struct {
  uint32_t lines, ok, malformed, sampledOut, sent, rejected, retries, staleDropped;
} stats = {0, 0, 0, 0, 0, 0, 0, 0};

static bool looksUnset(const char* s) { return s == nullptr || s[0] == '\0' || strstr(s, "YOUR_") != nullptr; }

static long long epochNow() {
  time_t t = time(nullptr);
  return (long long)t >= MIN_VALID_EPOCH ? (long long)t : 0;
}

static void setLed(bool on) {
#if STATUS_LED_PIN >= 0
  digitalWrite(STATUS_LED_PIN, on ? HIGH : LOW);
#else
  (void)on;
#endif
}

// ---------------------------------------------------------------------------
// configuration check (wrong settings never stop the serial receiver)
// ---------------------------------------------------------------------------
static bool checkConfig() {
  bool ok = true;
  if (looksUnset(WIFI_SSID)) { Serial.println("[CONFIG] WIFI_SSID is not set in secrets.h"); ok = false; }
  if (looksUnset(API_BASE_URL)) { Serial.println("[CONFIG] API_BASE_URL is not set in secrets.h"); ok = false; }
  else if (strncmp(API_BASE_URL, "http://", 7) != 0) {
    Serial.println("[CONFIG] API_BASE_URL must start with http:// (e.g. http://192.168.1.50:8000)");
    ok = false;
  }
  if (looksUnset(DEVICE_API_KEY)) { Serial.println("[CONFIG] DEVICE_API_KEY is not set in secrets.h"); ok = false; }
  if (!cg::isSafeId(DEVICE_ID)) {
    Serial.println("[CONFIG] DEVICE_ID must be 1-64 letters, digits, - _ . or :");
    ok = false;
  }
  if (CONTAINER_ID[0] != '\0' && !cg::isSafeId(CONTAINER_ID)) {
    Serial.println("[CONFIG] CONTAINER_ID must be empty or 1-64 letters, digits, - _ . or :");
    ok = false;
  }
  if (ok) {
    size_t baseLen = strlen(API_BASE_URL);
    while (baseLen > 0 && API_BASE_URL[baseLen - 1] == '/') --baseLen;  // no double slash
    int n = snprintf(apiUrl, sizeof(apiUrl), "%.*s%s", (int)baseLen, API_BASE_URL, SENSOR_PATH);
    if (n <= 0 || (size_t)n >= sizeof(apiUrl)) {
      Serial.println("[CONFIG] API_BASE_URL is too long");
      ok = false;
    }
  }
  if (!ok) Serial.println("[CONFIG] Not sending to CargoGuard until secrets.h is fixed (receiver keeps running).");
  return ok;
}

// ---------------------------------------------------------------------------
// Serial2 receiver (original behaviour preserved: every line is printed)
// ---------------------------------------------------------------------------
static void handleLine(const char* line, uint32_t now) {
  ++stats.lines;
  Serial.println();
  Serial.println("========== RECEIVED DATA ==========");
  Serial.println(line);
  Serial.println("===================================");

  cg::Reading reading;
  char err[96];
  cg::ParseResult result = cg::parseReading(line, reading, err, sizeof(err));
  if (result != cg::PARSE_OK) {
    ++stats.malformed;
    Serial.printf("[PARSE] skipped (%s): %s\n", cg::parseResultName(result), err);
    return;
  }
  ++stats.ok;

  bool knownDoor = reading.door == cg::DOOR_OPEN || reading.door == cg::DOOR_CLOSED;
  bool doorChanged = knownDoor && reading.door != lastDoor;
  if (knownDoor) lastDoor = reading.door;

  if (!configOk) return;
  // Thinning (only if POST_INTERVAL_MS > 0). 300 ms tolerance: the Arduino's
  // lines are not exactly 1000 ms apart, and without it every 10 s interval
  // would sometimes become 11 s.
  const uint32_t minGapMs = POST_INTERVAL_MS > 300 ? (uint32_t)POST_INTERVAL_MS - 300 : 0;
  if (POST_INTERVAL_MS > 0 && !doorChanged && queuedBefore && (now - lastQueuedMs) < minGapMs) {
    ++stats.sampledOut;
    return;
  }

  char body[cg::MAX_PAYLOAD];
  long long epoch = epochNow();
  size_t len = cg::buildPayload(reading, DEVICE_ID, CONTAINER_ID, epoch, body, sizeof(body));
  if (len == 0) {
    Serial.println("[PAYLOAD] could not build the request body (skipped)");
    return;
  }
  if (queue.push(body, len, now, epoch > 0)) {
    Serial.println("[QUEUE] full: oldest waiting reading dropped");
  }
  lastQueuedMs = now;
  queuedBefore = true;
  if (doorChanged) {
    Serial.printf("[DOOR] %s: sending now\n", reading.door == cg::DOOR_OPEN ? "OPEN" : "CLOSED");
  }
}

static void readSerial(uint32_t now) {
  // Drain everything waiting (bounded by the 2 KB UART buffer) before any
  // HTTP request, so the buffer has room while the request runs.
  int budget = 4096;
  while (budget-- > 0 && Serial2.available() > 0) {
    char c = (char)Serial2.read();
    if (assembler.feed(c)) handleLine(assembler.line(), now);
  }
}

// ---------------------------------------------------------------------------
// Wi-Fi (non-blocking, increasing retry delay)
// ---------------------------------------------------------------------------
static void maintainWifi(uint32_t now) {
  if (WiFi.status() == WL_CONNECTED) {
    if (!wifiWasConnected) {
      wifiWasConnected = true;
      wifiAttempt = 0;
      setLed(true);
      Serial.printf("[WIFI] connected, IP %s, signal %d dBm\n",
                    WiFi.localIP().toString().c_str(), (int)WiFi.RSSI());
      if (!ntpStarted) {
        configTime(0, 0, NTP_SERVER_1, NTP_SERVER_2);  // UTC
        ntpStarted = true;
        Serial.println("[TIME] syncing with NTP (readings are time-stamped once synced)");
      }
    }
    return;
  }
  if (wifiWasConnected) {
    wifiWasConnected = false;
    setLed(false);
    wifiWaitMs = 0;  // try again straight away
    Serial.println("[WIFI] disconnected: readings wait in memory, receiver keeps running");
  }
  if (!configOk || (now - wifiTriedMs) < wifiWaitMs) return;
  Serial.printf("[WIFI] connecting to \"%s\" (attempt %lu)\n", WIFI_SSID, (unsigned long)(wifiAttempt + 1));
  WiFi.disconnect();
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  wifiTriedMs = now;
  wifiWaitMs = cg::backoffMs(wifiAttempt++, 10000, 30000);
}

// ---------------------------------------------------------------------------
// HTTP POST
// ---------------------------------------------------------------------------
static int postReading(const char* body, size_t len, char* response, size_t responseSize) {
  WiFiClient client;
  HTTPClient http;
  http.setConnectTimeout(HTTP_TIMEOUT_MS);
  http.setTimeout(HTTP_TIMEOUT_MS);
  if (!http.begin(client, apiUrl)) {
    snprintf(response, responseSize, "%s", "could not start HTTP request");
    return -1;
  }
  http.addHeader("Content-Type", "application/json");
  http.addHeader("X-Device-Key", DEVICE_API_KEY);
  int code = http.POST((uint8_t*)body, len);
  if (code > 0) {
    String text = http.getString();
    snprintf(response, responseSize, "%s", text.c_str());
  } else {
    snprintf(response, responseSize, "%s", HTTPClient::errorToString(code).c_str());
  }
  http.end();
  return code;
}

static void sendNext(uint32_t now) {
  if (queue.empty() || WiFi.status() != WL_CONNECTED) return;
  if (sendWaitMs > 0 && (now - sendFailedMs) < sendWaitMs) return;

  const cg::QueuedPayload* item = queue.front();
  if (!item->timed && (now - item->createdMs) > (uint32_t)UNTIMED_MAX_AGE_MS) {
    ++stats.staleDropped;
    queue.pop();
    Serial.println("[QUEUE] dropped a reading without a time stamp: too old to send "
                   "(the backend would record the wrong time)");
    return;
  }

  char response[200];
  int code = postReading(item->body, item->len, response, sizeof(response));
  now = millis();  // a request can take seconds: schedule from when it ended
  cg::SendAction action = cg::classifyHttp(code);
  Serial.printf("[API] %d: %s\n", code, cg::httpHint(code));

  if (action == cg::SEND_OK) {
    ++stats.sent;
    queue.pop();
    sendAttempt = 0;
    sendWaitMs = 0;
  } else if (action == cg::SEND_DROP) {
    ++stats.rejected;
    Serial.printf("[API] response: %s\n", response);
    queue.pop();  // the backend would reject it again
    sendAttempt = 0;
    sendWaitMs = 0;
  } else {
    ++stats.retries;
    uint32_t wait = cg::backoffMs(sendAttempt++, 2000, 30000);
    sendFailedMs = now;
    sendWaitMs = wait;
    Serial.printf("[API] %s - retrying in %lu s (%u waiting)\n", response,
                  (unsigned long)(wait / 1000), (unsigned)queue.size());
  }
}

static void printStats(uint32_t now) {
  if ((now - lastStatsMs) < (uint32_t)STATS_INTERVAL_MS) return;
  lastStatsMs = now;
  Serial.printf("[STATS] lines=%lu ok=%lu malformed=%lu overflow=%lu thinned=%lu sent=%lu rejected=%lu "
                "retries=%lu waiting=%u dropped=%lu stale=%lu wifi=%s time=%s\n",
                (unsigned long)stats.lines, (unsigned long)stats.ok, (unsigned long)stats.malformed,
                (unsigned long)assembler.overflows(), (unsigned long)stats.sampledOut, (unsigned long)stats.sent,
                (unsigned long)stats.rejected, (unsigned long)stats.retries, (unsigned)queue.size(),
                (unsigned long)queue.dropped(), (unsigned long)stats.staleDropped,
                WiFi.status() == WL_CONNECTED ? "connected" : "down",
                epochNow() > 0 ? "synced" : "not synced");
}

// ---------------------------------------------------------------------------
void setup() {
  Serial.begin(9600);

  // Bigger receive buffer so lines are not lost while an HTTP request runs
  Serial2.setRxBufferSize(2048);
  Serial2.begin(9600, SERIAL_8N1, RXD2, TXD2);

#if STATUS_LED_PIN >= 0
  pinMode(STATUS_LED_PIN, OUTPUT);
  setLed(false);
#endif

  Serial.println();
  Serial.println("================================");
  Serial.println("CARGOGUARD ESP32 RECEIVER");
  Serial.println("================================");

  configOk = checkConfig();
  if (configOk) {
    Serial.printf("[CONFIG] device %s, sending to %s\n", DEVICE_ID, apiUrl);
    WiFi.mode(WIFI_STA);
    WiFi.setAutoReconnect(true);
  }

  Serial.println("Waiting for Arduino sensor data...");
}

void loop() {
  uint32_t now = millis();
  readSerial(now);
  maintainWifi(now);
  sendNext(millis());
  printStats(millis());
  delay(1);
}
