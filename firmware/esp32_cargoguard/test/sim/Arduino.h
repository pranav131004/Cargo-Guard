// Host stand-in for the parts of the ESP32 Arduino core the sketch uses.
// Only for test/sim: lets the real esp32_cargoguard.ino run on a PC with a
// simulated clock, UART, Wi-Fi, NTP and backend.
#pragma once
#include <stdarg.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <time.h>

#include <deque>
#include <functional>
#include <map>
#include <string>
#include <vector>

#define HIGH 1
#define LOW 0
#define OUTPUT 1
#define SERIAL_8N1 0x800001c

class String {
 public:
  String() {}
  String(const char* c) : s_(c ? c : "") {}
  String(const std::string& s) : s_(s) {}
  const char* c_str() const { return s_.c_str(); }
  unsigned int length() const { return (unsigned int)s_.size(); }
 private:
  std::string s_;
};

namespace sim {
struct Request {
  std::string url, body;
  std::map<std::string, std::string> headers;
  uint64_t atMs;
};
struct Response {
  int code;
  std::string body;
  uint32_t latencyMs;
};

extern uint64_t clockMs;       // simulated time since boot
extern uint32_t millisOffset;  // added to clockMs for millis() (wrap tests)
extern std::string serialOut;  // everything printed on Serial (USB)
// UART bytes "on the wire": (arrival time, text)
extern std::deque<std::pair<uint64_t, std::string> > uartSchedule;
extern std::string uartBuffer;
extern size_t uartRxBufferSize;
extern bool uartBufferSetBeforeBegin;
extern bool uartBegun;
extern unsigned long uartBaud;
extern uint32_t uartConfig;
extern int uartRx, uartTx;
extern bool wifiAvailable;     // access point reachable
extern bool internetAvailable; // NTP reachable
extern int ledPin, ledState;
extern std::vector<Request> requests;
extern std::function<Response(const Request&)> server;
}  // namespace sim

inline uint32_t millis() { return (uint32_t)(sim::millisOffset + sim::clockMs); }
inline void delay(uint32_t ms) { sim::clockMs += ms; }
inline void pinMode(int pin, int) { sim::ledPin = pin; }
inline void digitalWrite(int pin, int v) {
  if (pin == sim::ledPin) sim::ledState = v;
}

class UsbSerial {
 public:
  void begin(unsigned long) {}
  void print(const char* s) { sim::serialOut += s; }
  void println() { sim::serialOut += "\r\n"; }
  void println(const char* s) { sim::serialOut += s; sim::serialOut += "\r\n"; }
  int printf(const char* fmt, ...) __attribute__((format(printf, 2, 3))) {
    char buf[1024];
    va_list ap;
    va_start(ap, fmt);
    int n = vsnprintf(buf, sizeof(buf), fmt, ap);
    va_end(ap);
    sim::serialOut += buf;
    return n;
  }
};

class HardwareSerial {
 public:
  void setRxBufferSize(size_t n) {
    sim::uartRxBufferSize = n;
    sim::uartBufferSetBeforeBegin = !sim::uartBegun;
  }
  void begin(unsigned long baud, uint32_t config, int rx, int tx) {
    sim::uartBegun = true;
    sim::uartBaud = baud;
    sim::uartConfig = config;
    sim::uartRx = rx;
    sim::uartTx = tx;
  }
  int available() {
    deliver();
    return (int)sim::uartBuffer.size();
  }
  int read() {
    deliver();
    if (sim::uartBuffer.empty()) return -1;
    unsigned char c = (unsigned char)sim::uartBuffer[0];
    sim::uartBuffer.erase(0, 1);
    return c;
  }
 private:
  // Bytes that arrived while the sketch was busy: like the real UART, only
  // uartRxBufferSize bytes are kept, the rest is lost.
  void deliver() {
    while (!sim::uartSchedule.empty() && sim::uartSchedule.front().first <= sim::clockMs) {
      sim::uartBuffer += sim::uartSchedule.front().second;
      sim::uartSchedule.pop_front();
    }
    if (sim::uartBuffer.size() > sim::uartRxBufferSize) sim::uartBuffer.resize(sim::uartRxBufferSize);
  }
};

extern UsbSerial Serial;
extern HardwareSerial Serial2;

// NTP (ESP32: configTime in esp32-hal-time.c)
void configTime(long gmtOffsetSec, int daylightOffsetSec, const char* server1, const char* server2);
