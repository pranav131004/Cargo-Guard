// CargoGuard ESP32 firmware - portable core. See cargoguard_core.h.
#include "cargoguard_core.h"

#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

namespace cg {

// ---------------------------------------------------------------------------
// helpers
// ---------------------------------------------------------------------------
static bool isFiniteNum(double v) { return v == v && (v - v) == 0.0; }  // no NaN / inf
static bool isDigit(char c) { return c >= '0' && c <= '9'; }
static void skipWs(const char*& p) {
  while (*p == ' ' || *p == '\t' || *p == '\n' || *p == '\r') ++p;
}
static void setErr(char* err, size_t size, const char* fmt, ...) {
  if (!err || size == 0) return;
  va_list ap;
  va_start(ap, fmt);
  vsnprintf(err, size, fmt, ap);
  va_end(ap);
}
static char upper(char c) { return (c >= 'a' && c <= 'z') ? (char)(c - 'a' + 'A') : c; }
static bool equalsIgnoreCase(const char* a, const char* b) {
  while (*a && *b) {
    if (upper(*a++) != upper(*b++)) return false;
  }
  return *a == *b;
}

// ---------------------------------------------------------------------------
// LineAssembler
// ---------------------------------------------------------------------------
LineAssembler::LineAssembler() : len_(0), discarding_(false), overflows_(0) { buf_[0] = '\0'; }

bool LineAssembler::feed(char c) {
  if (c == '\r') return false;
  if (c == '\n') {
    if (discarding_) {  // end of an over-long line: drop it
      discarding_ = false;
      len_ = 0;
      return false;
    }
    // trim like String::trim()
    size_t start = 0;
    while (start < len_ && (buf_[start] == ' ' || buf_[start] == '\t')) ++start;
    size_t end = len_;
    while (end > start && (buf_[end - 1] == ' ' || buf_[end - 1] == '\t')) --end;
    if (start > 0) memmove(buf_, buf_ + start, end - start);
    size_t n = end - start;
    buf_[n] = '\0';
    len_ = 0;
    return n > 0;
  }
  if (discarding_) return false;
  if (len_ >= MAX_LINE) {
    discarding_ = true;
    ++overflows_;
    len_ = 0;
    return false;
  }
  buf_[len_++] = c;
  return false;
}

// ---------------------------------------------------------------------------
// JSON parsing (flat object: string / number / true / false / null values)
// ---------------------------------------------------------------------------
enum ValueKind { V_NUM, V_STR, V_TRUE, V_FALSE, V_NULL };

struct Value {
  ValueKind kind;
  double num;
  char str[32];
};

static bool parseString(const char*& p, char* out, size_t outSize) {
  if (*p != '"') return false;
  ++p;
  size_t n = 0;
  while (*p && *p != '"') {
    char c = *p++;
    if ((unsigned char)c < 0x20) return false;
    if (c == '\\') {
      char e = *p++;
      switch (e) {
        case '"': c = '"'; break;
        case '\\': c = '\\'; break;
        case '/': c = '/'; break;
        case 'b': c = '\b'; break;
        case 'f': c = '\f'; break;
        case 'n': c = '\n'; break;
        case 'r': c = '\r'; break;
        case 't': c = '\t'; break;
        default: return false;  // \u... not needed for this payload
      }
    }
    if (n + 1 >= outSize) return false;
    out[n++] = c;
  }
  if (*p != '"') return false;
  ++p;
  out[n] = '\0';
  return true;
}

static bool parseNumber(const char*& p, double& v) {
  const char* s = p;
  if (*p == '-') ++p;
  if (*p == '0') {
    ++p;
  } else if (*p >= '1' && *p <= '9') {
    while (isDigit(*p)) ++p;
  } else {
    return false;
  }
  if (*p == '.') {
    ++p;
    if (!isDigit(*p)) return false;
    while (isDigit(*p)) ++p;
  }
  if (*p == 'e' || *p == 'E') {
    ++p;
    if (*p == '+' || *p == '-') ++p;
    if (!isDigit(*p)) return false;
    while (isDigit(*p)) ++p;
  }
  char tmp[40];
  size_t len = (size_t)(p - s);
  if (len == 0 || len >= sizeof(tmp)) return false;
  memcpy(tmp, s, len);
  tmp[len] = '\0';
  char* end = 0;
  v = strtod(tmp, &end);
  return end == tmp + len && isFiniteNum(v);
}

static bool matchWord(const char*& p, const char* word) {
  size_t n = strlen(word);
  if (strncmp(p, word, n) != 0) return false;
  p += n;
  return true;
}

static bool parseValue(const char*& p, Value& v) {
  if (*p == '"') {
    v.kind = V_STR;
    return parseString(p, v.str, sizeof(v.str));
  }
  if (matchWord(p, "true")) { v.kind = V_TRUE; return true; }
  if (matchWord(p, "false")) { v.kind = V_FALSE; return true; }
  if (matchWord(p, "null")) { v.kind = V_NULL; return true; }
  if (*p == '-' || isDigit(*p)) {
    v.kind = V_NUM;
    return parseNumber(p, v.num);
  }
  return false;  // objects / arrays / anything else
}

struct NumField {
  const char* key;
  OptNum Reading::*member;
  double minV, maxV;
};

// Same limits as the backend (DeviceReadingCreate): anything outside is a
// corrupted serial value, so it is rejected here instead of sent.
static const NumField NUM_FIELDS[] = {
    {"temperature", &Reading::temperature, -60, 100},
    {"humidity", &Reading::humidity, 0, 100},
    {"ax", &Reading::ax, -160, 160},
    {"ay", &Reading::ay, -160, 160},
    {"az", &Reading::az, -160, 160},
    {"gx", &Reading::gx, -2000, 2000},
    {"gy", &Reading::gy, -2000, 2000},
    {"gz", &Reading::gz, -2000, 2000},
    {"latitude", &Reading::latitude, -90, 90},
    {"longitude", &Reading::longitude, -180, 180},
};
static const size_t NUM_FIELD_COUNT = sizeof(NUM_FIELDS) / sizeof(NUM_FIELDS[0]);

static void clearReading(Reading& r) {
  OptNum none = {false, false, 0.0};
  for (size_t i = 0; i < NUM_FIELD_COUNT; ++i) r.*(NUM_FIELDS[i].member) = none;
  r.door = DOOR_NOT_SENT;
  r.gpsValid = TRI_NOT_SENT;
}

static ParseResult applyField(const char* key, const Value& v, Reading& out, char* err, size_t errSize) {
  for (size_t i = 0; i < NUM_FIELD_COUNT; ++i) {
    const NumField& f = NUM_FIELDS[i];
    if (strcmp(key, f.key) != 0) continue;
    OptNum& n = out.*(f.member);
    if (v.kind == V_NULL) {
      n.present = true;
      n.isNull = true;
      n.value = 0.0;
      return PARSE_OK;
    }
    if (v.kind != V_NUM) {
      setErr(err, errSize, "%s must be a number or null", key);
      return PARSE_BAD_VALUE;
    }
    if (v.num < f.minV || v.num > f.maxV) {
      setErr(err, errSize, "%s=%g out of range [%g, %g]", key, v.num, f.minV, f.maxV);
      return PARSE_BAD_VALUE;
    }
    n.present = true;
    n.isNull = false;
    n.value = v.num;
    return PARSE_OK;
  }
  if (strcmp(key, "door_status") == 0) {
    if (v.kind == V_NULL) { out.door = DOOR_NOT_SENT; return PARSE_OK; }
    if (v.kind == V_STR) {
      if (equalsIgnoreCase(v.str, "OPEN")) { out.door = DOOR_OPEN; return PARSE_OK; }
      if (equalsIgnoreCase(v.str, "CLOSED")) { out.door = DOOR_CLOSED; return PARSE_OK; }
      if (equalsIgnoreCase(v.str, "UNKNOWN")) { out.door = DOOR_UNKNOWN; return PARSE_OK; }
    }
    setErr(err, errSize, "door_status must be OPEN, CLOSED or UNKNOWN");
    return PARSE_BAD_VALUE;
  }
  if (strcmp(key, "gps_valid") == 0) {
    if (v.kind == V_TRUE) { out.gpsValid = TRI_TRUE; return PARSE_OK; }
    if (v.kind == V_FALSE) { out.gpsValid = TRI_FALSE; return PARSE_OK; }
    if (v.kind == V_NULL) { out.gpsValid = TRI_NOT_SENT; return PARSE_OK; }
    setErr(err, errSize, "gps_valid must be true, false or null");
    return PARSE_BAD_VALUE;
  }
  return PARSE_OK;  // unknown key: ignored (newer Arduino fields)
}

ParseResult parseReading(const char* line, Reading& out, char* err, size_t errSize) {
  clearReading(out);
  setErr(err, errSize, "%s", "");
  if (!line) return PARSE_EMPTY;
  if (strlen(line) > MAX_LINE) {
    setErr(err, errSize, "line longer than %u characters", (unsigned)MAX_LINE);
    return PARSE_TOO_LONG;
  }
  const char* p = line;
  skipWs(p);
  if (*p == '\0') return PARSE_EMPTY;
  if (*p != '{') {
    setErr(err, errSize, "line does not start with '{'");
    return PARSE_SYNTAX;
  }
  ++p;
  skipWs(p);
  if (*p == '}') {
    ++p;
  } else {
    for (;;) {
      char key[32];
      skipWs(p);
      if (!parseString(p, key, sizeof(key))) {
        setErr(err, errSize, "expected a quoted key near position %u", (unsigned)(p - line));
        return PARSE_SYNTAX;
      }
      skipWs(p);
      if (*p != ':') {
        setErr(err, errSize, "expected ':' after \"%s\"", key);
        return PARSE_SYNTAX;
      }
      ++p;
      skipWs(p);
      Value v;
      if (!parseValue(p, v)) {
        setErr(err, errSize, "bad value for \"%s\"", key);
        return PARSE_SYNTAX;
      }
      ParseResult r = applyField(key, v, out, err, errSize);
      if (r != PARSE_OK) return r;
      skipWs(p);
      if (*p == ',') { ++p; continue; }
      if (*p == '}') { ++p; break; }
      setErr(err, errSize, "expected ',' or '}' after \"%s\"", key);
      return PARSE_SYNTAX;
    }
  }
  skipWs(p);
  if (*p != '\0') {
    setErr(err, errSize, "unexpected text after the JSON object");
    return PARSE_SYNTAX;
  }
  bool any = out.door == DOOR_OPEN || out.door == DOOR_CLOSED;
  for (size_t i = 0; i < NUM_FIELD_COUNT && !any; ++i) {
    const OptNum& n = out.*(NUM_FIELDS[i].member);
    any = n.present && !n.isNull;
  }
  if (!any) {
    setErr(err, errSize, "no sensor values (all null)");
    return PARSE_NO_VALUES;
  }
  return PARSE_OK;
}

const char* parseResultName(ParseResult r) {
  switch (r) {
    case PARSE_OK: return "OK";
    case PARSE_EMPTY: return "EMPTY";
    case PARSE_TOO_LONG: return "TOO_LONG";
    case PARSE_SYNTAX: return "MALFORMED_JSON";
    case PARSE_BAD_VALUE: return "BAD_VALUE";
    case PARSE_NO_VALUES: return "NO_VALUES";
  }
  return "?";
}

// ---------------------------------------------------------------------------
// Payload
// ---------------------------------------------------------------------------
bool isSafeId(const char* id) {
  if (!id) return false;
  size_t n = strlen(id);
  if (n == 0 || n > 64) return false;
  for (size_t i = 0; i < n; ++i) {
    char c = id[i];
    bool ok = (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || isDigit(c) ||
              c == '-' || c == '_' || c == '.' || c == ':';
    if (!ok) return false;
  }
  return true;
}

struct Writer {
  char* buf;
  size_t size;
  size_t len;
  bool ok;
  bool first;

  void raw(const char* fmt, ...) {
    if (!ok) return;
    va_list ap;
    va_start(ap, fmt);
    int n = vsnprintf(buf + len, size - len, fmt, ap);
    va_end(ap);
    if (n < 0 || (size_t)n >= size - len) {
      ok = false;
      return;
    }
    len += (size_t)n;
  }
  void key(const char* k) {
    raw(first ? "\"%s\":" : ",\"%s\":", k);
    first = false;
  }
  void num(const char* k, const OptNum& v, int decimals) {
    if (!v.present) return;
    key(k);
    if (v.isNull) raw("null");
    else raw("%.*f", decimals, v.value);
  }
};

// days since 1970-01-01 -> civil date (Howard Hinnant's algorithm)
static void civilFromDays(long long z, int& y, unsigned& m, unsigned& d) {
  z += 719468;
  long long era = (z >= 0 ? z : z - 146096) / 146097;
  unsigned doe = (unsigned)(z - era * 146097);
  unsigned yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
  long long yy = (long long)yoe + era * 400;
  unsigned doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
  unsigned mp = (5 * doy + 2) / 153;
  d = doy - (153 * mp + 2) / 5 + 1;
  m = mp < 10 ? mp + 3 : mp - 9;
  y = (int)(yy + (m <= 2 ? 1 : 0));
}

size_t buildPayload(const Reading& r, const char* deviceId, const char* containerId,
                    long long epochSeconds, char* out, size_t outSize) {
  if (!out || outSize == 0) return 0;
  out[0] = '\0';
  if (!isSafeId(deviceId)) return 0;
  bool hasContainer = containerId && containerId[0] != '\0';
  if (hasContainer && !isSafeId(containerId)) return 0;

  Writer w = {out, outSize, 0, true, true};
  w.raw("{");
  w.key("device_id");
  w.raw("\"%s\"", deviceId);
  if (hasContainer) {
    w.key("container_id");
    w.raw("\"%s\"", containerId);
  }
  w.num("temperature", r.temperature, 2);
  w.num("humidity", r.humidity, 2);
  w.num("ax", r.ax, 3);
  w.num("ay", r.ay, 3);
  w.num("az", r.az, 3);
  w.num("gx", r.gx, 3);
  w.num("gy", r.gy, 3);
  w.num("gz", r.gz, 3);
  if (r.door != DOOR_NOT_SENT) {
    w.key("door_status");
    w.raw(r.door == DOOR_OPEN ? "\"OPEN\"" : r.door == DOOR_CLOSED ? "\"CLOSED\"" : "\"UNKNOWN\"");
  }
  if (r.gpsValid != TRI_NOT_SENT) {
    w.key("gps_valid");
    w.raw(r.gpsValid == TRI_TRUE ? "true" : "false");
  }
  w.num("latitude", r.latitude, 6);
  w.num("longitude", r.longitude, 6);
  if (epochSeconds > 0) {
    long long days = epochSeconds / 86400;
    long long secs = epochSeconds % 86400;
    int y;
    unsigned mo, d;
    civilFromDays(days, y, mo, d);
    w.key("recorded_at");
    w.raw("\"%04d-%02u-%02uT%02d:%02d:%02dZ\"", y, mo, d, (int)(secs / 3600),
          (int)((secs % 3600) / 60), (int)(secs % 60));
  }
  w.raw("}");
  if (!w.ok) {
    out[0] = '\0';
    return 0;
  }
  return w.len;
}

// ---------------------------------------------------------------------------
// PayloadQueue
// ---------------------------------------------------------------------------
PayloadQueue::PayloadQueue() : head_(0), count_(0), dropped_(0) {}

bool PayloadQueue::push(const char* body, size_t len, uint32_t createdMs, bool timed) {
  if (len >= MAX_PAYLOAD) {
    ++dropped_;
    return true;
  }
  bool droppedOldest = false;
  if (count_ == QUEUE_CAPACITY) {
    head_ = (head_ + 1) % QUEUE_CAPACITY;
    --count_;
    ++dropped_;
    droppedOldest = true;
  }
  QueuedPayload& slot = items_[(head_ + count_) % QUEUE_CAPACITY];
  memcpy(slot.body, body, len);
  slot.body[len] = '\0';
  slot.len = len;
  slot.createdMs = createdMs;
  slot.timed = timed;
  ++count_;
  return droppedOldest;
}

const QueuedPayload* PayloadQueue::front() const { return count_ ? &items_[head_] : 0; }

void PayloadQueue::pop() {
  if (!count_) return;
  head_ = (head_ + 1) % QUEUE_CAPACITY;
  --count_;
}

// ---------------------------------------------------------------------------
// HTTP handling
// ---------------------------------------------------------------------------
SendAction classifyHttp(int code) {
  if (code >= 200 && code < 300) return SEND_OK;
  if (code <= 0) return SEND_RETRY;  // HTTPClient: connection refused, timeout ...
  if (code == 408 || code == 429 || code >= 500) return SEND_RETRY;
  return SEND_DROP;
}

const char* httpHint(int code) {
  if (code >= 200 && code < 300) return "stored by CargoGuard";
  if (code <= 0) return "backend not reachable: check Wi-Fi, API_BASE_URL (laptop IP), firewall, uvicorn --host 0.0.0.0";
  if (code >= 300 && code < 400) return "redirect: check API_BASE_URL";
  switch (code) {
    case 401: return "wrong DEVICE_API_KEY: secrets.h must match the backend .env";
    case 404: return "device not registered, or container not found: register it (POST /containers/devices)";
    case 408: return "request timeout: will retry";
    case 409: return "device not linked to a container, or the container has no active shipment";
    case 422: return "backend rejected the values (see response)";
    case 429: return "too many requests: will retry later";
    case 503: return "backend has no DEVICE_API_KEY set (or is unavailable): will retry";
  }
  if (code >= 500) return "backend error: will retry";
  return "rejected by backend";
}

uint32_t backoffMs(uint32_t attempt, uint32_t baseMs, uint32_t maxMs) {
  uint32_t delay = baseMs;
  for (uint32_t i = 0; i < attempt && delay < maxMs; ++i) {
    delay = (delay > maxMs / 2) ? maxMs : delay * 2;
  }
  return delay > maxMs ? maxMs : delay;
}

}  // namespace cg
