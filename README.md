# Release Radar

A searchable, sortable board of new software versions and newly launched tools.
Every entry shows what it is for, its category, whether it is open source or paid,
the suite or vendor behind it, and when it was released. A search by purpose, such as
"design instagram ads", also recommends well-known tools for the job with their G2, Capterra and
Trustpilot scores.

- **Live site:** https://www.releaseradar.wiki (also reachable at https://release-radar-five.vercel.app)
- **Data:** refreshed every hour by GitHub Actions; the page itself looks for new data every two minutes.

## What it reads

| Source | What it adds |
| --- | --- |
| 123 release feeds (RSS, Atom, JSON) | Vendor blogs and changelogs: languages, databases, browsers, cloud services, AI labs, Linux distributions, developer tools |
| Apache Software Foundation | Every release recorded at projects.apache.org, with each project's own description |
| CNCF Landscape | Releases of every graduated, incubating and sandbox project |
| endoflife.date | New release cycles and patch versions of about 490 products, grouped by vendor |
| HashiCorp release API | Terraform, Vault, Consul, Nomad, Packer and the rest of the suite |
| JetBrains release API | The latest stable build of each IDE |
| GitHub watch list | 133 hand-picked repositories, grouped into suites (Microsoft, Google, Meta, Vercel, Grafana Labs, Elastic, Docker, Eclipse) |
| GitHub top repositories | New stable releases from the 1,000 most-starred repositories |
| GitHub Trending | Today's trending repositories overall and for 14 languages, plus the weekly and monthly lists |
| Hacker News, Hugging Face, new GitHub projects | Newly launched tools and models |

## How it works

```
GitHub Actions (hourly)                     Vercel (static site)
  python fetch.py                             docs/index.html + js/ + styles/
    reads every source in sources.json        loads live/data.json
    labels category and licence               polls live/version.json every 2 minutes
    writes docs/data.json, docs/version.json  shows a notice when new releases arrive
    commits them to main  ───────────────►   /live/* is forwarded to the files on main
```

The site does not need a new deployment to show new data: `vercel.json` forwards
`/live/data.json` and `/live/version.json` to the copies on the `main` branch.
Deployments happen only when something other than the data changes. Before each deployment Vercel
runs `scripts/skip-deploy.sh`, which skips commits that touch only `docs/data.json` and
`docs/version.json`. Vercel clones just the newest few commits, so after a long run of data commits
the last deployed commit is no longer there to compare with; the script then builds the site rather
than fail, which also refreshes the copy of the data that ships with the site.

### The hourly check list

Every run records, for each source, whether it answered. `docs/data.json` keeps the last 48 hourly checks
per source, and the Sources tab shows them as a strip of ticks next to a status:

- **Available**: the latest check reached it.
- **Temporarily unavailable**: the latest check failed. The reason (timeout, server error, access refused …)
  and the time it was last reached are shown. Its earlier releases stay on the board.
- **Unavailable, likely permanent**: it has failed for 72 hours and at least 24 checks in a row, or 12 checks
  in a row with an answer that says the address is gone (HTTP 404 or 410, or the domain no longer resolves).
  It is still tried every hour,
  so it returns to Available by itself if it comes back; otherwise replace or remove its line in `sources.json`.

Sources that are down are listed first on the Sources tab and counted in the page header. Each run also
writes the same list to its summary page in GitHub Actions.

**Timing.** GitHub starts scheduled runs late and drops many of them, so `.github/workflows/update.yml` asks
for a run every ten minutes and `radar/due.py` lets a run do the work only when the last check is at least
55 minutes old. The other runs finish in a few seconds. A check therefore happens about once an hour, but
not on the minute, and an hour can still be missed when GitHub drops every attempt in it. When the last check
is more than 90 minutes old the page header says the hourly check is running late.

### Category and licence

`radar/classify.py` labels each row. Declared facts win over guesses:

1. A licence declared by GitHub (SPDX), the foundation (Apache, CNCF) or the vendor's API.
2. The curated catalog in `radar/catalog.json` (for example Windows is paid, VS Code is free).
3. Wording in the title and description ("open source", "free tier", "per seat").
4. Otherwise the licence is shown as **Unknown** rather than guessed.

Licence models: Open source, Paid, Freemium, Free, Source-available, Unknown.
Categories come from 20 keyword groups; the group with the most evidence wins.

## Change what it tracks

Edit `sources.json`. No code changes are needed.

- `feeds`: any RSS, Atom or JSON feed.
  - `only_releases: true` keeps only headlines that announce a release; `"or_version"` also keeps headlines with a version number.
  - `match` / `exclude`: regular expressions on the headline. `skip_prereleases` drops alphas, betas and release candidates.
  - `suite`, `category`, `license`: fixed labels for everything from that feed. `category_hint` and `license_hint` are used only when nothing better is found.
  - `prefix` puts the product name in front of bare version titles. `limit` caps rows per run (default 40).
  - `part`: a short label that tells apart several feeds of one publisher (required when two feeds share a `name`).
- `github_watch`: groups of `"owner/repo|Display Name"` with an optional `suite` and `category`.
- `apache`, `cncf`, `endoflife`, `hashicorp`, `jetbrains`: set `"enabled": false` to switch a suite off. `hashicorp.products` and `jetbrains.products` list the products to follow.
- `github_top.repos`: how many of the most-starred repositories to check.
- `github_trending.languages`: languages whose trending pages are added to the daily list.
- `hacker_news.min_points`, `github_new.min_stars`: raise these for fewer, more popular entries.
- `block_words`: rows containing any of these words are dropped.
- `keep_days`: how long rows stay on the board.
- `health.permanent_after_hours`, `health.permanent_after_checks`, `health.gone_after_checks`: when an outage is labelled likely permanent.

The schedule is the `cron` line in `.github/workflows/update.yml`.

### Search, recommendations and review scores

The search box reads each row's name, GitHub topics, description, category, suite, source and licence
(`docs/js/search.js`). Words are matched in their other forms ("design" finds "designer") and through
related words (`docs/js/vocabulary.js`: "ads" also finds advertising and marketing). Rows are ranked by
where the words appear, and a search of three or more words may miss one of them.

`docs/tools.json` is a hand-kept catalogue of well-known tools: what each is, what it is used for, its
licence, and its review scores. It does two jobs:

- **Recommendations.** A purpose search lists the catalogue tools that fit, ranked by how closely their
  stated purposes match and then by review scores (a score counts for more when more reviews stand behind it).
- **Review columns.** A release that belongs to a catalogue tool shows that tool's G2, Capterra and
  Trustpilot scores. Everything else shows "Not available".

The scores are a dated snapshot (`checked` in the file), read from search-engine listings of the three
sites, because all three refuse automated requests. A score is recorded only when the listing states it
plainly for that product; conflicting or thinly reviewed figures are left out. To add or correct one,
edit `docs/tools.json`: `ratings.g2`, `ratings.capterra` and `ratings.trustpilot` each take a `score`
out of 5, an optional `reviews` count and the `url` of the review page. Live scores would need the
official G2 and Trustpilot APIs, which require your own keys; Capterra has no public API. Check each
site's terms before republishing its scores commercially.

Icons come from each tool's own site (through Google's favicon service) or its GitHub account picture.
When neither has one, the icon of the source the row was found on is used, then a letter tile.

## Run it locally

    GITHUB_TOKEN=$(gh auth token) python3 fetch.py
    python3 -m http.server -d docs 8000

Then open http://localhost:8000. Python 3.9 or newer; nothing to install.
Without `GITHUB_TOKEN` the feeds and vendor APIs still work; the GitHub and CNCF sources are skipped
and reported on the Sources tab.

Run the tests:

    python3 -m unittest discover -s tests -t .
    node --test tests/js/search.test.mjs tests/js/catalog.test.mjs tests/js/board.test.mjs

## Layout

    fetch.py              runs every source, merges, de-duplicates, writes the data files
    sources.json          what to read
    radar/                collectors: feeds, github, suites (Apache, CNCF, endoflife, HashiCorp, JetBrains),
                          classify (category and licence), health (the hourly check list), due (is a check due?),
                          net (HTTP), text (dates and clean-up)
    docs/                 the site: index.html, js/ (ES modules, no build step), styles/, data.json,
                          tools.json (the tool catalogue with review scores)
    scripts/              skip-deploy.sh, which tells Vercel whether a commit needs a deployment
    tests/                unit tests (standard library unittest; tests/js for the page's search and catalogue)
    vercel.json           static hosting, security headers, the /live data forward, the deployment check

## Sources not included

- Releasebot: its feeds are a paid feature. With a subscription, add the feed URL under `feeds`.
- NewReleases.io: its API needs a key and follows only projects you pick; `github_watch` does the same job.
- OSS Insight: its public trending API has been withdrawn; GitHub Trending is read directly instead.

## Credits

Built by [Shenulal Bhaskaran](https://www.shenulal.com), CTIO and Solutions Architect at [HelloPixels](https://www.hellopixels.com), Dubai, United Arab Emirates.

Release data belongs to its publishers. Names and trademarks are the property of their owners.
