"""RSS, Atom and JSON feeds, plus Hacker News and Hugging Face."""
from __future__ import annotations

import html
import json
import re
import urllib.parse
import xml.etree.ElementTree as ET
from typing import Iterator, Tuple

from . import classify, net
from .text import MAX_TEXT, PRERELEASE, clean, is_future, item, stamp

RELEASE = re.compile(
    r"\b(releas(ed|es|e notes)|launch(ed|es)|now available|is out|is here|arrives|tagged|introducing|announcing|"
    r"unveils?|ships|debuts|first release|what's new|generally available|is now (available|ga|live|stable))\b", re.I)
VERSION = re.compile(r"\b\d+\.\d+")
_TRACKING = re.compile(r"[?&]utm_[^#]*")
_PARAGRAPH = re.compile(r"<p[^>]*>(.*?)</p>", re.S)
_HN_PREFIX = re.compile(r"^(Show|Launch) HN:\s*")
_HN_SPLIT = re.compile(r"\s+[–—-]\s+|:\s+")
FeedEntry = Tuple[str, str, str, str]


def parse_feed(raw: bytes) -> Iterator[FeedEntry]:
    """Yield (title, link, date, summary) from RSS, Atom or JSON Feed."""
    if raw.lstrip()[:1] == b"{":
        for entry in json.loads(raw)["items"]:
            if entry.get("title") and entry.get("url") and entry.get("date_published"):
                yield (entry["title"], entry["url"], entry["date_published"],
                       entry.get("summary") or entry.get("content_text") or "")
        return
    if b"<!ENTITY" in raw:  # entity declarations are how an XML file is made to expand without limit
        raise ValueError("feed declares XML entities")
    for element in ET.fromstring(raw.strip()).iter():
        if element.tag.split("}")[-1] not in ("item", "entry"):
            continue
        fields, link = {}, ""
        for child in element:
            tag = child.tag.split("}")[-1]
            if tag == "link":
                if child.get("rel", "alternate") == "alternate":
                    link = link or child.get("href") or (child.text or "").strip()
            else:
                fields.setdefault(tag, child.text or "")
        date = fields.get("published") or fields.get("pubDate") or fields.get("updated") or fields.get("date")
        if fields.get("title") and link and date:
            # Product Hunt puts the tagline in the first paragraph of the content.
            body = html.unescape(fields.get("description") or fields.get("summary") or fields.get("content") or "")
            first = _PARAGRAPH.search(body[:MAX_TEXT])
            yield fields["title"], link, date, first.group(1) if first else body


def split_hn(title: str) -> "list[str]":
    """'Show HN: Name – what it does' -> [name, what it does]"""
    title = _HN_PREFIX.sub("", html.unescape(title))
    parts = _HN_SPLIT.split(title, maxsplit=1)
    return parts if len(parts) == 2 else [title, ""]


def wanted(title: str, cfg: dict) -> bool:
    """Apply the per-feed headline filters from sources.json."""
    only = cfg.get("only_releases")
    if only:
        announces = RELEASE.search(title.replace("’", "'"))
        if not (announces or (only == "or_version" and VERSION.search(title))):
            return False
    if cfg.get("match") and not re.search(cfg["match"], title, re.I):
        return False
    if cfg.get("exclude") and re.search(cfg["exclude"], title, re.I):
        return False
    return not (cfg.get("skip_prereleases") and PRERELEASE.search(title))


def from_feed(cfg: dict, since: str) -> "list[dict]":
    rows = []
    for title, link, date, summary in parse_feed(net.get(cfg["url"])):
        title = html.unescape(title).strip()
        if not wanted(title, cfg):
            continue
        try:
            date = stamp(date)
        except (ValueError, TypeError):
            continue
        if date < since or is_future(date):
            continue
        if clean(summary).lower() in ("comments", "comment"):  # link aggregators have no description
            summary = ""
        if title.startswith("Launch HN:"):
            title, summary = split_hn(title)
        row = item(cfg.get("prefix", "") + title, summary, _TRACKING.sub("", link.strip()), date,
                   cfg["type"], cfg["name"], suite=cfg.get("suite", ""))
        rows.append(classify.classify(
            row, category=cfg.get("category", ""), licence=cfg.get("license", ""),
            category_fallback=cfg.get("category_hint", ""), licence_fallback=cfg.get("license_hint", "")))
    rows.sort(key=lambda row: row["date"], reverse=True)
    return rows[:cfg.get("limit", 40)]


def from_hn(cfg: dict, since: str) -> "list[dict]":
    query = urllib.parse.urlencode(
        {"tags": "show_hn", "numericFilters": f"points>{cfg['min_points']}", "hitsPerPage": 100})
    rows = []
    for hit in net.get_json("https://hn.algolia.com/api/v1/search_by_date?" + query)["hits"]:
        name, use = split_hn(hit["title"])
        link = hit.get("url") or f"https://news.ycombinator.com/item?id={hit['objectID']}"
        rows.append(classify.classify(item(name, use, link, hit["created_at"], "New tool", "Hacker News")))
    return rows


def from_hf(cfg: dict, since: str) -> "list[dict]":
    rows = []
    for model in net.get_json(f"https://huggingface.co/api/models?sort=trendingScore&limit={cfg['limit']}"):
        spdx = next((tag.split(":", 1)[1] for tag in model.get("tags", []) if tag.startswith("license:")), "")
        use = (model.get("pipeline_tag") or "AI model").replace("-", " ").capitalize()
        rows.append(item(model["id"], use, "https://huggingface.co/" + model["id"], model["createdAt"], "AI model",
                         "Hugging Face", category="AI & Machine Learning", lic=spdx,
                         license=classify.license_from_spdx(spdx)))
    return rows
