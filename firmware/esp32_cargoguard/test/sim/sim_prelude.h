// Force-included before the sketch in the simulator build (g++ -include).
// The Arduino builder adds #include <Arduino.h> to every .ino; the real
// time() is replaced by the simulated clock (unsynced until NTP "answers").
#pragma once
#include "Arduino.h"
time_t sim_time(time_t* out);
#define time(x) sim_time(x)
