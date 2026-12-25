"""Product-suite collectors, fed with small copies of each API's reply."""
import unittest
from unittest import mock

from radar import suites

SINCE = "2026-01-01T00:00:00Z"


class ApacheTest(unittest.TestCase):
    def test_release_names_split_at_the_version(self):
        cases = {"Maven-Daemon-1.1.0": ("Apache Maven Daemon", "1.1.0"), "Log4j-2.25.6": ("Apache Log4j", "2.25.6"),
                 "log4cxx-2.0.0": ("Apache log4cxx", "2.0.0"), "Apache Kafka 4.2.0": ("Apache Kafka", "4.2.0"),
                 "tomcat10.1.2": ("Apache tomcat", "10.1.2"), "NetBeans": ("Apache NetBeans", "")}
        for release, expected in cases.items():
            with self.subTest(release=release):
                self.assertEqual(suites.apache_name(release), expected)

    def test_project_lookup_prefers_the_matching_product(self):
        projects = {"maven": {"name": "Apache Maven", "pmc": "maven"},
                    "maven-daemon": {"name": "Apache Maven Daemon", "pmc": "maven", "shortdesc": "Daemon"}}
        self.assertEqual(suites.apache_project(projects, "maven", "Apache Maven Daemon")["shortdesc"], "Daemon")
        self.assertEqual(suites.apache_project(projects, "maven", "Apache Unknown")["name"], "Apache Maven")
        self.assertEqual(suites.apache_project({}, "maven", "Apache Maven"), {})

    def test_rows_are_open_source_and_skip_old_and_prerelease_entries(self):
        releases = {"kafka": {"Kafka-4.2.0": "2026-02-01", "Kafka-4.3.0-rc1": "2026-02-02", "Kafka-3.0.0": "2021-01-01"}}
        projects = {"kafka": {"name": "Apache Kafka", "pmc": "kafka", "shortdesc": "Event streaming",
                              "category": ["big-data"], "homepage": "https://kafka.apache.org/"}}
        with mock.patch.object(suites.net, "get_json", side_effect=[releases, projects]):
            rows = suites.from_apache({}, SINCE)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0], {**rows[0], "name": "Apache Kafka 4.2.0", "suite": "Apache", "license": "Open source",
                                   "lic": "Apache-2.0", "category": "Data & Analytics",
                                   "url": "https://kafka.apache.org/"})


class EndOfLifeTest(unittest.TestCase):
    PRODUCT = {"name": "zxqv", "label": "Zxqv", "category": "os", "tags": ["microsoft", "linux-distribution"],
               "links": {"html": "https://endoflife.date/zxqv"},
               "releases": [{"name": "5", "label": "5 LTS", "releaseDate": "2026-02-01", "isLts": True,
                             "eolFrom": "2030-01-01",
                             "latest": {"name": "5.0.3", "date": "2026-03-01", "link": "https://example.com/5.0.3"}},
                            {"name": "4", "releaseDate": "2020-02-01", "latest": {"name": "4.9", "date": "2021-01-01"}}]}

    def test_reports_new_cycles_and_their_latest_patch(self):
        with mock.patch.object(suites.net, "get_json", return_value={"result": [self.PRODUCT]}):
            rows = suites.from_endoflife({}, SINCE)
        self.assertEqual(sorted(row["name"] for row in rows), ["Zxqv 5 LTS", "Zxqv 5.0.3"])
        row = next(row for row in rows if row["name"] == "Zxqv 5.0.3")
        self.assertEqual((row["suite"], row["category"], row["url"]),
                         ("Microsoft", "Operating Systems", "https://example.com/5.0.3"))
        self.assertIn("long-term support release", row["use"])

    def test_skips_listed_products(self):
        with mock.patch.object(suites.net, "get_json", return_value={"result": [self.PRODUCT]}):
            self.assertEqual(suites.from_endoflife({"skip": ["zxqv"]}, SINCE), [])


class VendorApiTest(unittest.TestCase):
    def test_hashicorp_skips_prerelease_and_enterprise_builds(self):
        releases = [{"version": "1.9.0", "timestamp_created": "2026-02-01T00:00:00Z"},
                    {"version": "1.9.1+ent", "timestamp_created": "2026-02-02T00:00:00Z"},
                    {"version": "2.0.0-rc1", "timestamp_created": "2026-02-03T00:00:00Z", "is_prerelease": True},
                    {"version": "1.0.0", "timestamp_created": "2020-02-03T00:00:00Z"}]
        cfg = {"products": {"zxqv": {"name": "Zxqv", "use": "Provisioning"}}}
        with mock.patch.object(suites.net, "get_json", return_value=releases):
            rows = suites.from_hashicorp(cfg, SINCE)
        self.assertEqual([row["name"] for row in rows], ["Zxqv 1.9.0"])
        self.assertEqual(rows[0]["url"], "https://releases.hashicorp.com/zxqv/1.9.0/")
        self.assertEqual((rows[0]["suite"], rows[0]["license"]), ("HashiCorp", "Source-available"))

    def test_jetbrains_reads_the_latest_release_of_known_products(self):
        data = {"ZX": [{"version": "2026.1", "date": "2026-02-01", "licenseRequired": True,
                        "notesLink": "https://example.com/notes"}],
                "QQ": [{"version": "1", "date": "2026-02-01"}]}
        cfg = {"products": {"ZX": {"name": "Zxqv IDE", "use": "IDE", "url": "https://example.com"}}}
        with mock.patch.object(suites.net, "get_json", return_value=data):
            rows = suites.from_jetbrains(cfg, SINCE)
        self.assertEqual([(row["name"], row["license"], row["url"]) for row in rows],
                         [("Zxqv IDE 2026.1", "Paid", "https://example.com/notes")])

    def test_cncf_follows_each_project_to_its_primary_repository(self):
        landscape = [{"name": "Zxqv", "maturity": "graduated", "description": "Mesh", "category": "Runtime",
                      "repositories": [{"primary": True, "url": "https://github.com/Acme/zxqv"}]},
                     {"name": "Archived", "maturity": "archived",
                      "repositories": [{"primary": True, "url": "https://github.com/acme/old"}]}]
        repo = {"name": "zxqv", "licenseInfo": {"spdxId": "Apache-2.0"}, "releases": {"nodes": [
            {"tagName": "v1.2.0", "url": "https://github.com/Acme/zxqv/releases/v1.2.0",
             "publishedAt": "2026-02-01T00:00:00Z", "isPrerelease": False, "isDraft": False}]}}
        with mock.patch.object(suites.net, "get_json", return_value=landscape), \
                mock.patch.object(suites.github, "fetch_repos", return_value={"acme/zxqv": repo}) as fetch:
            rows = suites.from_cncf({"maturity": ["graduated"]}, SINCE)
        self.assertEqual(list(fetch.call_args[0][0]), ["acme/zxqv"])
        self.assertEqual([(row["name"], row["suite"], row["category"], row["use"]) for row in rows],
                         [("Zxqv 1.2.0", "CNCF", "Containers & Kubernetes", "Mesh (CNCF graduated)")])


if __name__ == "__main__":
    unittest.main()
