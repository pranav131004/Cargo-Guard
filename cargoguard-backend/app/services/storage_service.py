"""
Supabase Storage service.

Uploaded X-ray images are pushed to a Supabase Storage bucket, matching
the project's documented tech stack. If SUPABASE_URL / SUPABASE_SERVICE_KEY
aren't configured yet, this falls back to saving on local disk (the old
./uploads behavior) so the app keeps working before Supabase Storage is
set up — switch over automatically the moment those env vars are filled in.

Requires these settings (see app/core/config.py / .env.example):
  SUPABASE_URL
  SUPABASE_SERVICE_KEY   (Project Settings -> API -> service_role key,
                           NOT the anon/public key, since this runs
                           server-side and needs upload permission)
  SUPABASE_STORAGE_BUCKET (defaults to "xray-scans")
"""
import os
from functools import lru_cache

from supabase import create_client, Client

from app.core.config import settings


def _supabase_configured() -> bool:
    return bool(settings.supabase_url and settings.supabase_service_key)


@lru_cache
def get_client() -> Client:
    """Cached Supabase client — created once per process."""
    return create_client(settings.supabase_url, settings.supabase_service_key)


def upload_file(file_bytes: bytes, filename: str, content_type: str = "image/jpeg") -> str:
    """
    Uploads file_bytes under `filename`.

    Returns a storage_path to save in scans.image_path:
      - "<bucket>/<filename>"  when Supabase Storage is configured
      - "<upload_dir>/<filename>"  (local disk) as a fallback otherwise

    get_public_url() below only resolves the Supabase-backed form.
    """
    if _supabase_configured():
        client = get_client()
        bucket = settings.supabase_storage_bucket
        client.storage.from_(bucket).upload(
            path=filename,
            file=file_bytes,
            file_options={"content-type": content_type, "upsert": "true"},
        )
        return f"{bucket}/{filename}"

    # Fallback: local disk, same as the original implementation
    os.makedirs(settings.upload_dir, exist_ok=True)
    file_path = os.path.join(settings.upload_dir, filename)
    with open(file_path, "wb") as f:
        f.write(file_bytes)
    return file_path


def get_public_url(storage_path: str) -> str:
    """
    storage_path is "<bucket>/<filename>" as returned by upload_file()
    when Supabase Storage was used. Returns the public URL for that file
    (bucket must be public, or swap this for create_signed_url() if private).
    """
    if not _supabase_configured():
        # storage_path is just a local disk path in fallback mode — nothing to resolve.
        return storage_path

    bucket, _, filename = storage_path.partition("/")
    client = get_client()
    return client.storage.from_(bucket).get_public_url(filename)


def download_file(storage_path: str) -> bytes:
    """
    Reads back a file saved by upload_file(). Works for both forms of
    storage_path ("<bucket>/<filename>" on Supabase, or a local disk path).
    """
    if _supabase_configured() and not os.path.isfile(storage_path):
        bucket, _, filename = storage_path.partition("/")
        return get_client().storage.from_(bucket).download(filename)

    with open(storage_path, "rb") as f:
        return f.read()
