"""
storage_service.delete_file(): best-effort delete of GENERATED files.

It must never raise, must only delete inside UPLOAD_DIR (local mode) or the
configured bucket (Supabase mode), and is never used for original X-rays.
"""
import os

import pytest

from app.core.config import settings
from app.services import storage_service as storage


@pytest.fixture
def local_mode(monkeypatch, tmp_path):
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir()
    monkeypatch.setattr(settings, "upload_dir", str(upload_dir))
    monkeypatch.setattr(settings, "supabase_url", "")
    monkeypatch.setattr(settings, "supabase_service_key", "")
    return upload_dir


class _Bucket:
    def __init__(self, calls, fail=False):
        self.calls, self.fail = calls, fail

    def remove(self, names):
        if self.fail:
            raise RuntimeError("bucket unavailable")
        self.calls.append(list(names))


class _Client:
    def __init__(self, fail=False):
        self.calls, self.buckets, self.fail = [], [], fail
        self.storage = self

    def from_(self, bucket):
        self.buckets.append(bucket)
        return _Bucket(self.calls, self.fail)


@pytest.fixture
def supabase_mode(monkeypatch):
    monkeypatch.setattr(settings, "supabase_url", "https://example.supabase.co")
    monkeypatch.setattr(settings, "supabase_service_key", "test-key")
    monkeypatch.setattr(settings, "supabase_storage_bucket", "xray-scans")

    def use(client):
        monkeypatch.setattr(storage, "get_client", lambda: client)
        return client

    return use


def test_deletes_a_local_file_inside_upload_dir(local_mode):
    f = local_mode / "ssim_abc_highlighted.png"
    f.write_bytes(b"png")
    assert storage.delete_file(str(f)) is True
    assert not f.exists()


def test_refuses_a_local_file_outside_upload_dir(local_mode, tmp_path):
    outside = tmp_path / "elsewhere.png"
    outside.write_bytes(b"png")
    assert storage.delete_file(str(outside)) is False
    assert outside.exists()


def test_refuses_path_escaping_upload_dir(local_mode, tmp_path):
    outside = tmp_path / "secret.png"
    outside.write_bytes(b"x")
    sneaky = os.path.join(str(local_mode), "..", "secret.png")
    assert storage.delete_file(sneaky) is False
    assert outside.exists()


def test_refuses_the_upload_dir_itself(local_mode):
    assert storage.delete_file(str(local_mode)) is False
    assert local_mode.is_dir()


def test_missing_file_or_empty_path_is_not_an_error(local_mode):
    assert storage.delete_file(str(local_mode / "gone.png")) is False
    assert storage.delete_file("") is False
    assert storage.delete_file(None) is False


def test_supabase_removes_the_file_from_the_configured_bucket(supabase_mode):
    client = supabase_mode(_Client())
    assert storage.delete_file("xray-scans/ssim_abc_diff_map.png") is True
    assert client.buckets == ["xray-scans"]
    assert client.calls == [["ssim_abc_diff_map.png"]]


def test_supabase_refuses_another_bucket(supabase_mode):
    client = supabase_mode(_Client())
    assert storage.delete_file("other-bucket/file.png") is False
    assert client.calls == []


def test_supabase_error_returns_false_and_never_raises(supabase_mode):
    supabase_mode(_Client(fail=True))
    assert storage.delete_file("xray-scans/ssim_abc_diff_map.png") is False
