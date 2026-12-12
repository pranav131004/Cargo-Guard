"""
Failed scans are never treated as usable scans:
  - never picked as a baseline or SSIM reference scan;
  - never counted as "pending review" on the dashboard.
"""
import uuid
from types import SimpleNamespace

from app.models.models import Scan
from app.routers import dashboard
from app.services.inspection_stages import STAGE_BASELINE, find_baseline_scan
from app.services.scan_comparison_service import find_reference_scan
from tests.test_inspection_stages import FakeSession, _scan


def test_failed_baseline_scan_is_never_the_baseline():
    ship = uuid.uuid4()
    failed = _scan(ship, STAGE_BASELINE, minutes=0, status="failed")
    stuck = _scan(ship, STAGE_BASELINE, minutes=1, status="processing")
    assert find_baseline_scan(FakeSession(failed, stuck), ship) is None

    good = _scan(ship, STAGE_BASELINE, minutes=5, status="completed")
    assert find_baseline_scan(FakeSession(failed, stuck, good), ship) is good


def test_failed_scan_is_never_the_ssim_reference():
    ship = uuid.uuid4()
    failed = _scan(ship, None, minutes=0, status="failed")
    new = _scan(ship, None, minutes=10, status="processing")
    assert find_reference_scan(FakeSession(failed, new), new) is None

    good = _scan(ship, None, minutes=5, status="completed")
    assert find_reference_scan(FakeSession(failed, good, new), new) is good


class _CountQuery:
    """Records the filters of a dashboard count query."""

    def __init__(self, log, what):
        self.log, self.what, self.filters = log, what, []
        log.append(self)

    def filter(self, *criteria):
        self.filters.extend(criteria)
        return self

    def group_by(self, *a):
        return self

    def order_by(self, *a):  # newer dashboard queries (cases, events); no filter
        return self

    def limit(self, *a):
        return self

    def options(self, *a):  # loader options (defer) on the events queries
        return self

    def scalar(self):
        return 0

    def all(self):
        return []


class _DashboardDB:
    def __init__(self):
        self.queries = []

    def query(self, *what):
        return _CountQuery(self.queries, what)


def _sql(criterion):
    return str(criterion.compile(compile_kwargs={"literal_binds": True}))


def test_pending_review_counts_only_processing_scans():
    db = _DashboardDB()
    dashboard.get_summary(db=db, current_officer=SimpleNamespace(id=uuid.uuid4()))

    status_filters = [
        _sql(c) for q in db.queries for c in q.filters
        if getattr(getattr(c, "left", None), "key", None) == "status"
        and getattr(c.left, "table", None) is Scan.__table__
    ]
    # Exactly one scan-status filter, and it is "processing" only:
    # failed (and completed) scans are not pending review.
    assert status_filters == ["scans.status = 'processing'"]
