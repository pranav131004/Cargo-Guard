#!/usr/bin/env python3
"""CargoGuard API smoke tests. Run: python test_all_apis.py"""
import getpass, struct, zlib
from datetime import datetime, timezone
import requests

BASE = "http://127.0.0.1:8000"
TIMEOUT = 30
S = requests.Session()
TOKEN = None
RESULTS = []

def png_bytes(w=512, h=512):
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xffffffff)
    raw = b"".join(b"\x00" + bytes(((x*3+y*2+((x//32+y//32)%2)*35)%220)+20 for x in range(w)) for y in range(h))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">2I5B", w,h,8,0,0,0,0)) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")

def call(method, path, **kw):
    headers = kw.pop("headers", {})
    if TOKEN: headers["Authorization"] = "Bearer " + TOKEN
    return S.request(method, BASE + path, headers=headers, timeout=TIMEOUT, **kw)

def check(name, response, codes=(200,)):
    try: body = response.json()
    except Exception: body = response.text
    ok = response.status_code in codes
    RESULTS.append((name, ok, f"HTTP {response.status_code}" if ok else f"HTTP {response.status_code}: {str(body)[:400]}"))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + ("" if ok else f" — {RESULTS[-1][2]}"))
    return body if ok else None

def skip(name, why):
    RESULTS.append((name, False, why))
    print(f"[SKIP] {name} — {why}")

def main():
    global TOKEN
    print("\\n========== CARGOGUARD API TEST RUNNER ==========")
    print("API:", BASE)
    email = input("Existing officer email: ").strip()
    password = getpass.getpass("Officer password (hidden): ")

    try:
        check("GET /", call("GET", "/"))
    except requests.RequestException as e:
        print("Cannot connect to API. Start Uvicorn first:", e); return

    try:
        login = S.post(BASE + "/auth/login", json={"email": email, "password": password}, timeout=TIMEOUT)
        auth = check("POST /auth/login", login)
    except requests.RequestException as e:
        print("Login request failed:", e); return
    finally:
        password = None
    if not auth or not auth.get("access_token"):
        print("Login failed; protected tests stopped."); return
    TOKEN = auth["access_token"]
    check("GET /auth/me", call("GET", "/auth/me"))

    stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    shipment_id = scan_id = container_id = device_uuid = None

    payload = {"shipment_ref": f"CG-AUTO-{stamp}", "importer_name": "CargoGuard API Test",
               "exporter_name": "Test Exporter", "origin_country": "China", "destination_country": "India",
               "declared_contents": "Electronic components", "declared_category": "Electronics",
               "declared_weight_kg": 25, "declared_value": 10000}
    created = check("POST /shipments", call("POST", "/shipments", json=payload), (201,))
    if created: shipment_id = created.get("id")
    listed = check("GET /shipments", call("GET", "/shipments"))
    if listed is not None and shipment_id:
        RESULTS.append(("Created shipment appears in list", any(x.get("id")==shipment_id for x in listed), ""))
        print("[PASS] Created shipment appears in list" if RESULTS[-1][1] else "[FAIL] Created shipment appears in list")
    if shipment_id:
        got = check("GET /shipments/{shipment_id}", call("GET", f"/shipments/{shipment_id}"))
        if got: 
            ok = got.get("id") == shipment_id
            RESULTS.append(("Shipment ID matches", ok, "")); print("[PASS] Shipment ID matches" if ok else "[FAIL] Shipment ID matches")
    else: skip("Shipment-dependent checks", "Shipment creation failed")

    check("GET /dashboard/summary", call("GET", "/dashboard/summary"))

    if shipment_id:
        scan = check("POST /scans/upload (generated PNG)", call(
            "POST", "/scans/upload", data={"shipment_id": shipment_id},
            files={"image": ("cargoguard_test.png", png_bytes(), "image/png")}), (201,))
        if scan:
            scan_id = (scan.get("scan") or {}).get("id")
            RESULTS.append(("Scan response includes detections", isinstance(scan.get("detections"), list), ""))
            RESULTS.append(("Scan response includes risk assessment", isinstance(scan.get("risk_assessment"), dict), ""))
            print("[PASS] Scan response structure checks" if RESULTS[-1][1] else "[FAIL] Scan response structure checks")
        if scan_id: check("GET /scans/{scan_id}/results", call("GET", f"/scans/{scan_id}/results"))
        else: skip("GET /scans/{scan_id}/results", "Scan upload failed")

        decision = check("POST /inspections", call("POST", "/inspections", json={
            "shipment_id": shipment_id, "decision": "manual_inspection",
            "notes": "Automated API test only; not a real cargo decision."}), (200,201))
    else:
        skip("POST /scans/upload", "No test shipment")
        skip("POST /inspections", "No test shipment")

    history = check("GET /history", call("GET", "/history"))
    if history is not None and shipment_id:
        ok = any(x.get("shipment_id")==shipment_id for x in history)
        RESULTS.append(("Test inspection appears in history", ok, "")); print("[PASS] Test inspection appears in history" if ok else "[FAIL] Test inspection appears in history")

    container = check("POST /containers", call("POST", "/containers", json={
        "container_number": f"CGTEST{stamp}", "container_type": "standard",
        "seal_number": f"SEAL{stamp}", "status": "registered", "monitoring_mode": "simulated"}), (201,))
    if container: container_id = container.get("id")
    containers = check("GET /containers", call("GET", "/containers"))
    if containers is not None and container_id:
        ok = any(x.get("id")==container_id for x in containers)
        RESULTS.append(("Created container appears in list", ok, "")); print("[PASS] Created container appears in list" if ok else "[FAIL] Created container appears in list")
    if container_id:
        check("GET /containers/{container_id}", call("GET", f"/containers/{container_id}"))
        device = check("POST /containers/devices", call("POST", "/containers/devices", json={
            "device_id": f"CGTEST-ESP32-{stamp}", "container_id": container_id, "device_type": "ESP32"}), (201,))
        if device: device_uuid = device.get("id")
        devices = check("GET /containers/devices", call("GET", "/containers/devices"))
        if devices is not None and device_uuid:
            ok = any(x.get("id")==device_uuid for x in devices)
            RESULTS.append(("Created IoT device appears in list", ok, "")); print("[PASS] Created IoT device appears in list" if ok else "[FAIL] Created IoT device appears in list")
        if shipment_id:
            check("POST /containers/{id}/assign", call("POST", f"/containers/{container_id}/assign", json={"shipment_id":shipment_id}), (200,201))
        check("GET /containers/{id}/history", call("GET", f"/containers/{container_id}/history"))
        check("GET /containers/{id}/digital-twin", call("GET", f"/containers/{container_id}/digital-twin"))
    else:
        for n in ["GET /containers/{id}", "POST /containers/devices", "GET /containers/devices",
                  "POST /containers/{id}/assign", "GET /containers/{id}/history", "GET /containers/{id}/digital-twin"]:
            skip(n, "Container creation failed")

    if shipment_id:
        sensor = {"shipment_id":shipment_id, "device_id":f"CGTEST-ESP32-{stamp}",
                  "container_id":container_id, "iot_device_id":device_uuid,
                  "temperature_c":24.5, "humidity_percent":55, "door_open":False,
                  "latitude":19.076, "longitude":72.8777, "vibration_level":0.12,
                  "data_source":"automated_test", "data_quality":"simulated"}
        check("POST /sensors/readings", call("POST", "/sensors/readings", json=sensor), (201,))
        check("GET /sensors/shipments/{id}/readings", call("GET", f"/sensors/shipments/{shipment_id}/readings"))
        if container_id:
            check("GET /sensors/containers/{id}/readings", call("GET", f"/sensors/containers/{container_id}/readings"))
        else: skip("GET /sensors/containers/{id}/readings", "Container creation failed")
    else:
        for n in ["POST /sensors/readings", "GET /sensors/shipments/{id}/readings", "GET /sensors/containers/{id}/readings"]:
            skip(n, "Shipment creation failed")

    if container_id and shipment_id:
        check("POST /containers/{id}/release", call("POST", f"/containers/{container_id}/release"), (200,))

    passed = sum(ok for _,ok,_ in RESULTS); failed = len(RESULTS)-passed
    print("\\n=============== FINAL REPORT ===============")
    print(f"Checks: {len(RESULTS)} | Passed: {passed} | Failed/Skipped: {failed}")
    for name,ok,detail in RESULTS:
        if not ok: print(f"- {name}: {detail}")
    print("\\nIMPORTANT:")
    print("- The scan service is documented as mocked; this does not test YOLO accuracy.")
    print("- Sensor readings are simulated; this does not prove ESP32 hardware connectivity.")
    print("- Test shipment/container/device/inspection/sensor records are saved in the database.")
    print("- No account is registered, and credentials/token are not printed or saved.")

if __name__ == "__main__":
    main()
