"""Whether the sources are due for a check.

GitHub starts scheduled runs late and drops many of them, so the workflow asks for a run several times an
hour and this module lets only about one of them an hour do the work. Used as:

    python3 -m radar.due docs/version.json 55   ->   prints "due=true" or "due=false"
"""
from __future__ import annotations

import json
import math
import sys
from datetime import datetime, timezone
from typing import Optional

STAMP = "%Y-%m-%dT%H:%M:%SZ"
DUE, NOT_DUE = "due=true", "due=false"


def _moment(value: object) -> Optional[datetime]:
    """The time a timestamp names, or None when it is not one of ours."""
    if not isinstance(value, str):
        return None
    try:
        return datetime.strptime(value, STAMP)
    except ValueError:
        return None


def is_due(last: object, now: str, min_minutes: float) -> bool:
    """True when the last check is at least `min_minutes` old. Anything unreadable counts as due."""
    before, current = _moment(last), _moment(now)
    if before is None or current is None:
        return True
    age = (current - before).total_seconds() / 60
    return age < 0 or age >= min_minutes  # a time in the future is a damaged record, so check again


def last_check(path: str) -> Optional[str]:
    """The `updated` time in a version file, or None when the file is missing or damaged."""
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return None
    updated = data.get("updated") if isinstance(data, dict) else None
    return updated if isinstance(updated, str) else None


def main(argv: "list[str]", now: Optional[str] = None) -> str:
    """The line to hand to GitHub Actions. Bad arguments mean "due", so a mistake never stops the checks."""
    if len(argv) < 2:
        return DUE
    try:
        min_minutes = float(argv[1])
    except ValueError:
        return DUE
    if not math.isfinite(min_minutes):
        return DUE
    now = now or datetime.now(timezone.utc).strftime(STAMP)
    return DUE if is_due(last_check(argv[0]), now, min_minutes) else NOT_DUE


if __name__ == "__main__":
    sys.stdout.write(main(sys.argv[1:]) + "\n")
