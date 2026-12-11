// Runs the REAL esp32_cargoguard.ino on a PC against simulated hardware:
// Arduino sending a JSON line every second on Serial2, Wi-Fi that comes and
// goes, NTP, and a fake CargoGuard backend. Each scenario runs in its own
// process (the sketch keeps static state). Built by test/run_tests.sh.
#include <sys/wait.h>
#include <unistd.h>

#include <stdlib.h>

#include "Arduino.h"
#include "HTTPClient.h"

// ---- sketch entry points (compiled from the .ino) ---------------------------
void setup();
void loop();

// ---- simulated hardware state -----------------------------------------------
namespace sim {
uint64_t clockMs = 0;
uint32_t millisOffset = 0;
std::string serialOut;
std::deque<std::pair<uint64_t, std::string> > uartSchedule;
std::string uartBuffer;
size_t uartRxBufferSize = 256;  // ESP32 default
bool uartBufferSetBeforeBegin = false;
bool uartBegun = false;
unsigned long uartBaud = 0;
uint32_t uartConfig = 0;
int uartRx = -1, uartTx = -1;
bool wifiAvailable = true;
bool internetAvailable = true;
int ledPin = -1, ledState = 0;
std::vector<Request> requests;
std::function<Response(const Request&)> server;
int wifiBegins = 0;
std::string wifiSsid, wifiPassword;
bool wifiConnected = false;
uint64_t wifiConnectAt = 0;
int wifiMode = 0;
bool wifiAutoReconnect = false;
int httpConnectTimeout = 0, httpTimeout = 0, httpOpen = 0;
bool ntpConfigured = false, ntpSynced = false;
uint64_t ntpConfiguredAt = 0;
std::string ntpServer1;
const long long EPOCH_AT_BOOT = 1765539000LL;  // 2025-12-12T11:30:00Z
}  // namespace sim

UsbSerial Serial;
HardwareSerial Serial2;
WiFiClass WiFi;

void configTime(long, int, const char* s1, const char*) {
  sim::ntpConfigured = true;
  sim::ntpConfiguredAt = sim::clockMs;
  sim::ntpServer1 = s1;
}

time_t sim_time(time_t* out) {
  if (!sim::ntpSynced && sim::ntpConfigured && sim::internetAvailable && sim::wifiConnected &&
      sim::clockMs >= sim::ntpConfiguredAt + 2000) {
    sim::ntpSynced = true;
  }
  time_t t = sim::ntpSynced ? (time_t)(sim::EPOCH_AT_BOOT + (long long)(sim::clockMs / 1000))
                            : (time_t)(sim::clockMs / 1000);  // ESP32 before sync: seconds since boot
  if (out) *out = t;
  return t;
}

// ---- helpers ---------------------------------------------------------------
static int failures = 0, checks = 0;
#define CHECK(cond)                                                            \
  do {                                                                         \
    ++checks;                                                                  \
    if (!(cond)) {                                                             \
      ++failures;                                                              \
      printf("    FAIL line %d: %s\n", __LINE__, #cond);                       \
    }                                                                          \
  } while (0)

static inline sim::Response ok201(const sim::Request&) { return sim::Response{201, "{\"reading\":{}}", 120}; }

// The Arduino's line, formatted like its sketch (dtostrf / String(float, n)).
// gz carries the reading's index (i/1000) so tests can tell readings apart.
static inline std::string arduinoLine(int i, const char* door = "CLOSED", bool fix = false) {
  char buf[400];
  double t = 28.0 + (i % 10) * 0.1, h = 60.0 + (i % 7) * 0.5;
  if (fix) {
    snprintf(buf, sizeof(buf),
             "{\"temperature\":%.2f,\"humidity\":%.2f,\"ax\":%.3f,\"ay\":%.3f,\"az\":%.3f,"
             "\"gx\":%.3f,\"gy\":%.3f,\"gz\":%.3f,\"door_status\":\"%s\",\"gps_valid\":true,"
             "\"latitude\":%.6f,\"longitude\":%.6f}",
             t, h, 0.12, -0.05, 9.79, 0.13, -0.27, i / 1000.0, door, 18.520430 + i * 1e-5, 73.856743);
  } else {
    snprintf(buf, sizeof(buf),
             "{\"temperature\":%.2f,\"humidity\":%.2f,\"ax\":%.3f,\"ay\":%.3f,\"az\":%.3f,"
             "\"gx\":%.3f,\"gy\":%.3f,\"gz\":%.3f,\"door_status\":\"%s\",\"gps_valid\":false,"
             "\"latitude\":null,\"longitude\":null}",
             t, h, 0.12, -0.05, 9.79, 0.13, -0.27, i / 1000.0, door);
  }
  return buf;
}

// Arduino sends one line per second: line i arrives at startMs + i*1000.
static inline void arduinoSends(uint64_t startMs, int count, const char* door = "CLOSED") {
  for (int i = 0; i < count; ++i) sim::uartSchedule.push_back(std::make_pair(startMs + (uint64_t)i * 1000, arduinoLine(i, door) + "\r\n"));
}
static inline void sendAt(uint64_t at, const std::string& text) { sim::uartSchedule.push_back(std::make_pair(at, text + "\r\n")); }

static inline void runUntil(uint64_t t) {
  while (sim::clockMs < t) loop();
}

static inline size_t countOf(const std::string& hay, const std::string& needle) {
  size_t n = 0;
  for (size_t p = hay.find(needle); p != std::string::npos; p = hay.find(needle, p + 1)) ++n;
  return n;
}
static inline bool contains(const std::string& hay, const std::string& needle) { return hay.find(needle) != std::string::npos; }

// recorded_at -> epoch, or -1 if the body has none
static inline long long recordedAt(const std::string& body) {
  size_t p = body.find("\"recorded_at\":\"");
  if (p == std::string::npos) return -1;
  struct tm tmv;
  memset(&tmv, 0, sizeof(tmv));
  if (!strptime(body.c_str() + p + 15, "%Y-%m-%dT%H:%M:%SZ", &tmv)) return -2;
  return (long long)timegm(&tmv);
}
static inline std::string field(const std::string& body, const char* key) {
  std::string k = std::string("\"") + key + "\":";
  size_t p = body.find(k);
  if (p == std::string::npos) return "";
  p += k.size();
  size_t e = body.find_first_of(",}", p);
  return body.substr(p, e - p);
}

// index of the Arduino reading carried in a body (gz = i/1000), -1 if none
static inline int readingIndex(const std::string& body) {
  std::string gz = field(body, "gz");
  return gz.empty() ? -1 : (int)(atof(gz.c_str()) * 1000.0 + 0.5);
}

static const char* BLOCK = "========== RECEIVED DATA ==========";

// ---- scenarios ---------------------------------------------------------------
#ifndef SIM_VARIANT

static void boot_and_receiver() {
  sim::server = ok201;
  setup();
  const std::string& out = sim::serialOut;
  // original banner, same order
  size_t a = out.find("================================\r\nCARGOGUARD ESP32 RECEIVER\r\n================================");
  size_t b = out.find("Waiting for Arduino sensor data...");
  CHECK(a != std::string::npos);
  CHECK(b != std::string::npos && b > a);
  // UART exactly as the original receiver, bigger buffer set before begin()
  CHECK(sim::uartBaud == 9600 && sim::uartConfig == SERIAL_8N1);
  CHECK(sim::uartRx == 16 && sim::uartTx == 17);
  CHECK(sim::uartRxBufferSize >= 1024 && sim::uartBufferSetBeforeBegin);
  CHECK(sim::wifiMode == WIFI_STA && sim::wifiAutoReconnect);

  sendAt(300, "Arduino booting...");           // boot text: printed, not sent
  sendAt(800, arduinoLine(0));
  sendAt(1800, "{\"temperature\":28.3,\"humid");  // cut-off line (lost bytes)
  sendAt(2800, "{\"temperature\":999}");           // corrupted value
  sendAt(3800, arduinoLine(1));
  sendAt(4300, "");                                // empty line: ignored like before
  runUntil(8000);

  CHECK(countOf(out, BLOCK) == 5);  // every non-empty line printed, like the original sketch
  CHECK(contains(out, std::string(BLOCK) + "\r\nArduino booting...\r\n==================================="));
  CHECK(contains(out, std::string(BLOCK) + "\r\n" + arduinoLine(0) + "\r\n==================================="));
  CHECK(countOf(out, "[PARSE] skipped") == 3);
  CHECK(contains(out, "[PARSE] skipped (MALFORMED_JSON)"));
  CHECK(contains(out, "[PARSE] skipped (BAD_VALUE): temperature=999"));
  CHECK(sim::requests.size() == 2);  // only the two good readings went to the backend
  CHECK(contains(out, "[WIFI] connected, IP 192.168.1.77"));
  CHECK(sim::ledState == HIGH);
  CHECK(sim::wifiSsid == "SimNet" && sim::wifiPassword == "sim-password");
}

static void normal_flow() {
  sim::server = ok201;
  setup();
  arduinoSends(500, 12);
  runUntil(14000);
  CHECK(sim::requests.size() == 12);
  CHECK(sim::httpOpen == 0);  // every begin() has its end()
  CHECK(sim::httpTimeout > 0 && sim::httpTimeout <= 5000);
  CHECK(sim::httpConnectTimeout > 0 && sim::httpConnectTimeout <= 5000);
  CHECK(sim::ntpConfigured && sim::ntpServer1 == "pool.ntp.org");
  for (size_t i = 0; i < sim::requests.size(); ++i) {
    const sim::Request& r = sim::requests[i];
    CHECK(r.url == "http://192.168.1.50:8000/sensors/device-readings");  // trailing '/' in base removed
    CHECK(r.headers.at("Content-Type") == "application/json");
    CHECK(r.headers.at("X-Device-Key") == "sim-device-key");
    CHECK(r.body.compare(0, 24, "{\"device_id\":\"ESP32-01\",") == 0);
    CHECK(!contains(r.body, "container_id"));  // not configured: backend uses the device's container
    CHECK(field(r.body, "door_status") == "\"CLOSED\"" && field(r.body, "gps_valid") == "false");
    CHECK(field(r.body, "latitude") == "null");
    // sent within ~1.5 s of arriving: Wi-Fi was up, nothing piles up
    uint64_t arrived = 500 + (uint64_t)i * 1000;
    CHECK(r.atMs >= arrived && r.atMs - arrived < 1500);
    long long ts = recordedAt(r.body);
    if (ts >= 0) CHECK(ts == sim::EPOCH_AT_BOOT + (long long)(arrived / 1000));  // reading's own time
  }
  // before NTP: no recorded_at (backend uses its time); after NTP: always
  CHECK(recordedAt(sim::requests.front().body) == -1);
  CHECK(recordedAt(sim::requests.back().body) > 0);
  CHECK(field(sim::requests[3].body, "temperature") == "28.30");
}

static void wifi_down_at_boot() {
  sim::server = ok201;
  sim::wifiAvailable = false;
  sim::internetAvailable = false;
  setup();
  arduinoSends(500, 45);
  runUntil(20000);
  CHECK(sim::requests.empty());
  CHECK(countOf(sim::serialOut, BLOCK) == 20);  // receiver unaffected by Wi-Fi
  sim::wifiAvailable = true;
  sim::internetAvailable = true;
  runUntil(47000);
  CHECK(countOf(sim::serialOut, BLOCK) == 45);
  CHECK(sim::wifiBegins == 3);  // 0 s, 10 s, 30 s: retry delay grows, no tight loop
  CHECK(contains(sim::serialOut, "[WIFI] connected"));
  // A reading without a time stamp is only sent while fresh (<= 3 s old):
  // the backend stores it with its own "now", which would otherwise be wrong.
  size_t untimed = 0;
  int prev = -1;
  bool ordered = true;
  for (size_t i = 0; i < sim::requests.size(); ++i) {
    const sim::Request& r = sim::requests[i];
    int idx = readingIndex(r.body);
    if (idx <= prev) ordered = false;
    prev = idx;
    uint64_t arrived = 500 + (uint64_t)idx * 1000;
    if (recordedAt(r.body) < 0) {
      ++untimed;
      CHECK(r.atMs >= arrived && r.atMs - arrived <= 3000);
    } else {
      CHECK(recordedAt(r.body) == sim::EPOCH_AT_BOOT + (long long)(arrived / 1000));
    }
  }
  CHECK(ordered);
  CHECK(untimed > 0);
  CHECK(contains(sim::serialOut, "dropped a reading without a time stamp"));
  // after NTP sync every reading is sent, with its own time
  CHECK(readingIndex(sim::requests.back().body) == 44);
  CHECK(recordedAt(sim::requests.back().body) == sim::EPOCH_AT_BOOT + 44);
  CHECK(sim::requests.size() >= 13);
}

static void wifi_drop_midrun() {
  sim::server = ok201;
  setup();
  arduinoSends(500, 45);
  runUntil(20200);
  size_t before = sim::requests.size();
  CHECK(before == 20);
  sim::wifiAvailable = false;  // access point gone for 8 s
  runUntil(28000);
  CHECK(sim::requests.size() == before);
  CHECK(contains(sim::serialOut, "[WIFI] disconnected"));
  CHECK(sim::ledState == LOW);
  sim::wifiAvailable = true;
  runUntil(47000);
  CHECK(countOf(sim::serialOut, BLOCK) == 45);
  CHECK(sim::requests.size() == 45);  // nothing lost: the outage fits in the queue
  for (size_t i = 0; i < sim::requests.size(); ++i) {
    CHECK(readingIndex(sim::requests[i].body) == (int)i);  // in order
    long long ts = recordedAt(sim::requests[i].body);
    if (i >= 5) CHECK(ts == sim::EPOCH_AT_BOOT + (long long)i);  // own time once NTP synced
  }
}

static void long_outage_queue_limit() {
  sim::server = ok201;
  setup();
  arduinoSends(500, 80);
  runUntil(10200);
  CHECK(sim::requests.size() == 10);
  sim::wifiAvailable = false;  // 45 s outage: more readings than the queue holds
  runUntil(55000);
  sim::wifiAvailable = true;
  runUntil(90000);
  CHECK(countOf(sim::serialOut, BLOCK) == 80);
  CHECK(contains(sim::serialOut, "[QUEUE] full: oldest waiting reading dropped"));
  // after reconnect: the newest 20 waiting readings first, in order, then live ones
  int prev = -1;
  bool ordered = true;
  for (size_t i = 0; i < sim::requests.size(); ++i) {
    int idx = readingIndex(sim::requests[i].body);
    if (idx <= prev) ordered = false;
    prev = idx;
  }
  CHECK(ordered);
  CHECK(readingIndex(sim::requests[10].body) > 10);  // the oldest waiting ones were dropped
  CHECK(recordedAt(sim::requests.back().body) == sim::EPOCH_AT_BOOT + 79);
  CHECK(sim::requests.size() < 80);
  // reconnect attempts: 10 s, then 20 s, then every 30 s at most
  CHECK(sim::wifiBegins == 5);  // 0, 10.2, 20.2, 40.2, 70.2 s
}

static void api_errors() {
  // backend answers: first two attempts 500, then OK; reading 3 -> 422; then
  // backend stopped (connection refused) for a while; then 401 once.
  // (errors start once NTP has synced, so retried readings carry their own time)
  int n = 0;
  sim::server = [&n](const sim::Request& req) -> sim::Response {
    if (req.atMs < 6000) return sim::Response{201, "{}", 100};
    ++n;
    if (n <= 2) return sim::Response{500, "{\"detail\":\"Internal Server Error\"}", 100};
    if (n == 5) return sim::Response{422, "{\"detail\":[{\"msg\":\"bad\"}]}", 100};
    if (n == 8) return sim::Response{401, "{\"detail\":\"Invalid or missing X-Device-Key\"}", 100};
    if (n >= 9 && n <= 10) return sim::Response{HTTPC_ERROR_READ_TIMEOUT, "", 4000};
    return sim::Response{201, "{}", 100};
  };
  setup();
  arduinoSends(500, 40);
  runUntil(60000);
  std::vector<sim::Request> q;
  for (size_t i = 0; i < sim::requests.size(); ++i)
    if (sim::requests[i].atMs >= 6000) q.push_back(sim::requests[i]);
  CHECK(q.size() >= 12);
  CHECK(q[0].body == q[1].body && q[1].body == q[2].body);  // 500 -> same reading retried
  CHECK(q[1].atMs - q[0].atMs >= 2000);                     // 2 s, then 4 s
  CHECK(q[2].atMs - q[1].atMs >= 4000);
  CHECK(contains(sim::serialOut, "[API] 500: backend error: will retry"));
  // 422 is not retried: the next request carries a different reading
  CHECK(q.size() > 5 && q[5].body != q[4].body);
  CHECK(contains(sim::serialOut, "[API] 422"));
  CHECK(contains(sim::serialOut, "[API] response: {\"detail\":[{\"msg\":\"bad\"}]}"));
  CHECK(contains(sim::serialOut, "[API] 401: wrong DEVICE_API_KEY"));
  CHECK(contains(sim::serialOut, "[API] -11"));
  CHECK(q.size() > 10 && q[9].body == q[8].body);  // timeout -> retried
  CHECK(countOf(sim::serialOut, BLOCK) == 40);      // receiver kept going throughout
  CHECK(recordedAt(q.back().body) == sim::EPOCH_AT_BOOT + 39);  // caught up
  int prev = -1;
  bool ordered = true;
  for (size_t i = 0; i < sim::requests.size(); ++i) {
    int idx = readingIndex(sim::requests[i].body);
    if (idx < prev) ordered = false;  // retries repeat an index, never go back
    prev = idx;
  }
  CHECK(ordered);
  CHECK(sim::httpOpen == 0);
}

static void slow_backend_no_uart_loss() {
  // Worst case: every request hangs until the timeout (connect + read ~8 s).
  // The 2 KB UART buffer must hold what the Arduino sends meanwhile.
  int n = 0;
  sim::server = [&n](const sim::Request&) -> sim::Response {
    ++n;
    return n <= 4 ? sim::Response{HTTPC_ERROR_READ_TIMEOUT, "", 8000} : sim::Response{201, "{}", 100};
  };
  setup();
  arduinoSends(500, 60);
  runUntil(70000);
  CHECK(countOf(sim::serialOut, BLOCK) == 60);  // no line lost or garbled
  CHECK(countOf(sim::serialOut, "[PARSE] skipped") == 0);
  CHECK(recordedAt(sim::requests.back().body) == sim::EPOCH_AT_BOOT + 59);
  // the retry delay (2, 4, 8 s) starts when the 8 s request has ended
  CHECK(sim::requests.size() > 4);
  for (size_t k = 0; k + 1 < sim::requests.size() && k < 4; ++k) {
    uint64_t gap = sim::requests[k + 1].atMs - sim::requests[k].atMs;
    CHECK(gap >= 8000 + (2000u << k));
  }
}

static void slow_successful_backend() {
  // A slow laptop: every request succeeds but takes 3 s. Readings pile up in
  // the queue (oldest dropped), but the serial receiver never loses data.
  sim::server = [](const sim::Request&) { return sim::Response{201, "{}", 3000}; };
  setup();
  arduinoSends(500, 60);
  runUntil(62000);
  CHECK(countOf(sim::serialOut, BLOCK) == 60);
  CHECK(countOf(sim::serialOut, "[PARSE] skipped") == 0);
  CHECK(contains(sim::serialOut, "[QUEUE] full"));
  int prev = -1;
  bool ordered = true;
  for (size_t i = 0; i < sim::requests.size(); ++i) {
    int idx = readingIndex(sim::requests[i].body);
    if (idx <= prev) ordered = false;
    prev = idx;
  }
  CHECK(ordered);
}

static void millis_wraps() {
  sim::millisOffset = 0xFFFFFFFFu - 15000u;  // millis() rolls over after ~15 s
  sim::server = ok201;
  setup();
  arduinoSends(500, 40);
  runUntil(42000);
  CHECK(sim::requests.size() == 40);
  CHECK(countOf(sim::serialOut, BLOCK) == 40);
  CHECK(recordedAt(sim::requests.back().body) == sim::EPOCH_AT_BOOT + 39);
}

static void millis_wraps_during_wifi_outage() {
  sim::millisOffset = 0xFFFFFFFFu - 15000u;  // rolls over at 15 s
  sim::server = ok201;
  setup();
  arduinoSends(500, 40);
  runUntil(12000);
  sim::wifiAvailable = false;  // retry wait (10 s) spans the rollover
  runUntil(17000);
  sim::wifiAvailable = true;
  runUntil(42000);
  CHECK(sim::wifiBegins == 3);  // boot, 12 s, 22 s
  CHECK(readingIndex(sim::requests.back().body) == 39);
}

static void millis_wraps_during_retries() {
  sim::millisOffset = 0xFFFFFFFFu - 14000u;  // rolls over at 14 s
  sim::server = [](const sim::Request& r) {
    return (r.atMs >= 9000 && r.atMs < 20000) ? sim::Response{500, "{}", 100} : sim::Response{201, "{}", 100};
  };
  setup();
  arduinoSends(500, 40);
  runUntil(45000);
  size_t failed = 0;
  for (size_t i = 0; i < sim::requests.size(); ++i) failed += sim::requests[i].atMs >= 9000 && sim::requests[i].atMs < 20000;
  CHECK(failed == 3);  // 9.5 s, then after 2 s and 4 s (the 4 s wait crosses the rollover)
  CHECK(readingIndex(sim::requests.back().body) == 39);
}

static void golden(const char* path) {
  // Representative Arduino lines -> exact bodies the firmware POSTs. The
  // backend test (tests/test_firmware_contract.py) replays these.
  sim::server = ok201;
  setup();
  const char* lines[] = {
      // before NTP (no recorded_at)
      "{\"temperature\":28.30,\"humidity\":63.20,\"ax\":0.123,\"ay\":-0.456,\"az\":9.812,\"gx\":0.130,\"gy\":-0.270,\"gz\":0.040,\"door_status\":\"CLOSED\",\"gps_valid\":false,\"latitude\":null,\"longitude\":null}",
      // GPS fix, door open
      "{\"temperature\":27.90,\"humidity\":61.00,\"ax\":0.200,\"ay\":0.100,\"az\":9.790,\"gx\":0.000,\"gy\":0.010,\"gz\":-0.020,\"door_status\":\"OPEN\",\"gps_valid\":true,\"latitude\":18.520430,\"longitude\":73.856743}",
      // DHT22 failed (nan -> null on the Arduino), door unknown
      "{\"temperature\":null,\"humidity\":null,\"ax\":0.100,\"ay\":0.020,\"az\":9.800,\"gx\":0.000,\"gy\":0.000,\"gz\":0.000,\"door_status\":\"UNKNOWN\",\"gps_valid\":false,\"latitude\":null,\"longitude\":null}",
      // tilted / shaken box, door closed, GPS fix
      "{\"temperature\":31.25,\"humidity\":70.10,\"ax\":4.900,\"ay\":0.000,\"az\":8.490,\"gx\":12.500,\"gy\":-3.200,\"gz\":0.800,\"door_status\":\"CLOSED\",\"gps_valid\":true,\"latitude\":19.076090,\"longitude\":72.877426}",
      // MPU6050 missing, only DHT22 + door
      "{\"temperature\":26.00,\"humidity\":55.00,\"ax\":null,\"ay\":null,\"az\":null,\"gx\":null,\"gy\":null,\"gz\":null,\"door_status\":\"CLOSED\",\"gps_valid\":false,\"latitude\":null,\"longitude\":null}",
  };
  const size_t N = sizeof(lines) / sizeof(lines[0]);
  // first line before NTP sync, the rest after
  sendAt(500, lines[0]);
  for (size_t i = 1; i < N; ++i) sendAt(6000 + i * 1000, lines[i]);
  runUntil(14000);
  CHECK(sim::requests.size() == N);
  FILE* f = fopen(path, "w");
  CHECK(f != NULL);
  if (!f) return;
  fprintf(f, "{\n  \"_comment\": \"Generated by firmware/esp32_cargoguard/test/run_tests.sh from the real sketch. Do not edit.\",\n");
  fprintf(f, "  \"device_id\": \"ESP32-01\",\n  \"device_key\": \"sim-device-key\",\n  \"cases\": [\n");
  for (size_t i = 0; i < sim::requests.size() && i < N; ++i) {
    std::string esc;
    for (size_t k = 0; lines[i][k]; ++k) {
      if (lines[i][k] == '"' || lines[i][k] == '\\') esc += '\\';
      esc += lines[i][k];
    }
    fprintf(f, "    {\"arduino_line\": \"%s\",\n     \"body\": %s}%s\n", esc.c_str(),
            sim::requests[i].body.c_str(), i + 1 < N ? "," : "");
  }
  fprintf(f, "  ]\n}\n");
  fclose(f);
}

#elif SIM_VARIANT == 1  // POST_INTERVAL_MS=10000, CONTAINER_ID="CONT-001"

static void door_change_sent_immediately() {
  sim::server = ok201;
  setup();
  // Arduino lines are not exactly 1 s apart: 0-149 ms jitter
  for (int i = 0; i < 60; ++i) {
    const char* door = (i >= 22 && i < 25) ? "OPEN" : "CLOSED";
    sendAt(500 + (uint64_t)i * 1000 + (uint64_t)((i * 37) % 150), arduinoLine(i, door));
  }
  runUntil(62000);
  CHECK(countOf(sim::serialOut, BLOCK) == 60);
  CHECK(contains(sim::serialOut, "[DOOR] OPEN: sending now"));
  CHECK(contains(sim::serialOut, "[DOOR] CLOSED: sending now"));
  // one reading per 10 s, door changes at once (and restart the 10 s)
  std::string got;
  for (size_t i = 0; i < sim::requests.size(); ++i) {
    char b[16];
    snprintf(b, sizeof(b), "%d,", readingIndex(sim::requests[i].body));
    got += b;
  }
  CHECK(got == "0,10,20,22,25,35,45,55,");
  if (got != "0,10,20,22,25,35,45,55,") printf("    sent readings: %s\n", got.c_str());
  for (size_t i = 1; i < sim::requests.size(); ++i) {  // [0] waited for Wi-Fi (connects at 1.5 s)
    int idx = readingIndex(sim::requests[i].body);
    uint64_t arrived = 500 + (uint64_t)idx * 1000 + (uint64_t)((idx * 37) % 150);
    CHECK(sim::requests[i].atMs - arrived < 300);  // sent promptly, door ones included
  }
  CHECK(field(sim::requests[3].body, "door_status") == "\"OPEN\"");
  CHECK(contains(sim::requests[0].body, "\"container_id\":\"CONT-001\""));
}

#elif SIM_VARIANT == 2  // API_BASE_URL still the template value

static void config_unset_receiver_only() {
  sim::server = ok201;
  setup();
  arduinoSends(500, 10);
  runUntil(12000);
  CHECK(contains(sim::serialOut, "[CONFIG] API_BASE_URL is not set in secrets.h"));
  CHECK(contains(sim::serialOut, "receiver keeps running"));
  CHECK(sim::wifiBegins == 0);
  CHECK(sim::requests.empty());
  CHECK(countOf(sim::serialOut, BLOCK) == 10);
  CHECK(contains(sim::serialOut, "Waiting for Arduino sensor data..."));
}

#elif SIM_VARIANT == 3  // https:// URL (not supported without certificates)

static void https_rejected() {
  sim::server = ok201;
  setup();
  arduinoSends(500, 3);
  runUntil(5000);
  CHECK(contains(sim::serialOut, "[CONFIG] API_BASE_URL must start with http://"));
  CHECK(sim::wifiBegins == 0 && sim::requests.empty());
  CHECK(countOf(sim::serialOut, BLOCK) == 3);
}

#endif

// ---- runner ------------------------------------------------------------------
struct Scenario {
  const char* name;
  void (*fn)();
};

static const char* goldenPath = 0;
#ifndef SIM_VARIANT
static void golden_wrapper() { golden(goldenPath); }
#endif

static const Scenario SCENARIOS[] = {
#ifndef SIM_VARIANT
    {"boot banner, UART setup, every line printed, bad lines skipped", boot_and_receiver},
    {"normal flow: every reading posted with headers and time", normal_flow},
    {"Wi-Fi down at boot: receiver runs, retries back off, no stale untimed sends", wifi_down_at_boot},
    {"Wi-Fi drop mid-run: readings wait and are sent in order", wifi_drop_midrun},
    {"long outage: queue keeps newest 20, order preserved", long_outage_queue_limit},
    {"API errors: 500/timeout retried with backoff, 422/401 dropped", api_errors},
    {"slow backend: no UART data lost during 8 s requests", slow_backend_no_uart_loss},
    {"millis() rollover", millis_wraps},
    {"millis() rollover during a Wi-Fi retry wait", millis_wraps_during_wifi_outage},
    {"millis() rollover during an API retry wait", millis_wraps_during_retries},
    {"slow but successful backend: queue absorbs, UART never overflows", slow_successful_backend},
    {"golden payloads for the backend contract test", golden_wrapper},
#elif SIM_VARIANT == 1
    {"door change sent immediately, sampling, container id", door_change_sent_immediately},
#elif SIM_VARIANT == 2
    {"settings missing: receiver only, no Wi-Fi, no requests", config_unset_receiver_only},
#elif SIM_VARIANT == 3
    {"https URL rejected with a clear message", https_rejected},
#endif
};

int main(int argc, char** argv) {
  if (argc > 1) goldenPath = argv[1];
  int failed = 0;
  const char* only = getenv("SIM_ONLY");  // debugging: run one scenario by index
  for (size_t i = 0; i < sizeof(SCENARIOS) / sizeof(SCENARIOS[0]); ++i) {
    if (!goldenPath && SCENARIOS[i].name[0] == 'g') continue;
    if (only && atoi(only) != (int)i) continue;
    fflush(stdout);
    pid_t pid = fork();
    if (pid == 0) {
      SCENARIOS[i].fn();
      if (getenv("SIM_TRACE")) {
        for (size_t k = 0; k < sim::requests.size(); ++k)
          printf("    req %2u at %6llu ms  gz=%s  recorded_at=%lld\n", (unsigned)k,
                 (unsigned long long)sim::requests[k].atMs, field(sim::requests[k].body, "gz").c_str(),
                 recordedAt(sim::requests[k].body) - (recordedAt(sim::requests[k].body) > 0 ? sim::EPOCH_AT_BOOT : 0));
        printf("%s\n", sim::serialOut.c_str());
      }
      if (failures) {
        printf("    --- serial output (last 1500 chars) ---\n%s\n",
               sim::serialOut.substr(sim::serialOut.size() > 1500 ? sim::serialOut.size() - 1500 : 0).c_str());
      }
      printf("  %s  %s (%d checks)\n", failures ? "FAIL" : "ok  ", SCENARIOS[i].name, checks);
      fflush(stdout);
      _exit(failures ? 1 : 0);
    }
    int status = 0;
    waitpid(pid, &status, 0);
    if (!WIFEXITED(status) || WEXITSTATUS(status) != 0) {
      ++failed;
      if (!WIFEXITED(status)) printf("  CRASH %s\n", SCENARIOS[i].name);
    }
  }
  return failed ? 1 : 0;
}
