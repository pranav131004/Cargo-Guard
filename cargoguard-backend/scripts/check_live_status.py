"""
CargoGuard live status check (read-only).

Run from the cargoguard-backend folder, with the backend's virtual
environment active:

    python scripts/check_live_status.py

It uses the same .env settings as the backend, but never prints the
database URL, keys or passwords. It only reads: the transaction is set to
READ ONLY on PostgreSQL and rolled back at the end, so no record is created,
changed or deleted.

It reports:
  1. whether the database answers, and how long a query takes
  2. how many database connections this database user holds (Supabase allows 15)
  3. each IoT device: container, last seen, ONLINE / STALE / OFFLINE
  4. readings stored in the last 5 minutes per container, and the newest one
  5. how long the Dashboard and Containers data take to build
"""
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from sqlalchemy import func, text  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.models.models import Container, IoTDevice, SensorReading  # noqa: E402
from app.services.digital_twin import age_seconds, freshness  # noqa: E402


def _age(seconds):
    if seconds is None:
        return "never"
    if seconds < 120:
        return f"{seconds:.0f} s ago"
    if seconds < 7200:
        return f"{seconds / 60:.0f} min ago"
    return f"{seconds / 3600:.1f} h ago"


def _num(value):
    return "?" if value is None else f"{float(value):g}"


def section(title):
    print(f"\n== {title}")


def main() -> int:
    postgres = settings.database_url.startswith("postgresql")
    now = datetime.now(timezone.utc)
    problems = []
    db = SessionLocal()
    try:
        # 1. Database
        section("1. Database connection")
        t = time.perf_counter()
        db.execute(text("SELECT 1"))
        print(f"OK, answered in {(time.perf_counter() - t) * 1000:.0f} ms")
        if postgres:
            db.execute(text("SET TRANSACTION READ ONLY"))
        print(f"Backend pool limit: {settings.db_pool_size} + {settings.db_max_overflow} overflow"
              f" (Supabase session pooler allows 15)")
        print(f"Event detection: at most every {settings.sensor_events_min_interval_seconds:g} s"
              " per shipment (door changes at once)")

        # 2. Connections held by this database user
        section("2. Database connections held by this user")
        if postgres:
            try:
                rows = db.execute(text(
                    "SELECT coalesce(state, 'unknown'), count(*) FROM pg_stat_activity "
                    "WHERE usename = current_user GROUP BY 1 ORDER BY 2 DESC"
                )).all()
                total = sum(int(c) for _, c in rows)
                print(f"{total} connection(s): " + ", ".join(f"{s} {c}" for s, c in rows))
                if total >= 13:
                    problems.append("Close to the 15-connection limit: is another backend still running?")
            except Exception as exc:  # noqa: BLE001 - permissions differ per project
                db.rollback()
                if postgres:
                    db.execute(text("SET TRANSACTION READ ONLY"))
                print(f"Not available for this user ({type(exc).__name__})")
        else:
            print("Not PostgreSQL; skipped")

        # 3. Devices
        section("3. IoT devices")
        containers = {c.id: c.container_number for c in db.query(Container.id, Container.container_number)}
        devices = db.query(IoTDevice).order_by(IoTDevice.device_id).all()
        if not devices:
            print("No registered devices")
        for d in devices:
            status = freshness(d.last_seen_at, now)
            print(f"{d.device_id:<22} container {containers.get(d.container_id, 'none'):<14} "
                  f"last seen {_age(age_seconds(d.last_seen_at, now)):<14} {status}")

        # 4. Readings in the last 5 minutes, per container with a device
        section("4. Sensor readings stored in the last 5 minutes")
        since = now - timedelta(minutes=5)
        for cid in sorted({d.container_id for d in devices if d.container_id},
                          key=lambda c: containers.get(c, "")):
            count = (
                db.query(func.count(SensorReading.id))
                .filter(SensorReading.container_id == cid, SensorReading.recorded_at >= since)
                .scalar()
            ) or 0
            newest = (
                db.query(SensorReading)
                .filter(SensorReading.container_id == cid)
                .order_by(SensorReading.recorded_at.desc())
                .first()
            )
            line = f"{containers.get(cid, cid)}: {count} reading(s)"
            if newest is not None:
                line += (f"; newest {_age(age_seconds(newest.recorded_at, now))}"
                         f" from {newest.device_id or '?'} ({newest.data_source or 'unknown'}),"
                         f" temp {_num(newest.temperature_c)} C, humidity {_num(newest.humidity_percent)}%,"
                         f" door {'open' if newest.door_open else 'closed' if newest.door_open is not None else '?'}")
            else:
                line += "; no readings stored yet"
            print(line)

        # 5. Dashboard and Containers data, timed (read-only service calls)
        section("5. Page data build time")
        from app.routers.dashboard import get_summary
        from app.services.container_status import container_statuses

        t = time.perf_counter()
        get_summary(db=db, current_officer=SimpleNamespace(id=None))
        dash = time.perf_counter() - t
        t = time.perf_counter()
        container_statuses(db, db.query(Container).all())
        cont = time.perf_counter() - t
        print(f"Dashboard summary: {dash:.2f} s")
        print(f"Containers with live status: {cont:.2f} s")
        if dash > 5 or cont > 5:
            problems.append("A page takes over 5 s to build")
    finally:
        db.rollback()
        db.close()

    section("Result")
    if problems:
        for p in problems:
            print(f"CHECK: {p}")
    else:
        print("No problems found")
    return 0


if __name__ == "__main__":
    from sqlalchemy.exc import DBAPIError
    from app.core.db_errors import describe, is_connection_error
    try:
        sys.exit(main())
    except DBAPIError as exc:
        if not is_connection_error(exc):
            raise
        print(f"\nFAILED: {describe(exc)}")
        sys.exit(2)
