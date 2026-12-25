"""HTTP access with retries. The GitHub token is only ever sent to api.github.com, never on to a redirect."""
from __future__ import annotations

import json
import logging
import os
import time
import urllib.error
import urllib.request
from typing import Any, Optional

log = logging.getLogger("radar")

USER_AGENT = "ReleaseRadar/2.0 (feed reader)"
TIMEOUT_SECONDS = 30
MAX_BYTES = 12_000_000
RETRY_STATUS = {429, 500, 502, 503, 504}
GITHUB_API = "https://api.github.com/"


def github_token() -> str:
    return os.getenv("GITHUB_TOKEN", "").strip()


def get(url: str, payload: Optional[bytes] = None, retries: int = 2) -> bytes:
    """Fetch a URL. Retries transient failures with a short backoff."""
    if not url.startswith(("https://", "http://")):
        raise ValueError(f"refusing non-http URL: {url[:60]}")
    last: Exception = RuntimeError("no attempt made")
    for attempt in range(retries + 1):
        try:
            request = urllib.request.Request(url, data=payload, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
            if url.startswith(GITHUB_API) and github_token():
                request.add_unredirected_header("Authorization", "Bearer " + github_token())
            with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as reply:
                return _body(reply, url)
        except urllib.error.HTTPError as error:
            last = error
            if error.code not in RETRY_STATUS:
                raise
        except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
            last = error
        if attempt < retries:
            time.sleep(2 * (attempt + 1))
    raise last


def _body(reply: Any, url: str) -> bytes:
    """The whole reply, or an error: a cut-off or oversized reply must never pass as complete."""
    body = reply.read(MAX_BYTES + 1)
    if len(body) > MAX_BYTES:
        raise ValueError(f"reply larger than {MAX_BYTES} bytes: {url[:60]}")
    declared = (getattr(reply, "headers", None) or {}).get("Content-Length", "")
    if declared.isdigit() and len(body) < int(declared):
        raise ConnectionError(f"reply cut short: {url[:60]}")
    return body


def get_json(url: str) -> Any:
    return json.loads(get(url))


def graphql(query: str, variables: Optional[dict] = None) -> dict:
    """Run a GitHub GraphQL query. Partial data is returned alongside errors."""
    if not github_token():
        raise RuntimeError("needs GITHUB_TOKEN (GitHub Actions supplies it automatically)")
    body = json.dumps({"query": query, "variables": variables or {}}).encode()
    reply = json.loads(get(GITHUB_API + "graphql", body))
    if not reply.get("data"):
        raise RuntimeError(str(reply.get("errors") or reply)[:200])
    return reply["data"]
