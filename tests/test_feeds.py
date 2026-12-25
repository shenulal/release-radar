"""Feed parsing and headline filters. No network: net.get is replaced."""
import json
import unittest
from unittest import mock

from radar import feeds

RSS = b"""<?xml version="1.0"?><rss><channel>
<item><title>Zxqv 2.0 released</title><link>https://example.com/a?utm_source=rss</link>
<pubDate>Wed, 04 Mar 2026 05:06:07 GMT</pubDate><description>&lt;p&gt;A database&lt;/p&gt;&lt;p&gt;More&lt;/p&gt;</description></item>
<item><title>Zxqv 2.1 beta released</title><link>https://example.com/b</link>
<pubDate>Thu, 05 Mar 2026 05:06:07 GMT</pubDate>
<description>&lt;a href="https://example.com/t"&gt;Comments&lt;/a&gt;</description></item>
<item><title>Our team offsite</title><link>https://example.com/c</link>
<pubDate>Fri, 06 Mar 2026 05:06:07 GMT</pubDate></item>
<item><title>No date 1.0 released</title><link>https://example.com/d</link></item>
</channel></rss>"""
ATOM = b"""<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>v1.2.3</title>
<link rel="alternate" href="https://example.com/r"/><link rel="edit" href="https://example.com/edit"/>
<updated>2026-03-04T05:06:07Z</updated><summary>Fixes</summary></entry></feed>"""
JSON_FEED = json.dumps({"items": [
    {"title": "Zxqv 3", "url": "https://example.com/j", "date_published": "2026-03-04T05:06:07Z", "summary": "S"},
    {"title": "No link"}]}).encode()
CFG = {"name": "Zxqv Blog", "url": "https://example.com/feed", "type": "New version"}


class ParseTest(unittest.TestCase):
    def test_reads_rss_atom_and_json_feed(self):
        self.assertEqual([entry[0] for entry in feeds.parse_feed(RSS)],
                         ["Zxqv 2.0 released", "Zxqv 2.1 beta released", "Our team offsite"])
        self.assertEqual(list(feeds.parse_feed(ATOM)),
                         [("v1.2.3", "https://example.com/r", "2026-03-04T05:06:07Z", "Fixes")])
        self.assertEqual([entry[1] for entry in feeds.parse_feed(JSON_FEED)], ["https://example.com/j"])

    def test_takes_the_first_paragraph_as_the_summary(self):
        self.assertEqual(next(feeds.parse_feed(RSS))[3], "A database")

    def test_tolerates_leading_whitespace_and_refuses_entity_declarations(self):
        self.assertEqual(len(list(feeds.parse_feed(b"\n  " + ATOM))), 1)
        bomb = b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]><rss><channel></channel></rss>'
        with self.assertRaises(ValueError):
            list(feeds.parse_feed(bomb))

    def test_an_unclosed_paragraph_does_not_stall(self):
        huge = RSS.replace(b"&lt;p&gt;A database&lt;/p&gt;", b"&lt;p&gt;" * 60_000)
        self.assertEqual(len(list(feeds.parse_feed(huge))), 3)

    def test_split_hn(self):
        self.assertEqual(feeds.split_hn("Show HN: Zxqv – a tiny database"), ["Zxqv", "a tiny database"])
        self.assertEqual(feeds.split_hn("Show HN: Zxqv"), ["Zxqv", ""])


class WantedTest(unittest.TestCase):
    def test_only_releases(self):
        self.assertTrue(feeds.wanted("Zxqv 2.0 released", {"only_releases": True}))
        self.assertTrue(feeds.wanted("What’s new in Zxqv", {"only_releases": True}))
        self.assertFalse(feeds.wanted("Our team offsite", {"only_releases": True}))
        self.assertFalse(feeds.wanted("Zxqv 2.0", {"only_releases": True}))
        self.assertTrue(feeds.wanted("Zxqv 2.0", {"only_releases": "or_version"}))

    def test_match_exclude_and_prereleases(self):
        self.assertFalse(feeds.wanted("Zxqv 2.0", {"match": "kafka"}))
        self.assertFalse(feeds.wanted("Zxqv 2.0 webinar", {"exclude": "webinar"}))
        self.assertFalse(feeds.wanted("Zxqv 2.0 beta", {"skip_prereleases": True}))
        self.assertTrue(feeds.wanted("Anything at all", {}))


class FromFeedTest(unittest.TestCase):
    def read(self, cfg, since="2026-01-01T00:00:00Z"):
        with mock.patch.object(feeds.net, "get", return_value=RSS):
            return feeds.from_feed(cfg, since)

    def test_builds_classified_rows_newest_first(self):
        rows = self.read({**CFG, "only_releases": True, "suite": "Zxqv Inc", "license_hint": "Paid"})
        self.assertEqual([row["name"] for row in rows], ["Zxqv 2.1 beta released", "Zxqv 2.0 released"])
        first = rows[1]
        self.assertEqual(first["url"], "https://example.com/a")
        self.assertEqual(first["use"], "A database")
        self.assertEqual(first["category"], "Databases & Storage")
        self.assertEqual((first["license"], first["suite"], first["source"]), ("Paid", "Zxqv Inc", "Zxqv Blog"))

    def test_blanks_aggregator_summaries_and_honours_filters(self):
        rows = self.read({**CFG, "only_releases": True, "skip_prereleases": True, "prefix": "ACME "})
        self.assertEqual([row["name"] for row in rows], ["ACME Zxqv 2.0 released"])
        self.assertNotIn("Comments", [row["use"] for row in self.read(CFG)])

    def test_drops_rows_older_than_the_cutoff_and_respects_the_limit(self):
        self.assertEqual(self.read(CFG, since="2026-03-05T00:00:00Z")[-1]["name"], "Zxqv 2.1 beta released")
        self.assertEqual(len(self.read({**CFG, "limit": 1})), 1)


class OtherSourcesTest(unittest.TestCase):
    def test_hacker_news_rows(self):
        hits = {"hits": [{"title": "Show HN: Zxqv – a tiny database", "url": "https://example.com/z",
                          "objectID": "1", "created_at": "2026-03-04T05:06:07Z"},
                         {"title": "Show HN: Qqq", "objectID": "2", "created_at": "2026-03-04T05:06:07Z"}]}
        with mock.patch.object(feeds.net, "get_json", return_value=hits):
            rows = feeds.from_hn({"min_points": 50}, "")
        self.assertEqual(rows[0]["name"], "Zxqv")
        self.assertEqual(rows[1]["url"], "https://news.ycombinator.com/item?id=2")

    def test_hugging_face_rows_carry_the_declared_licence(self):
        models = [{"id": "acme/zxqv", "tags": ["license:apache-2.0"], "pipeline_tag": "text-generation",
                   "createdAt": "2026-03-04T05:06:07.000Z"}]
        with mock.patch.object(feeds.net, "get_json", return_value=models):
            row = feeds.from_hf({"limit": 5}, "")[0]
        self.assertEqual((row["license"], row["lic"], row["use"]), ("Open source", "apache-2.0", "Text generation"))


if __name__ == "__main__":
    unittest.main()
