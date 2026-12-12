"""
Plain-language reasons for "the database cannot be reached".

Used at startup and for API responses, so a lost internet connection or a
full Supabase pooler is reported as such instead of a long traceback or a
browser "cannot reach server" error. The text never contains the database
URL, user name or password.
"""
from sqlalchemy.exc import DBAPIError, OperationalError


def is_connection_error(exc: BaseException) -> bool:
    """True for errors that mean the database could not be reached at all."""
    if isinstance(exc, OperationalError):
        return True
    return isinstance(exc, DBAPIError) and bool(getattr(exc, "connection_invalidated", False))


def describe(exc: BaseException) -> str:
    text = str(getattr(exc, "orig", None) or exc).lower()
    if "could not translate host name" in text or "name or service not known" in text \
            or "nodename nor servname" in text or "no such host" in text:
        return ("Database unreachable: this computer cannot look up the Supabase address. "
                "Check the internet connection (Wi-Fi / hotspot) and DNS, then try again.")
    if "max clients reached" in text or "emaxconnsession" in text or "too many connections" in text:
        return ("Database busy: the Supabase connection limit is reached. Close other running "
                "backends (or other apps using the same Supabase project) and try again.")
    if "timeout" in text or "timed out" in text:
        return ("Database unreachable: the connection to Supabase timed out. "
                "Check the internet connection and try again.")
    if "password authentication failed" in text or "authentication" in text:
        return "Database login failed: check DATABASE_URL in the backend .env file."
    if "connection refused" in text or "could not connect" in text or "server closed" in text:
        return ("Database unreachable: Supabase refused or dropped the connection. "
                "Check the internet connection and try again.")
    return "Database unavailable. Check the internet connection and the backend terminal for details."
