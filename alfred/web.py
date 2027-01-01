"""Small, bounded JSON lookups from fixed public services."""

from http.client import HTTPException
import json
from urllib.parse import urlencode
from urllib.request import Request, build_opener

from . import __version__
from .models import NoRedirect

MAX_BYTES = 1_000_000
TIMEOUT = 15


class LookupFailed(Exception):
    """A lookup could not be completed. The message is safe to show."""


def get_json(url: str, params: dict[str, str]) -> dict:
    request = Request(
        f"{url}?{urlencode(params)}",
        headers={"Accept": "application/json", "User-Agent": f"ALFRED/{__version__}"},
    )
    try:
        with build_opener(NoRedirect()).open(request, timeout=TIMEOUT) as response:
            raw = response.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError("response too large")
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError("unexpected response")
        return data
    except (HTTPException, OSError, ValueError, RecursionError) as exc:
        raise LookupFailed("The online service could not be reached. Check your connection and try again.") from exc
