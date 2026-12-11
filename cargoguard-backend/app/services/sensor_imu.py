"""
Vibration and tilt from raw MPU6050 accelerometer values.

The Arduino sends one accelerometer sample per reading (about once a second):
    ax, ay, az  in m/s^2   (raw / 16384 * 9.80665 -> the MPU6050 default
                            full-scale range of +-2 g, so values clip at
                            about +-19.6 m/s^2)
    gx, gy, gz  in deg/s   (raw / 131 -> default +-250 deg/s range)

Formulas (g = 9.80665 m/s^2)
----------------------------
  acceleration magnitude   |a| = sqrt(ax^2 + ay^2 + az^2)

  vibration (m/s^2)        v = | |a| - g |
      How far the total acceleration is from gravity alone. A container at
      rest reads |a| close to g, so v is close to 0 regardless of how the
      sensor is mounted. Gravity itself never counts as vibration.

  tilt (degrees)           tilt = acos( (a . r) / (|a| * |r|) )
      The angle between the measured gravity direction and r, the direction
      gravity has when the container stands normally
      (SENSOR_IMU_REST_VECTOR, default "0,0,1" = z axis up). 0 deg = upright.

When the values are NOT calculated (left empty, with a note):
  - any of ax/ay/az missing                       -> no vibration, no tilt
  - |a| < SENSOR_IMU_MIN_MAGNITUDE_MS2 (2.0)       -> implausible for a
    container on the ground (sensor fault / free fall): no vibration, no tilt
  - | |a| - g | > SENSOR_IMU_STATIC_TOLERANCE_MS2 (1.5)
                                                   -> vibration is calculated,
    but tilt is not: while the sensor accelerates, one sample cannot separate
    gravity from motion, so its direction is not the tilt

Assumptions and limitations
---------------------------
  - Not calibrated: the MPU6050 has a per-chip offset (often up to ~0.5 m/s^2
    per axis). Until you calibrate, a sensor at rest may show a small non-zero
    vibration, and the rest vector must be measured for your mounting
    (README "MPU6050 calibration").
  - One sample per second cannot measure real vibration (frequency, RMS);
    v is a single instantaneous value. That is why a HIGH_VIBRATION or
    HIGH_TILT event from these values needs SENSOR_IMU_MIN_CONSECUTIVE (3)
    back-to-back readings over the limit: one bump is not an event, and no
    single reading ever means cargo damage.
  - +-2 g full scale: hard knocks above ~2 g clip, so v under-reports them.
  - The gyroscope values are stored but not used for events yet.
"""
import math
from typing import List, Optional, Sequence, Tuple

from app.core.config import settings

GRAVITY_MS2 = 9.80665


def _rest_vector() -> Tuple[float, float, float]:
    """SENSOR_IMU_REST_VECTOR as a direction. Falls back to z-up if invalid."""
    try:
        parts = [float(p) for p in str(settings.sensor_imu_rest_vector).split(",")]
        if len(parts) == 3 and any(abs(p) > 0 for p in parts) and all(math.isfinite(p) for p in parts):
            return parts[0], parts[1], parts[2]
    except (TypeError, ValueError):
        pass
    return 0.0, 0.0, 1.0


def acceleration_magnitude(ax: float, ay: float, az: float) -> float:
    return math.sqrt(ax * ax + ay * ay + az * az)


def vibration_ms2(magnitude: float) -> float:
    return abs(magnitude - GRAVITY_MS2)


def tilt_degrees(ax: float, ay: float, az: float, rest: Sequence[float]) -> float:
    mag = acceleration_magnitude(ax, ay, az)
    rest_mag = math.sqrt(sum(c * c for c in rest))
    cos = (ax * rest[0] + ay * rest[1] + az * rest[2]) / (mag * rest_mag)
    return math.degrees(math.acos(max(-1.0, min(1.0, cos))))


def motion_from_accel(
    ax: Optional[float], ay: Optional[float], az: Optional[float]
) -> Tuple[Optional[float], Optional[float], List[str]]:
    """
    (vibration m/s^2, tilt degrees, notes) from one accelerometer sample.
    Values that cannot be trusted come back as None with a note explaining why.
    """
    if ax is None or ay is None or az is None:
        if ax is None and ay is None and az is None:
            return None, None, []
        return None, None, ["Accelerometer sample incomplete: vibration and tilt not calculated."]

    mag = acceleration_magnitude(ax, ay, az)
    if mag < settings.sensor_imu_min_magnitude_ms2:
        return None, None, [
            f"Acceleration magnitude {mag:.2f} m/s^2 is not plausible for a container "
            "(sensor fault or free fall): vibration and tilt not calculated."
        ]

    vibration = round(vibration_ms2(mag), 3)
    if vibration > settings.sensor_imu_static_tolerance_ms2:
        return vibration, None, [
            f"Sensor accelerating (|a| = {mag:.2f} m/s^2, {vibration:.2f} m/s^2 from 1 g): "
            "tilt not calculated from this sample."
        ]
    return vibration, round(tilt_degrees(ax, ay, az, _rest_vector()), 2), []
