"""Merging, de-duplication and the files the page reads."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import fetch


def row(name, source, date="2026-03-01T00:00:00Z", **extra):
    return {"name": name, "use": "A database", "url": "https://example.com/" + name.replace(" ", "-"), "date": date,
            "type": "New version", "source": source, "category": "Databases & Storage", "license": "Open source",
            **extra}


class MergeTest(unittest.TestCase):
    def test_dedupe_keeps_the_most_authoritative_source(self):
        kept = fetch.dedupe([row("Zxqv 2.0", "Some Blog"), row("zxqv-2.0", "GitHub Releases"),
                             row("ZXQV 2.0", "endoflife.date"), row("Other 1.0", "Some Blog")])
        self.assertEqual(sorted((item["name"], item["source"]) for item in kept),
                         [("Other 1.0", "Some Blog"), ("zxqv-2.0", "GitHub Releases")])

    def test_dedupe_prefers_the_newer_row_when_sources_rank_the_same(self):
        old, new = row("Weekly update", "Blog", "2026-03-01T00:00:00Z"), row("Weekly update", "Blog", "2026-03-08T00:00:00Z")
        for order in ([old, new], [new, old]):
            self.assertEqual(fetch.dedupe(order), [new])

    def test_dedupe_tells_apart_names_in_other_scripts_and_with_symbols(self):
        names = ["发布说明", "版本更新", "C++ 1.0", "C# 1.0", "C 1.0"]
        self.assertEqual(len(fetch.dedupe([row(name, "Blog") for name in names])), len(names))
        self.assertEqual(fetch.release_key(row("Zxqv_2.0 ", "Blog")), fetch.release_key(row("zxqv-2.0", "Blog")))

    def test_backfill_only_touches_rows_without_labels(self):
        labelled = row("Zxqv 2.0", "Some Blog")
        self.assertIs(fetch.backfill(labelled), labelled)
        bare = {key: value for key, value in labelled.items() if key not in ("category", "license")}
        self.assertEqual(fetch.backfill(bare)["category"], "Databases & Storage")

    def test_run_reports_a_failure_instead_of_raising(self):
        def broken():
            raise OSError("offline")
        self.assertEqual(fetch.run(fetch.Job("A", "Feed", "", lambda: [1]))[1:], ([1], None))
        _, rows, error = fetch.run(fetch.Job("B", "Feed", "", broken))
        self.assertIsNone(rows)
        self.assertIsInstance(error, OSError)

    def test_check_gives_one_result_per_source_and_keeps_only_https_rows(self):
        def broken():
            raise TimeoutError("slow")
        jobs = [fetch.Job("A", "Feed", "https://a.example", lambda: [row("One 1.0", "A"), {**row("Two", "A"), "url": "http://x"}]),
                fetch.Job("B", "Feed", "https://b.example", broken, "News")]
        results, found = fetch.check(jobs)
        self.assertEqual([item["name"] for item in found], ["One 1.0"])
        self.assertEqual(results[0], {"id": "A", "name": "A", "part": "", "kind": "Feed", "site": "https://a.example",
                                      "ok": True, "found": 2})
        self.assertEqual((results[1]["id"], results[1]["ok"], results[1]["code"], results[1]["error"]),
                         ("B: News", False, "timeout", "No answer in time"))

    def test_trending_is_checked_like_any_other_source(self):
        with mock.patch.object(fetch.github, "collect_trending", return_value={"daily": [1, 2], "updated": "x"}):
            trending, result = fetch.check_trending({})
        self.assertEqual((len(trending["daily"]), result["ok"], result["found"]), (2, True, 2))
        with mock.patch.object(fetch.github, "collect_trending", return_value=None):
            trending, result = fetch.check_trending({})
        self.assertEqual((trending, result["ok"], result["code"]), (None, False, "format"))
        self.assertEqual(fetch.check_trending({"enabled": False}), (None, None))

    def test_site_of(self):
        self.assertEqual(fetch.site_of("https://blog.example.com/feed.xml?x=1"), "https://blog.example.com")


class ConfigTest(unittest.TestCase):
    CFG = json.loads((fetch.ROOT / "sources.json").read_text("utf-8"))

    def test_every_source_in_sources_json_becomes_a_job(self):
        jobs = fetch.build_jobs(self.CFG, "2026-01-01T00:00:00Z")
        labels = [job.name for job in jobs]
        urls = [feed["url"] for feed in self.CFG["feeds"]]
        self.assertEqual(len(urls), len(set(urls)), "a feed is listed twice")
        self.assertEqual(len(jobs), len(urls) + 10)
        ids = [job.id for job in jobs] + ["GitHub Trending"]
        self.assertEqual(len(ids), len(set(ids)), "feeds that share a name need a different 'part' each")
        for label in ("Apache Software Foundation", "endoflife.date", "HashiCorp Releases", "JetBrains",
                      "CNCF Landscape", "GitHub top repos", "Hacker News"):
            self.assertIn(label, labels)
        self.assertTrue(all(job.site.startswith("https://") for job in jobs))

    def test_disabled_sources_are_left_out(self):
        cfg = {**self.CFG, "feeds": [], "apache": {"enabled": False}}
        self.assertNotIn("Apache Software Foundation", [job.name for job in fetch.build_jobs(cfg, "")])

    def test_feeds_are_https_and_use_known_categories_and_licences(self):
        from radar import classify
        models = {classify.OPEN, classify.PAID, classify.FREEMIUM, classify.FREE, classify.SOURCE_AVAILABLE}
        for feed in self.CFG["feeds"]:
            with self.subTest(feed=feed["name"]):
                self.assertTrue(feed["url"].startswith("https://"))
                self.assertIn(feed.get("category") or feed.get("category_hint") or classify.OTHER, classify.CATEGORIES)
                for key in ("license", "license_hint"):
                    self.assertIn(feed.get(key, classify.OPEN), models)


class WriteTest(unittest.TestCase):
    def test_writes_data_and_the_small_version_file(self):
        data = {"updated": "2026-03-02T00:00:00Z", "failed": [], "items": [row("Zxqv 2.0", "Blog"), row("Ünï 1", "Blog")]}
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(fetch, "STORE", Path(folder) / "data.json"), \
                mock.patch.object(fetch, "VERSION", Path(folder) / "version.json"):
            fetch.write(data)
            text = fetch.STORE.read_text("utf-8")
            self.assertEqual(json.loads(text), data)
            self.assertEqual(len(text.splitlines()), 4, "one row per line")
            self.assertEqual(json.loads(fetch.VERSION.read_text("utf-8")), {"updated": data["updated"], "count": 2})
            self.assertEqual(sorted(path.name for path in Path(folder).iterdir()), ["data.json", "version.json"])

    def test_a_run_records_the_check_list_and_keeps_rows_of_a_source_that_is_down(self):
        def broken():
            raise TimeoutError("slow")
        fresh = row("Fresh 2.0", "Good Feed", date=fetch.NOW.strftime(fetch.STAMP))
        kept = row("Kept 1.0", "Down Feed", date=fetch.NOW.strftime(fetch.STAMP))
        old_format = {"updated": "2026-03-01T00:00:00Z", "items": [kept], "trending": {"daily": ["earlier"]},
                      "sources": [{"name": "Down Feed", "kind": "Feed", "ok": True, "found": 1}]}
        jobs = [fetch.Job("Good Feed", "Feed", "https://good.example", lambda: [fresh]),
                fetch.Job("Down Feed", "Feed", "https://down.example", broken)]
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(fetch, "STORE", Path(folder) / "data.json"), \
                mock.patch.object(fetch, "VERSION", Path(folder) / "version.json"), \
                mock.patch.object(fetch, "build_jobs", return_value=jobs), \
                mock.patch.object(fetch.github, "collect_trending", return_value=None), \
                mock.patch.dict(fetch.os.environ, {"GITHUB_STEP_SUMMARY": str(Path(folder) / "summary.md")}):
            fetch.STORE.write_text(json.dumps(old_format), "utf-8")
            fetch.main()
            data = json.loads(fetch.STORE.read_text("utf-8"))
            summary = (Path(folder) / "summary.md").read_text("utf-8")
        self.assertEqual(sorted(item["name"] for item in data["items"]), ["Fresh 2.0", "Kept 1.0"])
        self.assertEqual(data["failed"], ["Down Feed", "GitHub Trending"])
        self.assertEqual(data["checks"], [data["updated"]])
        self.assertEqual(data["trending"], {"daily": ["earlier"]}, "the earlier list is kept when the page fails")
        by_id = {source["id"]: source for source in data["sources"]}
        self.assertEqual((by_id["Good Feed"]["status"], by_id["Good Feed"]["history"]), ("ok", "1"))
        self.assertEqual((by_id["Down Feed"]["status"], by_id["Down Feed"]["error"], by_id["Down Feed"]["down_since"]),
                         ("temporary", "No answer in time", data["updated"]))
        self.assertIn("1 of 3 sources answered", summary)
        self.assertIn("| Down Feed | Temporarily unavailable |", summary)

    def test_a_failed_write_keeps_the_previous_file(self):
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(fetch, "STORE", Path(folder) / "data.json"), \
                mock.patch.object(fetch, "VERSION", Path(folder) / "version.json"):
            fetch.STORE.write_text("previous", "utf-8")
            broken = {"updated": "x", "items": [row("Zxqv \ud800", "Blog")]}
            with self.assertRaises(UnicodeEncodeError):
                fetch.write(broken)
            self.assertEqual(fetch.STORE.read_text("utf-8"), "previous")


if __name__ == "__main__":
    unittest.main()
