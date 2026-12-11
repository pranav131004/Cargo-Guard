// Host stand-in for the ESP32 HTTPClient library (test/sim only).
// POST hands the request to sim::server, which plays the CargoGuard backend.
#pragma once
#include "WiFi.h"

#define HTTPC_ERROR_CONNECTION_REFUSED (-1)
#define HTTPC_ERROR_READ_TIMEOUT (-11)

namespace sim {
extern int httpConnectTimeout, httpTimeout;
extern int httpOpen;  // begin() without end()
}

class HTTPClient {
 public:
  void setConnectTimeout(int32_t ms) { sim::httpConnectTimeout = ms; }
  void setTimeout(uint16_t ms) { sim::httpTimeout = ms; }
  bool begin(WiFiClient&, const String& url) {
    req_ = sim::Request();
    req_.url = url.c_str();
    ++sim::httpOpen;
    return true;
  }
  void addHeader(const String& name, const String& value) { req_.headers[name.c_str()] = value.c_str(); }
  int POST(uint8_t* payload, size_t size) {
    req_.body.assign((const char*)payload, size);
    req_.atMs = sim::clockMs;
    if (WiFi.status() != WL_CONNECTED) {
      sim::clockMs += 50;
      return HTTPC_ERROR_CONNECTION_REFUSED;
    }
    sim::requests.push_back(req_);
    sim::Response r = sim::server(req_);
    sim::clockMs += r.latencyMs;
    body_ = r.body;
    return r.code;
  }
  String getString() { return String(body_); }
  void end() { --sim::httpOpen; }
  static String errorToString(int code) {
    if (code == HTTPC_ERROR_CONNECTION_REFUSED) return String("connection refused");
    if (code == HTTPC_ERROR_READ_TIMEOUT) return String("read Timeout");
    return String("error");
  }
 private:
  sim::Request req_;
  std::string body_;
};
