"""
Vibration / tilt formulas (app/services/sensor_imu.py) and the shared
reading preparation (app/services/sensor_ingestion.py): GPS rules,
calculated values, compatibility with ready-made values.
"""
import math

import pytest

from app.core.config import settings
from app.services.sensor_imu import (
    GRAVITY_MS2,
    acceleration_magnitude,
    motion_from_accel,
    tilt_degrees,
    vibration_ms2,
)
from app.services.sensor_ingestion import clean_gps, prepare_values

G = GRAVITY_MS2


@pytest.fixture(autouse=True)
def imu_defaults(monkeypatch):
    monkeypatch.setattr(settings, "sensor_imu_rest_vector", "0,0,1")
    monkeypatch.setattr(settings, "sensor_imu_static_tolerance_ms2", 1.5)
    monkeypatch.setattr(settings, "sensor_imu_min_magnitude_ms2", 2.0)


# --- formulas --------------------------------------------------------------

def test_magnitude_and_vibration_formulas():
    assert acceleration_magnitude(3.0, 4.0, 0.0) == pytest.approx(5.0)
    assert vibration_ms2(G) == pytest.approx(0.0)
    assert vibration_ms2(G + 2.5) == pytest.approx(2.5)
    assert vibration_ms2(G - 2.5) == pytest.approx(2.5)  # |.| either way


def test_sensor_at_rest_has_no_vibration_and_no_tilt():
    vibration, tilt, notes = motion_from_accel(0.0, 0.0, G)
    assert vibration == pytest.approx(0.0)
    assert tilt == pytest.approx(0.0)
    assert notes == []


def test_gravity_alone_is_never_vibration_whatever_the_mounting():
    # Same gravity, sensor mounted on its side: still ~0 vibration
    vibration, tilt, _ = motion_from_accel(G, 0.0, 0.0)
    assert vibration == pytest.approx(0.0)
    assert tilt == pytest.approx(90.0)


@pytest.mark.parametrize("deg", [10, 30, 45, 60])
def test_tilt_is_the_angle_from_the_rest_direction(deg):
    r = math.radians(deg)
    ax, az = G * math.sin(r), G * math.cos(r)
    _, tilt, _ = motion_from_accel(ax, 0.0, az)
    assert tilt == pytest.approx(deg, abs=0.01)


def test_rest_vector_is_configurable(monkeypatch):
    # Sensor mounted with x axis up: x-up reading is upright (0 deg)
    monkeypatch.setattr(settings, "sensor_imu_rest_vector", "1,0,0")
    _, tilt, _ = motion_from_accel(G, 0.0, 0.0)
    assert tilt == pytest.approx(0.0)
    assert tilt_degrees(0.0, 0.0, G, (1, 0, 0)) == pytest.approx(90.0)


def test_invalid_rest_vector_falls_back_to_z_up(monkeypatch):
    monkeypatch.setattr(settings, "sensor_imu_rest_vector", "not,a,vector")
    _, tilt, _ = motion_from_accel(0.0, 0.0, G)
    assert tilt == pytest.approx(0.0)
    monkeypatch.setattr(settings, "sensor_imu_rest_vector", "0,0,0")
    _, tilt, _ = motion_from_accel(0.0, 0.0, G)
    assert tilt == pytest.approx(0.0)


def test_accelerating_sensor_gives_vibration_but_no_tilt():
    # The real (non-stationary) sample received from the Arduino
    vibration, tilt, notes = motion_from_accel(17.293, -7.204, -10.910)
    assert vibration == pytest.approx(math.sqrt(17.293**2 + 7.204**2 + 10.910**2) - G, abs=1e-3)
    assert tilt is None
    assert "tilt not calculated" in notes[0]


def test_implausible_magnitude_gives_no_values():
    vibration, tilt, notes = motion_from_accel(0.0, 0.0, 0.0)  # sensor fault
    assert vibration is None and tilt is None
    assert "not plausible" in notes[0]


def test_incomplete_or_absent_sample():
    assert motion_from_accel(None, None, None) == (None, None, [])
    vibration, tilt, notes = motion_from_accel(0.1, None, 9.8)
    assert vibration is None and tilt is None and "incomplete" in notes[0]


# --- GPS rules ---------------------------------------------------------------

@pytest.mark.parametrize("gps_valid,lat,lon,expected", [
    (True, 19.07, 72.87, (True, 19.07, 72.87)),        # valid fix
    (None, 19.07, 72.87, (None, 19.07, 72.87)),        # older client: unknown flag, position used
    (False, None, None, (False, None, None)),          # Arduino "no fix"
    (False, 19.07, 72.87, (False, None, None)),        # says no fix: position ignored
    (True, 0.0, 0.0, (False, None, None)),             # 0,0 = no fix
    (None, 0, 0, (False, None, None)),
    (True, None, None, (False, None, None)),           # fix claimed, no position
    (None, 19.07, None, (False, None, None)),          # one coordinate only
    (None, 95.0, 72.87, (False, None, None)),          # out of range
    (None, None, None, (None, None, None)),            # nothing sent
])
def test_gps_rules(gps_valid, lat, lon, expected):
    assert clean_gps(gps_valid, lat, lon)[:3] == expected


# --- prepare_values ------------------------------------------------------------

def _values(**kw):
    base = {k: None for k in (
        "temperature_c", "humidity_percent", "door_open", "latitude", "longitude",
        "gps_valid", "vibration_level", "tilt",
        "accel_x", "accel_y", "accel_z", "gyro_x", "gyro_y", "gyro_z")}
    base.update(kw)
    return base


def test_raw_values_are_kept_and_motion_is_calculated():
    values, notes = prepare_values(_values(accel_x=0.0, accel_y=0.0, accel_z=G,
                                           gyro_x=1.5, gyro_y=-0.2, gyro_z=0.0))
    assert values["accel_z"] == G and values["gyro_x"] == 1.5
    assert values["vibration_level"] == pytest.approx(0.0)
    assert values["tilt"] == pytest.approx(0.0)
    assert notes == []


def test_ready_made_values_from_older_devices_are_kept():
    values, _ = prepare_values(_values(vibration_level=0.2, tilt=3.5,
                                       accel_x=0.0, accel_y=0.0, accel_z=G))
    assert values["vibration_level"] == 0.2 and values["tilt"] == 3.5


def test_invalid_gps_is_cleared_with_a_note():
    values, notes = prepare_values(_values(gps_valid=False, latitude=19.0, longitude=72.0))
    assert values["latitude"] is None and values["longitude"] is None
    assert values["gps_valid"] is False
    assert notes and "no fix" in notes[0]
