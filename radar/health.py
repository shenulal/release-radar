"""The hourly check list: for every source, whether it answered at each of the last 48 hourly checks,
since when it has been down, why, and whether the outage looks temporary or permanent."""
from __future__ import annotations

import http.client
import json
import socket
import urllib.error
import xml.etree.ElementTree as ET
from datetime import datetime
from typing import Optional

OK, TEMPORARY, PERMANENT = "ok", "temporary", "permanent"
REACHED, MISSED, NOT_CHECKED = "1", "0", "-"
SLOTS = 48  # two days of hourly checks
HOUR = len("2026-01-01T00")  # checks made within the same clock hour share one slot
STAMP = "%Y-%m-%dT%H:%M:%SZ"
# An outage is called permanent only on enough evidence: both a long time and many failed checks in a row,
# or a shorter run of answers that all say the address is gone.
DEFAULTS = {"permanent_after_hours": 72, "permanent_after_checks": 24, "gone_after_checks": 12}
# Answers that say the address itself no longer exists, rather than "try again later".
GONE = frozenset({"http_404", "http_410", "dns"})
_HTTP = {401: "Access refused", 403: "Access refused", 404: "Page not found", 410: "Removed by the publisher",
         429: "Too many requests"}


def describe(error: BaseException) -> "tuple[str, str]":
    """(short code, plain-language reason) for a failed check."""
    if isinstance(error, urllib.error.HTTPError):
        reason = _HTTP.get(error.code) or ("Server error" if error.code >= 500 else "Request refused")
        return f"http_{error.code}", f"{reason} (HTTP {error.code})"
    cause = getattr(error, "reason", error)
    if isinstance(cause, socket.gaierror):
        return "dns", "Address not found"
    if isinstance(cause, (TimeoutError, socket.timeout)):
        return "timeout", "No answer in time"
    if isinstance(error, (ET.ParseError, json.JSONDecodeError, KeyError, TypeError, AttributeError)):
        return "format", "The reply could not be read"
    if isinstance(error, RuntimeError) and "GITHUB_TOKEN" in str(error):
        return "config", "Needs a GitHub token"
    if isinstance(error, ValueError):
        return "format", "The reply could not be read"
    if isinstance(error, (OSError, http.client.HTTPException)):  # refused, reset or cut-short connections, TLS
        return "network", "Connection failed"
    return "error", (f"{type(error).__name__}: {error}"[:120] or "Unknown error")


def _stamp(value: object) -> str:
    """The value if it is a timestamp this module wrote, otherwise an empty string."""
    if not isinstance(value, str):
        return ""
    try:
        datetime.strptime(value, STAMP)
    except ValueError:
        return ""
    return value


def _hours_between(start: str, end: str) -> float:
    if not _stamp(start) or not _stamp(end):
        return 0.0
    return (datetime.strptime(end, STAMP) - datetime.strptime(start, STAMP)).total_seconds() / 3600


def status_of(streak: int, gone_streak: int, down_since: str, now: str, cfg: Optional[dict] = None) -> str:
    """ok while it answers; temporary while an outage is young; permanent once the evidence is strong.

    `streak` counts failed checks in a row, `gone_streak` those of them that said the address no longer exists.
    """
    if streak <= 0:
        return OK
    limits = {**DEFAULTS, **(cfg or {})}
    if gone_streak >= limits["gone_after_checks"]:
        return PERMANENT
    lasted = _hours_between(down_since, now) >= limits["permanent_after_hours"]
    return PERMANENT if lasted and streak >= limits["permanent_after_checks"] else TEMPORARY


def _earlier(previous: dict) -> "tuple[list[str], dict[str, dict]]":
    """The checks and sources of the last run, with anything malformed left out.

    Older data files have no check list, and a damaged one must not stop the hourly run.
    """
    checks = previous.get("checks")
    if not isinstance(checks, list) or not all(_stamp(stamp) for stamp in checks):
        checks = []  # history cannot be lined up with unreadable times, so it starts again
    sources = previous.get("sources")
    known = {}
    for entry in sources if isinstance(sources, list) else []:
        key = entry.get("id") or entry.get("name") if isinstance(entry, dict) else None
        if isinstance(key, str):
            known[key] = entry
    return checks[-SLOTS:], known


def _aligned(history: object, old_slots: int, same_hour: bool, kept_slots: int) -> str:
    """The earlier history, cut or padded so that it lines up with the checks that are kept."""
    if not isinstance(history, str) or not set(history) <= {REACHED, MISSED, NOT_CHECKED}:
        history = ""
    history = history[-old_slots:].rjust(old_slots, NOT_CHECKED) if old_slots else ""
    if same_hour:
        history = history[:-1]
    return history[-kept_slots:] if kept_slots else ""


def _entry(result: dict, earlier: dict, history: str, now: str, cfg: Optional[dict],
           same_hour: bool = False) -> dict:
    """One source's line in the check list. `same_hour` says this check replaces the last one's slot."""
    entry = {key: result[key] for key in ("id", "name", "kind", "site", "ok", "found")}
    entry.update(part=result.get("part", ""), history=history)
    if result["ok"]:
        entry.update(status=OK, last_ok=now)
        return {key: value for key, value in entry.items() if value != ""}
    code = result.get("code", "error")
    was_down = earlier.get("ok") is False
    gone_before = earlier.get("gone_checks") if was_down and isinstance(earlier.get("gone_checks"), int) else 0
    # A second check in the same clock hour replaces the first, so it must not be counted twice.
    gone_now = max(gone_before, 1) if same_hour else gone_before + 1
    gone_streak = gone_now if code in GONE else 0
    down_since = (_stamp(earlier.get("down_since")) if was_down else "") or now
    streak = len(history) - len(history.rstrip(MISSED))
    entry.update(status=status_of(streak, gone_streak, down_since, now, cfg), last_ok=_stamp(earlier.get("last_ok")),
                 down_since=down_since, code=code, error=result.get("error", ""), gone_checks=gone_streak)
    return {key: value for key, value in entry.items() if value != ""}


def record(previous: dict, results: "list[dict]", now: str, cfg: Optional[dict] = None) -> "tuple[list[str], list[dict]]":
    """Add this run to the check list.

    `results` holds one dict per source: id, name, kind, site, ok, found and, when it failed, code and error.
    Returns the times of the checks on record (oldest first) and the sources with their history.
    """
    old_checks, before = _earlier(previous if isinstance(previous, dict) else {})
    same_hour = bool(old_checks) and old_checks[-1][:HOUR] == now[:HOUR]
    kept = old_checks[:-1] if same_hour else old_checks
    checks = (kept + [now])[-SLOTS:]
    sources = []
    for result in results:
        earlier = before.get(result["id"], {})
        history = _aligned(earlier.get("history"), len(old_checks), same_hour, len(kept))
        history = (history + (REACHED if result["ok"] else MISSED))[-SLOTS:]
        sources.append(_entry(result, earlier, history, now, cfg, same_hour))
    return checks, sources


def _cell(value: object) -> str:
    """Text made safe for one cell of a Markdown table."""
    return str(value).replace("|", "/").replace("\n", " ").replace("\r", " ")


def summary(sources: "list[dict]", now: str) -> str:
    """Markdown for the GitHub Actions run page."""
    down = [source for source in sources if source["status"] != OK]
    checked = datetime.strptime(now, STAMP).strftime("%d %b %Y, %H:%M UTC")
    lines = [f"### Source check, {checked}", "",
             f"{len(sources) - len(down)} of {len(sources)} sources answered."]
    if down:
        lines += ["", "| Source | Status | Down since | Reason |", "| --- | --- | --- | --- |"]
        for source in sorted(down, key=lambda entry: (entry["status"] != PERMANENT, entry["id"])):
            label = "Unavailable, likely permanent" if source["status"] == PERMANENT else "Temporarily unavailable"
            lines.append(f"| {_cell(source['id'])} | {label} | {_cell(source.get('down_since', ''))} "
                         f"| {_cell(source.get('error', ''))} |")
    return "\n".join(lines) + "\n"
