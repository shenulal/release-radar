"""The hand-kept tool catalogue the page uses for recommendations and review scores."""
import json
import pathlib
import unittest
from urllib.parse import urlparse

from radar.classify import CATEGORIES

ROOT = pathlib.Path(__file__).resolve().parent.parent
CATALOG = json.loads((ROOT / "docs" / "tools.json").read_text(encoding="utf-8"))
LICENCES = {"Open source", "Paid", "Freemium", "Free", "Source-available"}
REVIEW_HOSTS = {"g2": "www.g2.com", "capterra": "www.capterra.com", "trustpilot": "www.trustpilot.com"}
REVIEW_PATHS = {"g2": "/products/", "capterra": "/p/", "trustpilot": "/review/"}
MIN_REVIEWS = 10  # a score resting on fewer reviews than this is not shown


class ToolCatalogTest(unittest.TestCase):
    def test_every_tool_is_named_once_and_fully_described(self):
        names = [tool["name"] for tool in CATALOG["tools"]]
        self.assertEqual(len(names), len({name.lower() for name in names}))
        for tool in CATALOG["tools"]:
            with self.subTest(tool=tool["name"]):
                self.assertEqual(urlparse(tool["site"]).scheme, "https")
                self.assertIn(tool["category"], CATEGORIES)
                self.assertIn(tool["license"], LICENCES)
                self.assertTrue(20 <= len(tool["about"]) <= 150)
                self.assertTrue(tool["for"] and all(isinstance(purpose, str) and purpose for purpose in tool["for"]))

    def test_review_scores_are_real_scores_that_link_to_their_own_site(self):
        for tool in CATALOG["tools"]:
            for site, rating in tool.get("ratings", {}).items():
                with self.subTest(tool=tool["name"], site=site):
                    self.assertIn(site, REVIEW_HOSTS)
                    self.assertTrue(1 <= rating["score"] <= 5)
                    self.assertEqual(round(rating["score"], 1), rating["score"])
                    url = urlparse(rating["url"])
                    self.assertEqual((url.scheme, url.netloc), ("https", REVIEW_HOSTS[site]))
                    self.assertTrue(url.path.startswith(REVIEW_PATHS[site]))
                    if "reviews" in rating:
                        self.assertIsInstance(rating["reviews"], int)
                        self.assertGreaterEqual(rating["reviews"], MIN_REVIEWS)

    def test_the_day_the_scores_were_read_is_recorded(self):
        self.assertRegex(CATALOG["checked"], r"^\d{4}-\d{2}-\d{2}$")


if __name__ == "__main__":
    unittest.main()
