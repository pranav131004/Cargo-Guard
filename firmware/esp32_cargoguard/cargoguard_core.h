// CargoGuard ESP32 firmware - portable core (no Arduino / ESP32 headers).
//
// Everything here is plain C++ with fixed-size buffers (no heap), so it runs
// unchanged on the ESP32 and in the host unit tests (firmware test/ folder).
//
//   LineAssembler  collects bytes from Serial2 into complete lines
//   parseReading   parses + validates one Arduino JSON line (flat object)
//   buildPayload   builds the JSON body for POST /sensors/device-readings
//   PayloadQueue   small ring buffer for readings waiting to be sent
//   classifyHttp   what to do after an HTTP response (OK / RETRY / DROP)
//   backoffMs      exponential retry delay with a cap
#pragma once

#include <stddef.h>
#include <stdint.h>

namespace cg {

const size_t MAX_LINE = 384;      // Arduino lines are ~230 characters
const size_t MAX_PAYLOAD = 512;   // JSON body sent to the backend
const size_t QUEUE_CAPACITY = 20; // readings kept while the network is down

// ---------------------------------------------------------------------------
// Serial line assembly
// ---------------------------------------------------------------------------
class LineAssembler {
 public:
  LineAssembler();
  // Feed one byte. Returns true when a complete, non-empty line is ready
  // (read it with line()). '\r' is ignored, '\n' ends a line. A line longer
  // than MAX_LINE is discarded up to the next '\n' and counted in overflows().
  bool feed(char c);
  const char* line() const { return buf_; }
  uint32_t overflows() const { return overflows_; }

 private:
  char buf_[MAX_LINE + 1];
  size_t len_;
  bool discarding_;
  uint32_t overflows_;
};

// ---------------------------------------------------------------------------
// One Arduino reading
// ---------------------------------------------------------------------------
struct OptNum {
  bool present;  // key was in the JSON
  bool isNull;   // value was null (sensor not available)
  double value;
};

enum Door { DOOR_NOT_SENT = -1, DOOR_UNKNOWN = 0, DOOR_OPEN = 1, DOOR_CLOSED = 2 };
enum Tri { TRI_NOT_SENT = -1, TRI_FALSE = 0, TRI_TRUE = 1 };

struct Reading {
  OptNum temperature, humidity;
  OptNum ax, ay, az;
  OptNum gx, gy, gz;
  OptNum latitude, longitude;
  int door;      // Door
  int gpsValid;  // Tri (null -> TRI_NOT_SENT)
};

enum ParseResult {
  PARSE_OK = 0,
  PARSE_EMPTY,      // blank line
  PARSE_TOO_LONG,   // longer than MAX_LINE
  PARSE_SYNTAX,     // not a flat JSON object
  PARSE_BAD_VALUE,  // wrong type or out of the sensor's range
  PARSE_NO_VALUES   // valid JSON but no sensor value at all
};

// Parse and validate one line. Unknown keys are ignored. On failure `err`
// gets a short reason. Ranges match the backend's limits.
ParseResult parseReading(const char* line, Reading& out, char* err, size_t errSize);
const char* parseResultName(ParseResult r);

// True if every character is allowed in a device / container id
// (letters, digits, '-', '_', '.', ':'), and 1..64 characters long.
bool isSafeId(const char* id);

// Build the POST body. deviceId is required, containerId may be "" (the
// backend then uses the device's registered container). epochSeconds > 0
// adds "recorded_at" (UTC); 0 = not known (the backend uses its own time).
// Returns the length, or 0 if it does not fit / ids are unsafe.
size_t buildPayload(const Reading& r, const char* deviceId, const char* containerId,
                    long long epochSeconds, char* out, size_t outSize);

// ---------------------------------------------------------------------------
// Waiting readings
// ---------------------------------------------------------------------------
struct QueuedPayload {
  char body[MAX_PAYLOAD];
  size_t len;
  uint32_t createdMs;  // millis() when queued
  bool timed;          // body has its own recorded_at
};

class PayloadQueue {
 public:
  PayloadQueue();
  // Adds a copy. When full, the OLDEST entry is dropped (returns true then).
  bool push(const char* body, size_t len, uint32_t createdMs, bool timed);
  const QueuedPayload* front() const;
  void pop();
  size_t size() const { return count_; }
  bool empty() const { return count_ == 0; }
  uint32_t dropped() const { return dropped_; }

 private:
  QueuedPayload items_[QUEUE_CAPACITY];
  size_t head_, count_;
  uint32_t dropped_;
};

// ---------------------------------------------------------------------------
// HTTP result handling
// ---------------------------------------------------------------------------
enum SendAction {
  SEND_OK,     // 2xx: done
  SEND_RETRY,  // network error, timeout, 408, 429, 5xx: keep and retry later
  SEND_DROP    // other codes (401, 404, 409, 422 ...): the backend will keep
               // rejecting this reading, so it is dropped (reason logged)
};
SendAction classifyHttp(int code);
const char* httpHint(int code);  // one-line explanation for the serial log

// attempt 0 -> baseMs, doubling each time, never above maxMs.
uint32_t backoffMs(uint32_t attempt, uint32_t baseMs, uint32_t maxMs);

}  // namespace cg
