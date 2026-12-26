"""Date and text helpers."""
import unittest

from radar import text


class TextTest(unittest.TestCase):
    def test_clean_strips_markup_entities_and_long_tails(self):
        self.assertEqual(text.clean("<p>Fast &amp; small</p>\n tool"), "Fast & small tool")
        self.assertEqual(text.clean(None), "")
        shortened = text.clean("word " * 100, limit=40)
        self.assertLessEqual(len(shortened), 41)
        self.assertTrue(shortened.endswith("…"))

    def test_when_reads_the_date_formats_feeds_use(self):
        expected = "2026-03-04T05:06:07Z"
        for value in ("2026-03-04T05:06:07Z", "2026-03-04T05:06:07.123456789Z", "2026-03-04T07:06:07+0200",
                      "Wed, 04 Mar 2026 05:06:07 GMT", "2026-03-04T05:06:07"):
            with self.subTest(value=value):
                self.assertEqual(text.stamp(value), expected)

    def test_when_rejects_nonsense(self):
        for value in ("next Tuesday", "0001-01-01T00:00:00+01:00"):
            with self.subTest(value=value), self.assertRaises((ValueError, TypeError)):
                text.when(value)

    def test_clean_survives_broken_and_oversized_text(self):
        self.assertEqual(text.clean("Zxqv \ud800 2"), "Zxqv 2")
        text.clean("<" * 2_000_000)  # must return promptly
        self.assertLessEqual(len(text.clean("<p" * 500_000, limit=500)), 501)

    def test_future_dates_are_flagged(self):
        self.assertTrue(text.is_future("2999-01-01T00:00:00Z"))
        self.assertFalse(text.is_future("2020-01-01T00:00:00Z"))
        self.assertLess(text.cutoff(60), text.cutoff(1))

    def test_version_of_drops_prefixes(self):
        self.assertEqual(text.version_of("kafka-v4.4.0", "kafka"), "4.4.0")
        self.assertEqual(text.version_of("v1.2.3"), "1.2.3")
        self.assertEqual(text.version_of("release-2026.1"), "2026.1")
        self.assertEqual(text.version_of("vault"), "vault")

    def test_prerelease_pattern(self):
        for tag in ("1.0.0-rc1", "2.0 beta", "v3.0.0-alpha.2", "Insider build", "5.0-SNAPSHOT", "9.0 RC 2",
                    "4.0.0-M1", "2.0.0b1", "1.0.0a2", "3.1.0.dev20260101", "Chrome Dev channel update"):
            with self.subTest(tag=tag):
                self.assertTrue(text.PRERELEASE.search(tag))
        for tag in ("1.0.0", "Arc 2.0", "Search 3.1", "March update", "Dev Home 2.0", "macOS 26.1", "v1.2.3b"):
            with self.subTest(tag=tag):
                self.assertFalse(text.PRERELEASE.search(tag))

    def test_a_description_keeps_enough_words_for_the_purpose_search(self):
        long_use = "Design and schedule social media adverts " * 12
        row = text.item("Zxqv", long_use, "https://example.com", "2026-03-04T05:06:07Z", "New tool", "Feed")
        self.assertGreater(len(row["use"]), 200)
        self.assertLessEqual(len(row["use"]), text.USE_LIMIT + 1)
        self.assertTrue(row["use"].endswith("…"))

    def test_topic_tags_are_plain_words_without_repeats_or_markup(self):
        self.assertEqual(text.topic_tags(["key-value", "Database", "database", "<b>fast</b>", "", None]),
                         "key value database fast")
        self.assertEqual(text.topic_tags([]), "")
        self.assertEqual(text.topic_tags(None), "")
        many = text.topic_tags([f"topic-{index}" for index in range(40)])
        self.assertEqual(len(many.split()), 2 * text.MAX_TOPICS)

    def test_item_builds_a_row_without_empty_extras(self):
        row = text.item("Zxqv <b>2</b>", "", "https://example.com", "2026-03-04T05:06:07Z", "New version", "Feed",
                        suite="", lic="MIT")
        self.assertEqual(row, {"name": "Zxqv 2", "use": text.GENERIC_USE, "url": "https://example.com",
                               "date": "2026-03-04T05:06:07Z", "type": "New version", "source": "Feed", "lic": "MIT"})


if __name__ == "__main__":
    unittest.main()
