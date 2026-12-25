"""Category and licence rules."""
import unittest

from radar import classify


class CategorizeTest(unittest.TestCase):
    def test_picks_the_category_with_the_most_evidence(self):
        cases = {
            "PostgreSQL 18.2 released": "Databases & Storage",
            "Firefox 150": "Web Browsers",
            "Jellyfin Server Media Streaming System": "Design & Media",
            "Trilium 0.109.0 Build your personal knowledge base with Trilium Notes": "Productivity & Business",
            "Swift Native iOS and Android apps": "Mobile",
            "Docker Desktop 4.50": "Containers & Kubernetes",
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(classify.categorize(text), expected)

    def test_returns_the_default_when_nothing_matches(self):
        self.assertEqual(classify.categorize("Zxqv 1.0"), classify.OTHER)
        self.assertEqual(classify.categorize("Zxqv 1.0", "Developer Tools"), "Developer Tools")

    def test_uses_the_hint_only_when_the_text_is_silent(self):
        self.assertEqual(classify.categorize("Zxqv 1.0", hint="kubernetes operator"), "Containers & Kubernetes")
        self.assertEqual(classify.categorize("Zxqv database", hint="kubernetes"), "Databases & Storage")

    def test_every_rule_names_a_listed_category(self):
        self.assertEqual(len(classify.CATEGORIES), len(set(classify.CATEGORIES)))
        self.assertEqual(classify.CATEGORIES[-1], classify.OTHER)


class LicenceTest(unittest.TestCase):
    def test_maps_declared_spdx_identifiers(self):
        self.assertEqual(classify.license_from_spdx("MIT"), classify.OPEN)
        self.assertEqual(classify.license_from_spdx("Apache-2.0"), classify.OPEN)
        self.assertEqual(classify.license_from_spdx("BUSL-1.1"), classify.SOURCE_AVAILABLE)
        self.assertEqual(classify.license_from_spdx("NOASSERTION"), classify.UNKNOWN)
        self.assertEqual(classify.license_from_spdx(None), classify.UNKNOWN)

    def test_infers_from_wording_then_from_the_link(self):
        self.assertEqual(classify.infer_license("Zxqv", "An open-source scheduler"), classify.OPEN)
        self.assertEqual(classify.infer_license("Zxqv", "Starts at $9 per seat"), classify.PAID)
        self.assertEqual(classify.infer_license("Zxqv", "Has a free tier"), classify.FREEMIUM)
        self.assertEqual(classify.infer_license("Zxqv", "A thing", "https://github.com/a/b"), classify.OPEN)
        self.assertEqual(classify.infer_license("Zxqv", "A thing", "https://example.com"), classify.UNKNOWN)

    def test_the_catalog_matches_whole_leading_words_only(self):
        for model, products in classify.CATALOG["known_products"].items():
            sample = products[0]
            self.assertEqual(classify.known_license(sample + " 1.2.3"), model)
            self.assertIsNone(classify.known_license("zz" + sample))

    def test_endoflife_overrides_beat_vendor_defaults(self):
        rules = classify.CATALOG["endoflife"]
        self.assertEqual(classify.endoflife_license("zxqv", rules["paid_categories"][0], []), classify.PAID)
        self.assertEqual(classify.endoflife_license("zxqv", "lang", [rules["paid_vendors"][0]]), classify.PAID)
        self.assertEqual(classify.endoflife_license("zxqv", "lang", []), classify.OPEN)
        for model, slugs in rules["overrides"].items():
            self.assertEqual(classify.endoflife_license(slugs[0], "service", []), model)


class ClassifyRowTest(unittest.TestCase):
    ROW = {"name": "Zxqv 2.0", "use": "A database for logs", "url": "https://example.com/zxqv"}

    def test_returns_a_new_row_and_leaves_the_input_alone(self):
        result = classify.classify(self.ROW)
        self.assertEqual(result["category"], "Databases & Storage")
        self.assertEqual(result["license"], classify.UNKNOWN)
        self.assertNotIn("category", self.ROW)

    def test_declared_values_win_over_inference(self):
        result = classify.classify(self.ROW, category="Mobile", licence=classify.PAID)
        self.assertEqual((result["category"], result["license"]), ("Mobile", classify.PAID))

    def test_fallbacks_fill_gaps_only(self):
        silent = {**self.ROW, "use": "Zxqv"}
        result = classify.classify(silent, category_fallback="Games & Graphics", licence_fallback=classify.FREE)
        self.assertEqual((result["category"], result["license"]), ("Games & Graphics", classify.FREE))


if __name__ == "__main__":
    unittest.main()
