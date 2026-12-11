// Host stand-in for the ESP32 WiFi library (test/sim only).
#pragma once
#include "Arduino.h"

typedef enum { WL_IDLE_STATUS = 0, WL_CONNECTED = 3, WL_CONNECT_FAILED = 4, WL_DISCONNECTED = 6 } wl_status_t;
typedef enum { WIFI_OFF = 0, WIFI_STA = 1 } wifi_mode_t;

class IPAddress {
 public:
  String toString() const { return String("192.168.1.77"); }
};

namespace sim {
extern int wifiBegins;
extern std::string wifiSsid, wifiPassword;
extern bool wifiConnected;
extern uint64_t wifiConnectAt;  // 0 = not connecting
extern int wifiMode;
extern bool wifiAutoReconnect;
}  // namespace sim

class WiFiClass {
 public:
  wl_status_t status() {
    if (!sim::wifiAvailable) {
      sim::wifiConnected = false;
      sim::wifiConnectAt = 0;
    }
    if (!sim::wifiConnected && sim::wifiConnectAt && sim::clockMs >= sim::wifiConnectAt) {
      sim::wifiConnected = true;
      sim::wifiConnectAt = 0;
    }
    return sim::wifiConnected ? WL_CONNECTED : WL_DISCONNECTED;
  }
  void begin(const char* ssid, const char* password) {
    ++sim::wifiBegins;
    sim::wifiSsid = ssid;
    sim::wifiPassword = password;
    sim::wifiConnectAt = sim::wifiAvailable ? sim::clockMs + 1500 : 0;  // association time
  }
  bool disconnect() {
    sim::wifiConnected = false;
    sim::wifiConnectAt = 0;
    return true;
  }
  bool mode(wifi_mode_t m) { sim::wifiMode = (int)m; return true; }
  bool setAutoReconnect(bool on) { sim::wifiAutoReconnect = on; return true; }
  IPAddress localIP() { return IPAddress(); }
  int8_t RSSI() { return -61; }
};

extern WiFiClass WiFi;

class WiFiClient {};
