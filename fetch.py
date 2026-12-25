"""Release Radar: collects releases from public feeds and APIs into docs/data.json. Standard library only."""
from __future__ import annotations

import json
import logging
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Callable, Optional
from urllib.parse import urlsplit

from radar import classify, feeds, github, suites
from radar.text import NOW, STAMP, cutoff

ROOT = Path(__file__).parent
STORE = ROOT / "docs" / "data.json"
VERSION = ROOT / "docs" / "version.json"
WORKERS = 10
log = logging.getLogger("radar")

# When two sources report the same release, the row from the most authoritative source is kept.
PRIORITY = ["GitHub Releases", "Apache Software Foundation", "HashiCorp Releases", "JetBrains", "CNCF Landscape",
            "endoflife.date", "GitHub top repos"]
_KEY = re.compile(r"(?:[^\w.+#]|_)+")  # keeps letters of every script, and the + and # of C++ and C#
Job = "tuple[str, str, str, Callable[[], list]]"


def build_jobs(cfg: dict, since: str) -> "list[Job]":
    """(label, kind, homepage, callable) for every enabled source."""
    jobs = [(f["name"], "Feed", site_of(f["url"]), lambda f=f: feeds.from_feed(f, since)) for f in cfg["feeds"]]
    watched = [entry.partition("|")[0] for group in cfg["github_watch"] for entry in group["repos"]]
    top = {**cfg["github_top"], "skip": watched}
    optional = [
        ("github_watch", "GitHub watch list", "Product suite", "https://github.com",
         lambda: github.from_watch(cfg["github_watch"], since)),
        ("apache", "Apache Software Foundation", "Product suite", "https://projects.apache.org",
         lambda: suites.from_apache(cfg["apache"], since)),
        ("endoflife", "endoflife.date", "Product suite", "https://endoflife.date",
         lambda: suites.from_endoflife(cfg["endoflife"], since)),
        ("hashicorp", "HashiCorp Releases", "Product suite", "https://releases.hashicorp.com",
         lambda: suites.from_hashicorp(cfg["hashicorp"], since)),
        ("jetbrains", "JetBrains", "Product suite", "https://www.jetbrains.com",
         lambda: suites.from_jetbrains(cfg["jetbrains"], since)),
        ("cncf", "CNCF Landscape", "Product suite", "https://landscape.cncf.io",
         lambda: suites.from_cncf(cfg["cncf"], since)),
        ("github_top", "GitHub top repos", "GitHub", "https://github.com/search?q=stars%3A%3E1000&type=repositories",
         lambda: github.from_top(top, since)),
        ("github_new", "GitHub", "GitHub", "https://github.com/trending", lambda: github.from_new(cfg["github_new"], since)),
        ("hacker_news", "Hacker News", "Community", "https://news.ycombinator.com/show",
         lambda: feeds.from_hn(cfg["hacker_news"], since)),
        ("hugging_face", "Hugging Face", "Community", "https://huggingface.co/models",
         lambda: feeds.from_hf(cfg["hugging_face"], since)),
    ]
    for key, label, kind, site, call in optional:
        enabled = cfg[key].get("enabled", True) if isinstance(cfg[key], dict) else bool(cfg[key])
        if enabled:
            jobs.append((label, kind, site, call))
    return jobs


def site_of(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}"


def run(job: Job) -> "tuple[Job, Optional[list], str]":
    """One broken source must not stop the others; its earlier rows are kept."""
    try:
        return job, job[3](), ""
    except Exception as error:  # noqa: BLE001 - any failure of one source is reported, not fatal
        return job, None, f"{type(error).__name__}: {error}"[:160]


def release_key(row: dict) -> str:
    return _KEY.sub(" ", row["name"].lower()).strip()


def rank(row: dict) -> int:
    return PRIORITY.index(row["source"]) if row["source"] in PRIORITY else len(PRIORITY)


def dedupe(rows: "list[dict]") -> "list[dict]":
    """Keep one row per release name, preferring the most authoritative source."""
    best: "dict[str, dict]" = {}
    for row in rows:
        key = release_key(row)
        held = best.get(key)
        if held is None or (rank(row), held["date"]) < (rank(held), row["date"]):  # better source, then newer
            best[key] = row
    return list(best.values())


def backfill(row: dict) -> dict:
    """Rows saved by an older version have no category or licence yet."""
    return row if row.get("category") and row.get("license") else classify.classify(row)


def write(data: dict) -> None:
    """One row per line keeps the file small and the git history readable."""
    head = {key: value for key, value in data.items() if key != "items"}
    lines = ",\n".join(json.dumps(row, ensure_ascii=False, separators=(",", ":")) for row in data["items"])
    body = json.dumps(head, ensure_ascii=False, separators=(",", ":"))[:-1] + ',"items":[\n' + lines + "\n]}\n"
    _replace(STORE, body)
    # The page polls this tiny file and only downloads data.json again when it changes.
    _replace(VERSION, json.dumps({"updated": data["updated"], "count": len(data["items"])}) + "\n")


def _replace(path: Path, text: str) -> None:
    """Write next to the file, then swap: a failed write never leaves a half-written or empty file."""
    draft = path.with_name(path.name + ".tmp")
    draft.write_text(text, "utf-8")
    os.replace(draft, path)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
    cfg = json.loads((ROOT / "sources.json").read_text("utf-8"))
    since = cutoff(cfg["keep_days"])
    previous = json.loads(STORE.read_text("utf-8")) if STORE.exists() else {}
    merged = {(row["name"], row["url"]): backfill(row) for row in previous.get("items", [])}

    jobs = build_jobs(cfg, since)
    report: "dict[str, dict]" = {}
    with ThreadPoolExecutor(WORKERS) as pool:
        for (label, kind, site, _), rows, error in pool.map(run, jobs):
            entry = report.setdefault(label, {"name": label, "kind": kind, "site": site, "ok": True, "found": 0})
            if rows is None:
                entry["ok"] = False
                log.error("FAIL  %s: %s", label, error)
                continue
            entry["found"] += len(rows)
            log.info("ok    %s: %d", label, len(rows))
            merged.update({(row["name"], row["url"]): row for row in rows if row["url"].startswith("https://")})

    if not any(entry["ok"] for entry in report.values()):
        sys.exit("Every source failed; keeping the previous data.")
    words = "|".join(rf"(?<![a-z]){re.escape(word)}(?![a-z])" for word in cfg["block_words"])
    blocked = re.compile(words or r"(?!)", re.I)
    kept = [row for row in merged.values()
            if row["date"] >= since and not blocked.search(row["name"] + " " + row["use"])]
    items = sorted(dedupe(kept), key=lambda row: (row["date"], row["name"]), reverse=True)

    trending = None
    if cfg["github_trending"].get("enabled", True):
        try:
            trending = github.collect_trending(cfg["github_trending"])
        except Exception as error:  # noqa: BLE001 - keep yesterday's list rather than lose the run
            log.error("FAIL  GitHub trending: %s", error)
        report["GitHub Trending"] = {"name": "GitHub Trending", "kind": "GitHub", "site": "https://github.com/trending",
                                     "ok": trending is not None, "found": len((trending or {}).get("daily", []))}
    failed = sorted(name for name, entry in report.items() if not entry["ok"])
    write({"updated": NOW.strftime(STAMP), "failed": failed, "categories": classify.CATEGORIES,
           "sources": sorted(report.values(), key=lambda entry: (entry["kind"], entry["name"].lower())),
           "trending": trending or previous.get("trending"), "items": items})
    log.info("%d rows saved, %d of %d sources failed", len(items), len(failed), len(report))


if __name__ == "__main__":
    main()
