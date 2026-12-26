"""Text and date helpers shared by every collector."""
from __future__ import annotations

import html
import re
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Iterable, Optional

NOW = datetime.now(timezone.utc)
STAMP = "%Y-%m-%dT%H:%M:%SZ"
GENERIC_USE = "See link for details"
FUTURE_SLACK = timedelta(days=1)

MAX_TEXT = 4000  # remote text is cut before any pattern runs over it, so a huge field cannot stall a run
USE_LIMIT = 260  # long enough for the page's purpose search to find what a tool is for
MAX_TOPICS = 8

PRERELEASE = re.compile(
    r"(alpha|beta|preview|canary|nightly|insider|snapshot|[-.\d\s]rc[-.\d\s]|-rc\b|\brc\d|milestone|-pre\b|"
    r"[-.+]dev\d*\b|\bdev (channel|build|release)\b|[-.]m\d+\b|\d[ab]\d+\b)", re.I)
_TAGS = re.compile(r"<[^>]+>")
_SPACE = re.compile(r"\s+")
_FRACTION = re.compile(r"\.(\d+)")
_OFFSET = re.compile(r"([+-]\d{2})(\d{2})$")


def clean(text: Optional[str], limit: int = USE_LIMIT) -> str:
    """Strip markup and collapse whitespace; trim on a word boundary."""
    text = (text or "")[:MAX_TEXT].encode("utf-8", "ignore").decode("utf-8")  # drops lone surrogates
    text = _TAGS.sub(" ", html.unescape(text))
    text = _SPACE.sub(" ", html.unescape(text)).strip()
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + "…"


def topic_tags(topics: Optional[Iterable[Optional[str]]]) -> str:
    """Repository topics as plain search words: 'key-value' -> 'key value', without repeats."""
    seen: "dict[str, None]" = {}
    for topic in topics or []:
        word = clean(str(topic or "").replace("-", " "), 40).lower()
        if word:
            seen.setdefault(word)
    return " ".join(list(seen)[:MAX_TOPICS])


def when(value: str) -> datetime:
    """Parse ISO 8601 or RFC 2822 dates into aware UTC datetimes."""
    value = value.strip()
    iso = _FRACTION.sub(lambda m: "." + m.group(1)[:6].ljust(6, "0"), value.replace("Z", "+00:00"))
    iso = _OFFSET.sub(r"\1:\2", iso)
    try:
        parsed = datetime.fromisoformat(iso)
    except ValueError:
        parsed = parsedate_to_datetime(value)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    try:
        return parsed.astimezone(timezone.utc)
    except OverflowError as error:  # year 1 or 9999 with an offset
        raise ValueError(f"date out of range: {value[:40]}") from error


def stamp(value: str) -> str:
    return when(value).strftime(STAMP)


def cutoff(days: int) -> str:
    return (NOW - timedelta(days=days)).strftime(STAMP)


def is_future(date: str) -> bool:
    return date > (NOW + FUTURE_SLACK).strftime(STAMP)


def version_of(tag: str, repo_name: str = "") -> str:
    """'kafka-v4.4.0' -> '4.4.0'."""
    version = re.sub(rf"^{re.escape(repo_name)}[-_@/ ]*", "", tag, flags=re.I) if repo_name else tag
    return re.sub(r"^(release[-_ ]?|v(?=\d))", "", version, flags=re.I) or tag


def item(name: str, use: Optional[str], url: str, date: str, kind: str, source: str, **extra: str) -> dict:
    """One row of the table. Empty optional fields are left out to keep data.json small."""
    row = {"name": clean(name, 120), "use": clean(use) or GENERIC_USE, "url": url,
           "date": stamp(date), "type": kind, "source": source}
    row.update({key: value for key, value in extra.items() if value})
    return row
