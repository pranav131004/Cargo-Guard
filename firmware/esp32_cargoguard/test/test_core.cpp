// Host unit tests for cargoguard_core (no ESP32 needed).
//   g++ -std=gnu++11 -Wall -Wextra -Werror -I.. test_core.cpp ../cargoguard_core.cpp -o test_core && ./test_core
#include <math.h>
#include <stdio.h>
#include <string.h>

#include <string>

#include "cargoguard_core.h"

using namespace cg;

static int failures = 0, checks = 0;
#define CHECK(cond)                                                     \
  do {                                                                  \
    ++checks;                                                           \
    if (!(cond)) {                                                      \
      ++failures;                                                       \
      printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);            \
    }                                                                   \
  } while (0)
#define CHECK_STR(a, b)                                                           \
  do {                                                                            \
    ++checks;                                                                     \
    if (std::string(a) != std::string(b)) {                                       \
      ++failures;                                                                 \
      printf("FAIL %s:%d:\n  got:      %s\n  expected: %s\n", __FILE__, __LINE__, \
             std::string(a).c_str(), std::string(b).c_str());                     \
    }                                                                             \
  } while (0)

// Exactly what the Arduino sends (from the Phase 2 Arduino sketch)
static const char* NO_FIX =
    "{\"temperature\":28.30,\"humidity\":63.20,\"ax\":0.123,\"ay\":-0.456,\"az\":9.812,"
    "\"gx\":0.130,\"gy\":-0.270,\"gz\":0.040,\"door_status\":\"CLOSED\",\"gps_valid\":false,"
    "\"latitude\":null,\"longitude\":null}";
static const char* WITH_FIX =
    "{\"temperature\":27.90,\"humidity\":61.00,\"ax\":0.200,\"ay\":0.100,\"az\":9.790,"
    "\"gx\":0.000,\"gy\":0.010,\"gz\":-0.020,\"door_status\":\"OPEN\",\"gps_valid\":true,"
    "\"latitude\":18.520430,\"longitude\":73.856743}";

static ParseResult parse(const char* line, Reading& r) {
  char err[96];
  return parseReading(line, r, err, sizeof(err));
}

static std::string build(const Reading& r, const char* dev = "ESP32-01", const char* cont = "",
                         long long epoch = 0) {
  char out[MAX_PAYLOAD];
  size_t n = buildPayload(r, dev, cont, epoch, out, sizeof(out));
  return n ? std::string(out, n) : std::string();
}

static void test_parse_real_lines() {
  Reading r;
  CHECK(parse(NO_FIX, r) == PARSE_OK);
  CHECK(r.temperature.present && !r.temperature.isNull && fabs(r.temperature.value - 28.30) < 1e-9);
  CHECK(fabs(r.az.value - 9.812) < 1e-9);
  CHECK(fabs(r.ay.value + 0.456) < 1e-9);
  CHECK(r.door == DOOR_CLOSED);
  CHECK(r.gpsValid == TRI_FALSE);
  CHECK(r.latitude.present && r.latitude.isNull);
  CHECK(r.longitude.present && r.longitude.isNull);

  CHECK(parse(WITH_FIX, r) == PARSE_OK);
  CHECK(r.door == DOOR_OPEN);
  CHECK(r.gpsValid == TRI_TRUE);
  CHECK(fabs(r.latitude.value - 18.520430) < 1e-9);
  CHECK(fabs(r.longitude.value - 73.856743) < 1e-9);
}

static void test_parse_tolerant() {
  Reading r;
  CHECK(parse("  { \"temperature\" : 25 , \"humidity\":50.5 }  ", r) == PARSE_OK);
  CHECK(r.temperature.value == 25 && r.humidity.value == 50.5);
  CHECK(!r.ax.present && r.door == DOOR_NOT_SENT && r.gpsValid == TRI_NOT_SENT);
  CHECK(parse("{\"door_status\":\"open\"}", r) == PARSE_OK && r.door == DOOR_OPEN);  // case
  CHECK(parse("{\"temperature\":1e1}", r) == PARSE_OK && r.temperature.value == 10);
  CHECK(parse("{\"firmware\":\"v2\",\"extra\":[1],\"temperature\":20}", r) == PARSE_SYNTAX);  // arrays not allowed
  CHECK(parse("{\"firmware\":\"v2\",\"uptime\":123,\"temperature\":20}", r) == PARSE_OK);    // unknown keys ignored
  CHECK(parse("{\"temperature\":-0.5}", r) == PARSE_OK && r.temperature.value == -0.5);
}

static void test_parse_malformed() {
  Reading r;
  char err[96];
  const char* bad[] = {
      "{\"temperature\":28.3",                    // cut off (lost bytes)
      "\"temperature\":28.3}",                    // missing {
      "{\"temperature\":28.3}}",                  // trailing garbage
      "{\"temperature\":28.3,}",                  // trailing comma
      "{temperature:28.3}",                       // unquoted key
      "{\"temperature\":28..3}",                  // bad number
      "{\"temperature\":.5}",                     // bad number
      "{\"temperature\":01}",                     // leading zero
      "{\"temperature\":NaN}",                    // NaN
      "{\"temperature\":Infinity}",               // inf
      "{\"temperature\":nul}",                    // bad literal
      "{\"temperature\":{\"v\":1}}",              // nested
      "{\"temperature\":28.3 \"humidity\":60}",   // missing comma
      "{\"door_status\":\"OPEN}",                 // unterminated string
      "{\"te\x01mp\":1}",                         // control char
      "{\"temperature\":1e999}",                  // overflow -> inf
      "Arduino ready",                            // boot text
      "\xff\xfe{\"temperature\":1}",              // noise before JSON
  };
  for (size_t i = 0; i < sizeof(bad) / sizeof(bad[0]); ++i) {
    ParseResult res = parseReading(bad[i], r, err, sizeof(err));
    if (res != PARSE_SYNTAX) printf("  case %u -> %s (%s)\n", (unsigned)i, parseResultName(res), err);
    CHECK(res == PARSE_SYNTAX);
    CHECK(strlen(err) > 0);
  }
  CHECK(parse("", r) == PARSE_EMPTY);
  CHECK(parse("   ", r) == PARSE_EMPTY);
  std::string longLine = "{\"temperature\":1,\"x\":\"" + std::string(400, 'a') + "\"}";
  CHECK(parse(longLine.c_str(), r) == PARSE_TOO_LONG);
}

static void test_parse_bad_values() {
  Reading r;
  char err[96];
  const char* bad[] = {
      "{\"temperature\":150}",          "{\"temperature\":-61}",
      "{\"humidity\":101}",             "{\"humidity\":-1}",
      "{\"ax\":200}",                   "{\"gz\":-2500}",
      "{\"latitude\":91}",              "{\"longitude\":-181}",
      "{\"temperature\":\"28.3\"}",     "{\"temperature\":true}",
      "{\"door_status\":\"AJAR\"}",     "{\"door_status\":1}",
      "{\"gps_valid\":\"yes\"}",        "{\"gps_valid\":1}",
  };
  for (size_t i = 0; i < sizeof(bad) / sizeof(bad[0]); ++i) {
    ParseResult res = parseReading(bad[i], r, err, sizeof(err));
    if (res != PARSE_BAD_VALUE) printf("  case %u -> %s\n", (unsigned)i, parseResultName(res));
    CHECK(res == PARSE_BAD_VALUE);
    CHECK(strlen(err) > 0);
  }
  // range limits themselves are allowed
  CHECK(parse("{\"temperature\":100,\"humidity\":0,\"latitude\":-90,\"longitude\":180}", r) == PARSE_OK);
}

static void test_parse_no_values() {
  Reading r;
  CHECK(parse("{}", r) == PARSE_NO_VALUES);
  CHECK(parse("{\"temperature\":null,\"humidity\":null}", r) == PARSE_NO_VALUES);
  CHECK(parse("{\"door_status\":\"UNKNOWN\",\"gps_valid\":false}", r) == PARSE_NO_VALUES);
  CHECK(parse("{\"door_status\":\"CLOSED\"}", r) == PARSE_OK);  // a door state alone is useful
}

static void test_parse_resets_previous() {
  Reading r;
  CHECK(parse(WITH_FIX, r) == PARSE_OK);
  CHECK(parse("{\"humidity\":40}", r) == PARSE_OK);
  CHECK(!r.temperature.present && !r.latitude.present && r.door == DOOR_NOT_SENT);
}

static void test_payload_exact() {
  Reading r;
  CHECK(parse(NO_FIX, r) == PARSE_OK);
  CHECK_STR(build(r),
            "{\"device_id\":\"ESP32-01\",\"temperature\":28.30,\"humidity\":63.20,"
            "\"ax\":0.123,\"ay\":-0.456,\"az\":9.812,\"gx\":0.130,\"gy\":-0.270,\"gz\":0.040,"
            "\"door_status\":\"CLOSED\",\"gps_valid\":false,\"latitude\":null,\"longitude\":null}");

  CHECK(parse(WITH_FIX, r) == PARSE_OK);
  CHECK_STR(build(r, "ESP32-01", "CONT-001", 1765539000LL),
            "{\"device_id\":\"ESP32-01\",\"container_id\":\"CONT-001\",\"temperature\":27.90,"
            "\"humidity\":61.00,\"ax\":0.200,\"ay\":0.100,\"az\":9.790,\"gx\":0.000,\"gy\":0.010,"
            "\"gz\":-0.020,\"door_status\":\"OPEN\",\"gps_valid\":true,\"latitude\":18.520430,"
            "\"longitude\":73.856743,\"recorded_at\":\"2025-12-12T11:30:00Z\"}");

  CHECK(parse("{\"humidity\":40,\"door_status\":\"UNKNOWN\"}", r) == PARSE_OK);
  CHECK_STR(build(r), "{\"device_id\":\"ESP32-01\",\"humidity\":40.00,\"door_status\":\"UNKNOWN\"}");
}

static void test_payload_dates() {
  Reading r;
  CHECK(parse("{\"humidity\":40}", r) == PARSE_OK);
  struct { long long epoch; const char* iso; } cases[] = {
      {0LL, ""},                                  // no time -> no recorded_at
      {951782400LL, "2000-02-29T00:00:00Z"},      // leap day
      {1709251199LL, "2024-02-29T23:59:59Z"},
      {1735689600LL, "2025-01-01T00:00:00Z"},
      {1798761599LL, "2026-12-31T23:59:59Z"},
      {4102444800LL, "2100-01-01T00:00:00Z"},     // after 2038
  };
  for (size_t i = 0; i < sizeof(cases) / sizeof(cases[0]); ++i) {
    std::string body = build(r, "D1", "", cases[i].epoch);
    if (cases[i].iso[0] == '\0') {
      CHECK(body.find("recorded_at") == std::string::npos);
    } else {
      CHECK(body.find(std::string("\"recorded_at\":\"") + cases[i].iso + "\"") != std::string::npos);
      if (body.find(cases[i].iso) == std::string::npos) printf("  date %lld -> %s\n", cases[i].epoch, body.c_str());
    }
  }
}

static void test_ids() {
  CHECK(isSafeId("ESP32-01"));
  CHECK(isSafeId("dev_1.a:b"));
  CHECK(!isSafeId(""));
  CHECK(!isSafeId("has space"));
  CHECK(!isSafeId("quote\"inject"));
  CHECK(!isSafeId("back\\slash"));
  CHECK(!isSafeId(std::string(65, 'a').c_str()));
  CHECK(isSafeId(std::string(64, 'a').c_str()));
  Reading r;
  CHECK(parse("{\"humidity\":40}", r) == PARSE_OK);
  CHECK(build(r, "bad\"id").empty());           // never produces broken JSON
  CHECK(build(r, "ESP32-01", "C\"1").empty());
  char tiny[20];
  CHECK(buildPayload(r, "ESP32-01", "", 0, tiny, sizeof(tiny)) == 0);  // does not fit
  CHECK(tiny[0] == '\0');
}

static void test_full_payload_fits() {
  // Largest realistic body: every field at its widest value, container and time.
  Reading r;
  CHECK(parse("{\"temperature\":-59.99,\"humidity\":100,\"ax\":-159.999,\"ay\":-159.999,"
              "\"az\":-159.999,\"gx\":-1999.999,\"gy\":-1999.999,\"gz\":-1999.999,"
              "\"door_status\":\"UNKNOWN\",\"gps_valid\":false,\"latitude\":-89.999999,"
              "\"longitude\":-179.999999}", r) == PARSE_OK);
  std::string id64(64, 'a');
  std::string body = build(r, id64.c_str(), id64.c_str(), 4102444800LL);
  CHECK(!body.empty());
  CHECK(body.size() < MAX_PAYLOAD);
}

static void test_assembler() {
  LineAssembler a;
  std::string got;
  const char* stream = "\r\n  {\"a\":1}  \r\n\r\n{\"b\":2}\n{\"c\"";
  int lines = 0;
  for (const char* p = stream; *p; ++p) {
    if (a.feed(*p)) {
      ++lines;
      got += std::string(a.line()) + "|";
    }
  }
  CHECK(lines == 2);
  CHECK_STR(got, "{\"a\":1}|{\"b\":2}|");
  // continue the partial line
  const char* rest = ":3}\n";
  for (const char* p = rest; *p; ++p) {
    if (a.feed(*p)) got += std::string(a.line()) + "|";
  }
  CHECK_STR(got, "{\"a\":1}|{\"b\":2}|{\"c\":3}|");

  // over-long line is dropped completely, next line still works
  LineAssembler b;
  int ready = 0;
  for (int i = 0; i < 1000; ++i) ready += b.feed('x');
  ready += b.feed('\n');
  CHECK(ready == 0);
  CHECK(b.overflows() == 1);
  const char* ok = "{\"d\":4}\n";
  for (const char* p = ok; *p; ++p) ready += b.feed(*p);
  CHECK(ready == 1);
  CHECK_STR(b.line(), "{\"d\":4}");

  // exactly MAX_LINE characters is still accepted
  LineAssembler c;
  for (size_t i = 0; i < MAX_LINE; ++i) c.feed('y');
  CHECK(c.feed('\n'));
  CHECK(strlen(c.line()) == MAX_LINE);
}

static void test_queue() {
  PayloadQueue q;
  CHECK(q.empty() && q.front() == 0);
  q.pop();  // safe on empty
  char body[32];
  for (int i = 0; i < (int)QUEUE_CAPACITY; ++i) {
    int n = snprintf(body, sizeof(body), "b%d", i);
    CHECK(!q.push(body, (size_t)n, (uint32_t)i, i % 2 == 0));
  }
  CHECK(q.size() == QUEUE_CAPACITY && q.dropped() == 0);
  CHECK(q.push("new", 3, 99, true));  // full: drops oldest
  CHECK(q.size() == QUEUE_CAPACITY && q.dropped() == 1);
  CHECK_STR(q.front()->body, "b1");
  CHECK(q.front()->createdMs == 1 && !q.front()->timed);
  for (size_t i = 0; i < QUEUE_CAPACITY - 1; ++i) q.pop();
  CHECK_STR(q.front()->body, "new");
  CHECK(q.front()->len == 3 && q.front()->timed);
  q.pop();
  CHECK(q.empty());
  std::string huge(MAX_PAYLOAD, 'z');
  q.push(huge.c_str(), huge.size(), 0, true);  // too large: refused, counted
  CHECK(q.empty() && q.dropped() == 2);
}

static void test_http_and_backoff() {
  CHECK(classifyHttp(200) == SEND_OK);
  CHECK(classifyHttp(201) == SEND_OK);
  CHECK(classifyHttp(-1) == SEND_RETRY);   // connection refused
  CHECK(classifyHttp(-11) == SEND_RETRY);  // read timeout
  CHECK(classifyHttp(0) == SEND_RETRY);
  CHECK(classifyHttp(408) == SEND_RETRY);
  CHECK(classifyHttp(429) == SEND_RETRY);
  CHECK(classifyHttp(500) == SEND_RETRY);
  CHECK(classifyHttp(503) == SEND_RETRY);
  CHECK(classifyHttp(400) == SEND_DROP);
  CHECK(classifyHttp(401) == SEND_DROP);
  CHECK(classifyHttp(404) == SEND_DROP);
  CHECK(classifyHttp(409) == SEND_DROP);
  CHECK(classifyHttp(422) == SEND_DROP);
  CHECK(classifyHttp(301) == SEND_DROP);
  CHECK(strstr(httpHint(401), "DEVICE_API_KEY") != 0);
  CHECK(strstr(httpHint(-1), "API_BASE_URL") != 0);

  CHECK(backoffMs(0, 2000, 30000) == 2000);
  CHECK(backoffMs(1, 2000, 30000) == 4000);
  CHECK(backoffMs(3, 2000, 30000) == 16000);
  CHECK(backoffMs(4, 2000, 30000) == 30000);
  CHECK(backoffMs(1000000, 2000, 30000) == 30000);
  CHECK(backoffMs(0, 50000, 30000) == 30000);
  CHECK(backoffMs(31, 0xF0000000u, 0xFFFFFFFFu) == 0xFFFFFFFFu);  // no overflow
}

int main() {
  test_parse_real_lines();
  test_parse_tolerant();
  test_parse_malformed();
  test_parse_bad_values();
  test_parse_no_values();
  test_parse_resets_previous();
  test_payload_exact();
  test_payload_dates();
  test_ids();
  test_full_payload_fits();
  test_assembler();
  test_queue();
  test_http_and_backoff();
  printf("%d checks, %d failures\n", checks, failures);
  return failures ? 1 : 0;
}
