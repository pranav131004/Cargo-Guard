import os
import sys

# Settings() needs these; tests never touch a real DB.
os.environ.setdefault("DATABASE_URL", "postgresql://test:test@localhost:5432/test")
os.environ.setdefault("JWT_SECRET", "test-secret")
# Existing tests check event detection after each reading; the throttle has
# its own tests (test_sensor_throttle.py), which set the interval themselves.
os.environ.setdefault("SENSOR_EVENTS_MIN_INTERVAL_SECONDS", "0")

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
