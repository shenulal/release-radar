"""GitHub collectors: releases, repository look-ups and the trending page."""
import unittest
from unittest import mock

from radar import github


def release(tag, day, **flags):
    return {"tagName": tag, "url": f"https://github.com/acme/zxqv/releases/{tag}", "publishedAt": f"{day}T10:00:00Z",
            "isPrerelease": flags.get("pre", False), "isDraft": flags.get("draft", False)}


REPO = {"name": "zxqv", "nameWithOwner": "acme/zxqv", "description": "A tiny database", "stargazerCount": 5000,
        "licenseInfo": {"spdxId": "MIT"}, "primaryLanguage": {"name": "TypeScript"},
        "repositoryTopics": {"nodes": [{"topic": {"name": "key-value"}}]},
        "releases": {"nodes": [release("v2.1.0", "2026-03-02"), release("v2.0.1", "2026-03-02"),
                               release("v2.1.0-rc1", "2026-03-01"), release("v2.0.0", "2026-02-01", pre=True),
                               release("nightly", "2026-01-20"), release("zxqv-v1.9.0", "2026-01-10"),
                               release("v1.8.0", "2026-01-05", draft=True)]}}
ARTICLE = """<article class="Box-row"><h2 class="h3"><a data-x="1" href="/acme/zxqv">acme / zxqv</a></h2>
<p class="col-9 color-fg-muted my-1 pr-4">A tiny &amp; fast database</p>
<span itemprop="programmingLanguage">C++</span>
<a href="/acme/zxqv/stargazers" class="Link"><svg></svg> 12,345</a><a href="/acme/zxqv/forks"><svg></svg> 678</a>
<span class="d-inline-block float-sm-right"><svg></svg> 1,234 stars today</span></article>
<article class="Box-row"><h2><a href="/acme/bare">bare</a></h2></article><article class="Box-row">broken</article>"""


class ReleaseRowsTest(unittest.TestCase):
    def test_keeps_stable_releases_one_per_day(self):
        rows = github.release_rows(REPO, "GitHub top repos")
        self.assertEqual([row["name"] for row in rows], ["zxqv 2.1.0", "zxqv 1.9.0"])
        self.assertEqual((rows[0]["license"], rows[0]["lic"], rows[0]["category"]),
                         ("Open source", "MIT", "Databases & Storage"))

    def test_topics_are_kept_as_search_tags(self):
        self.assertEqual(github.release_rows(REPO, "GitHub top repos")[0]["tags"], "key value")
        quiet = {**REPO, "repositoryTopics": {"nodes": []}}
        self.assertNotIn("tags", github.release_rows(quiet, "GitHub top repos")[0])

    def test_display_name_suite_and_category_come_from_the_watch_list(self):
        row = github.release_rows(REPO, "GitHub Releases", "Zxqv DB", "Acme", "Mobile", "Custom text")[0]
        self.assertEqual((row["name"], row["suite"], row["category"], row["use"]),
                         ("Zxqv DB 2.1.0", "Acme", "Mobile", "Custom text"))

    def test_the_language_alone_does_not_decide_the_category(self):
        quiet = {**REPO, "description": "Zxqv", "repositoryTopics": {"nodes": []}}
        self.assertEqual(github.release_rows(quiet, "GitHub top repos")[0]["category"], "Developer Tools")

    def test_undeclared_licences_are_inferred_from_the_host(self):
        row = github.release_rows({**REPO, "licenseInfo": None}, "GitHub top repos")[0]
        self.assertEqual(row["license"], "Open source")
        self.assertNotIn("lic", row)


class FetchReposTest(unittest.TestCase):
    def test_batches_names_and_skips_unsafe_or_missing_ones(self):
        with mock.patch.object(github.net, "graphql", return_value={"r0": REPO, "r1": None}) as graphql:
            found = github.fetch_repos(["Acme/zxqv", "acme/gone", 'bad"name/x', "acme/zxqv2", "Acme/zxqv"])
        self.assertEqual(list(found), ["acme/zxqv"])
        query = graphql.call_args[0][0]
        self.assertIn('repository(owner: "Acme", name: "zxqv")', query)
        self.assertNotIn("bad", query)

    def test_a_failed_batch_is_skipped_while_another_answers(self):
        names = [f"acme/zxqv{index}" for index in range(github.BATCH + 1)]
        for replies in ([OSError("blip"), {"r0": REPO}], [{"r0": REPO}, OSError("blip")]):
            with mock.patch.object(github.net, "graphql", side_effect=replies):
                self.assertEqual(len(github.fetch_repos(names)), 1)

    def test_an_outage_of_every_batch_is_raised_so_the_source_shows_as_down(self):
        with mock.patch.object(github.net, "graphql", side_effect=RuntimeError("no token")):
            with self.assertRaises(RuntimeError):
                github.fetch_repos(["acme/zxqv"])
        with mock.patch.object(github.net, "graphql", side_effect=OSError("down")):
            with self.assertRaises(OSError):
                github.from_watch([{"repos": ["acme/zxqv|Zxqv"]}], "")

    def test_nothing_to_look_up_is_not_an_outage(self):
        with mock.patch.object(github.net, "graphql", side_effect=OSError("down")) as graphql:
            self.assertEqual(github.fetch_repos(['bad"name/x']), {})
        graphql.assert_not_called()

    def test_watch_list_rows_use_the_group_settings(self):
        groups = [{"suite": "Acme", "category": "Mobile", "repos": ["acme/zxqv|Zxqv DB", "acme/gone"]}]
        with mock.patch.object(github, "fetch_repos", return_value={"acme/zxqv": REPO}):
            rows = github.from_watch(groups, "")
        self.assertEqual({(row["name"], row["suite"], row["source"]) for row in rows},
                         {("Zxqv DB 2.1.0", "Acme", "GitHub Releases"), ("Zxqv DB 1.9.0", "Acme", "GitHub Releases")})


class NewRepositoriesTest(unittest.TestCase):
    def test_new_repositories_carry_their_topics_as_tags(self):
        found = {"items": [{"full_name": "acme/adkit", "description": "Make adverts", "html_url": "https://github.com/acme/adkit",
                            "created_at": "2026-03-01T00:00:00Z", "license": {"spdx_id": "MIT"},
                            "topics": ["social-media", "ads"]}]}
        with mock.patch.object(github.net, "get_json", return_value=found):
            rows = github.from_new({"min_stars": 50, "limit": 10}, "")
        self.assertEqual((rows[0]["name"], rows[0]["tags"]), ("acme/adkit", "social media ads"))


class TrendingTest(unittest.TestCase):
    def test_reads_repositories_from_the_trending_page(self):
        repos = github.parse_trending(ARTICLE)
        self.assertEqual(repos[0], {"name": "acme/zxqv", "url": "https://github.com/acme/zxqv",
                                    "use": "A tiny & fast database", "language": "C++", "stars": 12345,
                                    "forks": 678, "gained": 1234})
        self.assertEqual((repos[1]["name"], repos[1]["stars"], repos[1]["gained"]), ("acme/bare", 0, 0))
        self.assertEqual(len(repos), 2)

    def test_enrich_adds_category_and_licence(self):
        repos = github.parse_trending(ARTICLE)
        with mock.patch.object(github.net, "github_token", return_value="t"), \
                mock.patch.object(github, "fetch_repos", return_value={"acme/zxqv": REPO}):
            first, second = github.enrich(repos)
        self.assertEqual((first["category"], first["license"], first["lic"]), ("Databases & Storage", "Open source", "MIT"))
        self.assertEqual((second["category"], second["license"]), ("Developer Tools", "Unknown"))

    def test_enrich_works_without_a_token(self):
        with mock.patch.object(github.net, "github_token", return_value=""):
            self.assertEqual(github.enrich(github.parse_trending(ARTICLE))[0]["license"], "Unknown")

    def test_collects_three_periods_and_merges_language_pages(self):
        pages = {("daily", ""): [{"name": "a/one"}], ("daily", "Python"): [{"name": "a/one"}, {"name": "a/two"}],
                 ("weekly", ""): [{"name": "a/week"}], ("monthly", ""): []}
        with mock.patch.object(github, "trending_page", side_effect=lambda period, language="": pages[period, language]), \
                mock.patch.object(github, "enrich", side_effect=lambda repos: repos):
            result = github.collect_trending({"languages": ["Python"]}, pause=0)
        self.assertEqual([repo["name"] for repo in result["daily"]], ["a/one", "a/two"])
        self.assertEqual(result["daily"][0]["rank"], 1)
        self.assertEqual((len(result["weekly"]), result["monthly"]), (1, []))

    def test_an_empty_daily_list_means_no_result(self):
        with mock.patch.object(github, "trending_page", return_value=[]), \
                mock.patch.object(github, "enrich", side_effect=lambda repos: repos):
            self.assertIsNone(github.collect_trending({}, pause=0))


if __name__ == "__main__":
    unittest.main()
