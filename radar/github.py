"""GitHub: watched repositories, the most-starred repositories, new projects and daily trending."""
from __future__ import annotations

import html
import logging
import re
import time
import urllib.parse
from datetime import timedelta
from typing import Iterable, Optional

from . import classify, net
from .text import NOW, PRERELEASE, clean, item, topic_tags, version_of

log = logging.getLogger("radar")

BATCH = 40
REPO_FIELDS = """fragment F on Repository {
  name nameWithOwner description url stargazerCount forkCount
  licenseInfo { spdxId } primaryLanguage { name }
  repositoryTopics(first: 8) { nodes { topic { name } } }
  releases(first: 5, orderBy: {field: CREATED_AT, direction: DESC}) {
    nodes { tagName url publishedAt isPrerelease isDraft } } }"""
TOP_QUERY = REPO_FIELDS + """
query($q: String!, $after: String) {
  search(type: REPOSITORY, query: $q, first: 50, after: $after) {
    pageInfo { hasNextPage endCursor }
    nodes { ...F } } }"""


def repo_topics(repo: dict) -> "list[str]":
    return [node["topic"]["name"] for node in (repo.get("repositoryTopics") or {}).get("nodes") or []]


def repo_hint(repo: dict) -> str:
    """Topics help the classifier. The language does not: a TypeScript app is not a language."""
    return " ".join(repo_topics(repo)).replace("-", " ")


def repo_license(repo: dict) -> "tuple[str, str]":
    spdx = (repo.get("licenseInfo") or {}).get("spdxId") or ""
    spdx = "" if spdx.upper() in ("NOASSERTION", "OTHER") else spdx
    return spdx, classify.license_from_spdx(spdx)


def release_rows(repo: dict, source: str, display: str = "", suite: str = "", category: str = "",
                 use: str = "") -> "list[dict]":
    """Stable releases of one repository, at most one per day."""
    rows, days = [], set()
    spdx, licence = repo_license(repo)
    tags = topic_tags(repo_topics(repo))
    for release in (repo.get("releases") or {}).get("nodes") or []:
        tag, published = release["tagName"], release["publishedAt"]
        if release["isDraft"] or release["isPrerelease"] or not published or PRERELEASE.search(tag):
            continue
        if published[:10] in days or not re.search(r"\d", tag):
            continue
        days.add(published[:10])
        row = item(f"{display or repo['name']} {version_of(tag, repo['name'])}", use or repo.get("description"),
                   release["url"], published, "New version", source, suite=suite, lic=spdx, tags=tags,
                   license=licence if licence != classify.UNKNOWN else "")
        rows.append(classify.classify(row, hint=repo_hint(repo), category=category,
                                      category_fallback="Developer Tools"))
    return rows


def fetch_repos(names: Iterable[str]) -> "dict[str, dict]":
    """Look up many repositories in a few GraphQL calls. Missing repositories are skipped.

    A failed batch is tolerated while another one answers; if every batch fails the last error is raised,
    so that the source is reported as not reached instead of as reached with nothing found.
    """
    names, found = list(dict.fromkeys(names)), {}
    answered, last_error = 0, None
    for start in range(0, len(names), BATCH):
        chunk = names[start:start + BATCH]
        parts = []
        for index, full_name in enumerate(chunk):
            owner, _, name = full_name.partition("/")
            if not re.fullmatch(r"[\w.-]+", owner) or not re.fullmatch(r"[\w.-]+", name):
                continue
            parts.append(f'r{index}: repository(owner: "{owner}", name: "{name}") {{ ...F }}')
        if not parts:
            continue
        try:
            data = net.graphql(REPO_FIELDS + "\nquery {\n" + "\n".join(parts) + "\n}")
        except (RuntimeError, OSError, ValueError) as error:  # this batch only; the others still count
            log.warning("GitHub batch skipped: %s", error)
            last_error = error
            continue
        answered += 1
        for index, full_name in enumerate(chunk):
            if data.get(f"r{index}"):
                found[full_name.lower()] = data[f"r{index}"]
    if last_error is not None and not answered:
        raise last_error
    return found


def from_watch(groups: "list[dict]", since: str) -> "list[dict]":
    """Releases of the hand-picked repositories in sources.json, grouped by suite."""
    wanted = [(group, *entry.partition("|")[::2]) for group in groups for entry in group["repos"]]
    repos = fetch_repos(full_name for _, full_name, _ in wanted)
    rows = []
    for group, full_name, display in wanted:
        repo = repos.get(full_name.lower())
        if repo:
            rows += release_rows(repo, "GitHub Releases", display, group.get("suite", ""), group.get("category", ""))
        else:
            log.warning("      watch list: %s not found", full_name)
    return rows


def from_top(cfg: dict, since: str) -> "list[dict]":
    """Stable releases from the most-starred repositories."""
    skip = {name.lower() for name in cfg.get("skip", [])}  # already covered by the watch list
    seen, rows, after, ceiling, error = set(), [], None, None, None
    while len(seen) < cfg["repos"]:
        query = f"stars:1000..{ceiling} sort:stars-desc" if ceiling else "stars:>1000 sort:stars-desc"
        page = None
        for attempt in range(3):
            try:
                page = net.graphql(TOP_QUERY, {"q": query, "after": after})["search"]
                break
            except (OSError, RuntimeError, KeyError) as failure:
                error = failure
                time.sleep(5 * (attempt + 1))
        if page is None:
            if rows:  # keep what was collected; the next run tries again
                log.warning("GitHub top repositories stopped at %d: %s", len(seen), error)
                break
            raise error or RuntimeError("GitHub search failed")
        repos = [node for node in page["nodes"] if node and node["nameWithOwner"] not in seen]
        for repo in repos[:cfg["repos"] - len(seen)]:
            seen.add(repo["nameWithOwner"])
            if repo["nameWithOwner"].lower() not in skip:
                rows += release_rows(repo, "GitHub top repos")
        if page["pageInfo"]["hasNextPage"]:
            after = page["pageInfo"]["endCursor"]
        elif repos:  # one search returns at most 1,000 repositories, so continue below the last star count
            after, ceiling = None, repos[-1]["stargazerCount"]
        else:
            break
    log.info("      checked %d top repositories", len(seen))
    return rows


def from_new(cfg: dict, since: str) -> "list[dict]":
    """Repositories created in the last two weeks that are gathering stars quickly."""
    created = (NOW - timedelta(days=14)).date()
    query = urllib.parse.urlencode(
        {"q": f"created:>{created} stars:>{cfg['min_stars']}", "sort": "stars", "per_page": cfg["limit"]})
    rows = []
    for repo in net.get_json("https://api.github.com/search/repositories?" + query)["items"]:
        spdx = (repo.get("license") or {}).get("spdx_id") or ""
        licence = classify.license_from_spdx(spdx)
        row = item(repo["full_name"], repo["description"], repo["html_url"], repo["created_at"], "New open source",
                   "GitHub", lic=spdx if licence != classify.UNKNOWN else "", tags=topic_tags(repo.get("topics")),
                   license=licence if licence != classify.UNKNOWN else "")
        hint = " ".join(repo.get("topics") or []).replace("-", " ")
        rows.append(classify.classify(row, hint=hint, category_fallback="Developer Tools"))
    return rows


# --- Trending -----------------------------------------------------------------------------------

_ARTICLE = re.compile(r'<article class="Box-row">(.*?)</article>', re.S)
_REPO = re.compile(r'<h2[^>]*>\s*<a[^>]*href="/([\w.-]+/[\w.-]+)"', re.S)
_DESCRIPTION = re.compile(r'<p class="col-9[^"]*">(.*?)</p>', re.S)
_LANGUAGE = re.compile(r'itemprop="programmingLanguage">([^<]+)<')
_GAINED = re.compile(r"([\d,]+)\s+stars?\s+(?:today|this week|this month)")
PERIODS = ("daily", "weekly", "monthly")


def _count(article: str, suffix: str) -> int:
    match = re.search(rf'href="/[\w.-]+/[\w.-]+/{suffix}"[^>]*>(.*?)</a>', article, re.S)
    digits = re.sub(r"\D", "", re.sub(r"<[^>]+>", "", match.group(1))) if match else ""
    return int(digits) if digits else 0


def parse_trending(page: str) -> "list[dict]":
    """Read the repositories listed on a github.com/trending page."""
    repos = []
    for article in _ARTICLE.findall(page):
        name = _REPO.search(article)
        if not name:
            continue
        description, language, gained = (_DESCRIPTION.search(article), _LANGUAGE.search(article),
                                         _GAINED.search(article))
        repos.append({
            "name": name.group(1), "url": "https://github.com/" + name.group(1),
            "use": clean(description.group(1) if description else "", 200),
            "language": html.unescape(language.group(1)).strip() if language else "",
            "stars": _count(article, "stargazers"), "forks": _count(article, "forks"),
            "gained": int(gained.group(1).replace(",", "")) if gained else 0})
    return repos


def trending_page(period: str, language: str = "") -> "list[dict]":
    path = "/" + urllib.parse.quote(language.lower()) if language else ""
    return parse_trending(net.get(f"https://github.com/trending{path}?since={period}").decode("utf-8", "replace"))


def enrich(repos: "list[dict]") -> "list[dict]":
    """Add category and licence. Licences need the GitHub API; without a token they stay unknown."""
    details: "dict[str, dict]" = {}
    if net.github_token():
        try:
            details = fetch_repos(repo["name"] for repo in repos)
        except (OSError, RuntimeError, ValueError) as error:
            log.warning("trending licences skipped: %s", error)
    enriched = []
    for repo in repos:
        detail = details.get(repo["name"].lower(), {})
        spdx, licence = repo_license(detail) if detail else ("", classify.UNKNOWN)
        own = " ".join((repo["name"].split("/")[-1], repo["use"]))
        category = classify.categorize(own, "Developer Tools", repo_hint(detail) if detail else "")
        enriched.append({**repo, "category": category, "license": licence,
                         **({"lic": spdx} if spdx else {})})
    return enriched


def collect_trending(cfg: dict, pause: float = 0.6) -> Optional[dict]:
    """Today's trending repositories overall and per language, plus the weekly and monthly lists."""
    result: "dict[str, list[dict]]" = {}
    for period in PERIODS:
        ranked = [{**repo, "rank": position} for position, repo in enumerate(trending_page(period), 1)]
        seen = {repo["name"] for repo in ranked}
        if period == "daily":
            for language in cfg.get("languages", []):
                time.sleep(pause)
                try:
                    extra = trending_page(period, language)
                except OSError as error:
                    log.warning("trending %s skipped: %s", language, error)
                    continue
                ranked += [repo for repo in extra if repo["name"] not in seen]
                seen.update(repo["name"] for repo in extra)
        result[period] = enrich(ranked)
        time.sleep(pause)
    if not result.get("daily"):
        return None
    return {"updated": NOW.strftime("%Y-%m-%dT%H:%M:%SZ"), **result}
