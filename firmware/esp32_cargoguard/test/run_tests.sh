#!/usr/bin/env bash
# Host tests for the CargoGuard ESP32 firmware (no ESP32 needed).
#
#   bash firmware/esp32_cargoguard/test/run_tests.sh [--update-golden]
#
# Needs g++ (Linux, macOS, WSL or Git Bash/MSYS2 on Windows). Runs:
#   1. strict compile of the portable core (C++11 and C++17)
#   2. unit tests of the core (with AddressSanitizer/UBSan where available)
#   3. the REAL esp32_cargoguard.ino against simulated Serial2 / Wi-Fi / NTP /
#      backend, in several configurations
#   4. a check that a missing secrets.h stops the build with a clear message
#   5. golden payloads (exact bodies the firmware sends) are up to date; the
#      backend test tests/test_firmware_contract.py replays them
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
SKETCH="$(cd "$HERE/.." && pwd)"
CXX="${CXX:-g++}"
BUILD="$(mktemp -d)"
trap 'rm -rf "$BUILD"' EXIT
STRICT=(-Wall -Wextra -Werror)

echo "== 1. core compiles cleanly =="
for std in gnu++11 gnu++17; do
  "$CXX" -std=$std "${STRICT[@]}" -Wshadow -c "$SKETCH/cargoguard_core.cpp" -o "$BUILD/core_$std.o"
  echo "  ok  $std"
done

echo "== 2. core unit tests =="
SAN=(-fsanitize=address,undefined -fno-sanitize-recover=undefined)
if ! echo 'int main(){}' | "$CXX" -x c++ "${SAN[@]}" - -o "$BUILD/san" 2>/dev/null; then SAN=(); fi
"$CXX" -std=gnu++11 "${STRICT[@]}" -g "${SAN[@]}" -I"$SKETCH" \
  "$HERE/test_core.cpp" "$SKETCH/cargoguard_core.cpp" -o "$BUILD/test_core"
"$BUILD/test_core"

echo "== 3. sketch in the simulator =="
mkdir -p "$BUILD/sketch"
cp "$SKETCH/esp32_cargoguard.ino" "$BUILD/sketch/sketch.cpp"
cp "$SKETCH/cargoguard_core.h" "$SKETCH/cargoguard_core.cpp" "$BUILD/sketch/"
cp "$HERE/sim/sim_secrets.h" "$BUILD/sketch/secrets.h"   # fake values only

build_sim() {  # name, extra flags...
  local name="$1"; shift
  "$CXX" -std=gnu++11 "${STRICT[@]}" -g "${SAN[@]}" -I"$HERE/sim" -I"$BUILD/sketch" \
    -include "$HERE/sim/sim_prelude.h" "$@" \
    "$BUILD/sketch/sketch.cpp" "$BUILD/sketch/cargoguard_core.cpp" "$HERE/sim/sim_main.cpp" \
    -o "$BUILD/$name"
}
build_sim sim_default "-DSIM_API_BASE_URL=\"http://192.168.1.50:8000/\""
build_sim sim_door    "-DSIM_API_BASE_URL=\"http://192.168.1.50:8000\"" -DSIM_VARIANT=1 \
                      -DPOST_INTERVAL_MS=10000 "-DSIM_CONTAINER_ID=\"CONT-001\""
build_sim sim_unset   "-DSIM_API_BASE_URL=\"http://YOUR_LAPTOP_IP:8000\"" -DSIM_VARIANT=2
build_sim sim_https   "-DSIM_API_BASE_URL=\"https://cargoguard.example.com\"" -DSIM_VARIANT=3
"$BUILD/sim_default" "$BUILD/golden_payloads.json"
"$BUILD/sim_door"
"$BUILD/sim_unset"
"$BUILD/sim_https"

echo "== 4. missing secrets.h is reported =="
rm "$BUILD/sketch/secrets.h"
if "$CXX" -std=gnu++11 -I"$HERE/sim" -I"$BUILD/sketch" -include "$HERE/sim/sim_prelude.h" \
     -fsyntax-only "$BUILD/sketch/sketch.cpp" 2>"$BUILD/err.txt"; then
  echo "  FAIL: built without secrets.h"; exit 1
fi
grep -q "copy secrets.example.h to secrets.h" "$BUILD/err.txt" && echo "  ok  build stops: $(grep -o 'secrets.h missing[^"]*' "$BUILD/err.txt" | head -1)"

echo "== 5. golden payloads =="
GOLDEN="$HERE/golden_payloads.json"
if [ "${1:-}" = "--update-golden" ]; then
  cp "$BUILD/golden_payloads.json" "$GOLDEN"
  echo "  updated $GOLDEN"
elif ! diff -u "$GOLDEN" "$BUILD/golden_payloads.json"; then
  echo "  FAIL: firmware output changed; run with --update-golden and re-run the backend contract test"
  exit 1
else
  echo "  ok  golden_payloads.json matches the firmware"
fi
echo "ALL FIRMWARE HOST TESTS PASSED"
