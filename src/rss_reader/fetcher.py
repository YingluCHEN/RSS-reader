from __future__ import annotations

import urllib.request
from urllib.parse import urlparse
from typing import Tuple, Optional


def fetch(url: str, etag: Optional[str] = None, last_modified: Optional[str] = None) -> Tuple[int, dict, bytes | None]:
    """Fetch URL with conditional headers.

    Returns: (status_code, headers, body or None for 304)
    """
    req = urllib.request.Request(url, headers={"User-Agent": "rss-reader/0.1"})
    if etag:
        req.add_header("If-None-Match", etag)
    if last_modified:
        req.add_header("If-Modified-Since", last_modified)

    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            code = resp.getcode()
            headers = {k.title(): v for k, v in resp.headers.items()}
            body = resp.read()
            return code, headers, body
    except urllib.error.HTTPError as e:
        if e.code == 304:
            return 304, dict(e.headers.items()), None
        raise

