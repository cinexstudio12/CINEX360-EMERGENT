"""One clock for the API. Tests can replace app.state.now."""

from datetime import datetime, timezone


def utcnow() -> datetime:
    return datetime.now(timezone.utc)
