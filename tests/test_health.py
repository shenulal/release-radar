"""The hourly check list: history, outage start, and temporary versus permanent."""
import http.client
import json
import socket
import unittest
import urllib.error
import xml.etree.ElementTree as ET

from radar import health


def result(ok=True, **extra):
    return {"id": "Zxqv Blog", "name": "Zxqv Blog", "kind": "Feed", "site": "https://example.com", "ok": ok,
            "found": 3 if ok else 0, **extra}


def hour(index):
    """Consecutive hourly timestamps starting 1 March 2026."""
    return f"2026-03-{1 + index // 24:02d}T{index % 24:02d}:07:00Z"


def run_checks(outcomes, cfg=None, code="http_503"):
    """Feed a sequence of True/False results through record(), one per hour."""
    data = {}
    for index, ok in enumerate(outcomes):
        extra = {} if ok else {"code": code, "error": "Server error (HTTP 503)"}
        checks, sources = health.record(data, [result(ok, **extra)], hour(index), cfg)
        data = {"checks": checks, "sources": sources}
    return data


class DescribeTest(unittest.TestCase):
    def test_gives_a_code_and_a_plain_reason(self):
        def refused(code):
            return urllib.error.HTTPError("https://example.com", code, "x", None, None)
        cases = [(refused(404), ("http_404", "Page not found (HTTP 404)")),
                 (refused(410), ("http_410", "Removed by the publisher (HTTP 410)")),
                 (refused(403), ("http_403", "Access refused (HTTP 403)")),
                 (refused(503), ("http_503", "Server error (HTTP 503)")),
                 (refused(418), ("http_418", "Request refused (HTTP 418)")),
                 (urllib.error.URLError(socket.gaierror(8, "nodename nor servname")), ("dns", "Address not found")),
                 (urllib.error.URLError(socket.timeout("timed out")), ("timeout", "No answer in time")),
                 (TimeoutError("slow"), ("timeout", "No answer in time")),
                 (urllib.error.URLError(ConnectionRefusedError()), ("network", "Connection failed")),
                 (ConnectionError("reply cut short"), ("network", "Connection failed")),
                 (ET.ParseError("bad xml"), ("format", "The reply could not be read")),
                 (json.JSONDecodeError("bad", "{", 0), ("format", "The reply could not be read")),
                 (KeyError("items"), ("format", "The reply could not be read")),
                 (http.client.IncompleteRead(b"half"), ("network", "Connection failed")),
                 (RuntimeError("needs GITHUB_TOKEN (…)"), ("config", "Needs a GitHub token"))]
        for error, expected in cases:
            with self.subTest(error=repr(error)):
                self.assertEqual(health.describe(error), expected)
        self.assertEqual(health.describe(RuntimeError("odd"))[0], "error")


class RecordTest(unittest.TestCase):
    def test_a_first_check_starts_the_list(self):
        checks, sources = health.record({}, [result()], hour(0))
        self.assertEqual(checks, [hour(0)])
        self.assertEqual(sources, [{**result(), "status": "ok", "history": "1", "last_ok": hour(0)}])

    def test_history_grows_by_one_slot_an_hour_and_is_capped(self):
        data = run_checks([True, False, True])
        self.assertEqual(data["sources"][0]["history"], "101")
        self.assertEqual(len(data["checks"]), 3)
        long = run_checks([True] * (health.SLOTS + 5))
        self.assertEqual(len(long["checks"]), health.SLOTS)
        self.assertEqual(long["sources"][0]["history"], "1" * health.SLOTS)
        self.assertEqual(long["checks"][-1], hour(health.SLOTS + 4))

    def test_two_checks_in_one_hour_share_a_slot_and_the_later_one_counts(self):
        data = run_checks([True, True])
        again = hour(1).replace(":07:", ":40:")
        checks, sources = health.record(data, [result(False, code="timeout", error="No answer in time")], again)
        self.assertEqual(checks, [hour(0), again])
        self.assertEqual((sources[0]["history"], sources[0]["status"]), ("10", "temporary"))

    def test_an_outage_remembers_when_it_began_and_what_was_last_seen(self):
        source = run_checks([True, True, False, False, False])["sources"][0]
        self.assertEqual((source["status"], source["down_since"], source["last_ok"], source["history"]),
                         ("temporary", hour(2), hour(1), "11000"))
        self.assertEqual((source["code"], source["error"], source["found"]), ("http_503", "Server error (HTTP 503)", 0))

    def test_recovery_clears_the_outage(self):
        source = run_checks([False, False, True])["sources"][0]
        self.assertEqual((source["status"], source["history"], source["last_ok"]), ("ok", "001", hour(2)))
        for key in ("down_since", "code", "error"):
            self.assertNotIn(key, source)

    def test_a_long_outage_becomes_permanent(self):
        self.assertEqual(run_checks([True] + [False] * 72)["sources"][0]["status"], "temporary")
        self.assertEqual(run_checks([True] + [False] * 73)["sources"][0]["status"], "permanent")
        quick = {"permanent_after_hours": 4, "permanent_after_checks": 3}
        self.assertEqual(run_checks([True] + [False] * 5, quick)["sources"][0]["status"], "permanent")

    def test_a_long_gap_with_few_failed_checks_is_not_called_permanent(self):
        first = health.record({}, [result(False, code="http_503", error="x")], hour(0))
        data = {"checks": first[0], "sources": first[1]}
        _, sources = health.record(data, [result(False, code="http_503", error="x")], hour(200))
        self.assertEqual((sources[0]["status"], sources[0]["history"]), ("temporary", "00"))

    def test_a_missing_address_becomes_permanent_sooner(self):
        self.assertEqual(run_checks([True] + [False] * 11, code="http_404")["sources"][0]["status"], "temporary")
        self.assertEqual(run_checks([True] + [False] * 12, code="http_404")["sources"][0]["status"], "permanent")
        self.assertEqual(run_checks([True] + [False] * 12, code="dns")["sources"][0]["status"], "permanent")
        self.assertEqual(run_checks([True] + [False] * 12, code="http_503")["sources"][0]["status"], "temporary")

    def test_only_answers_that_say_gone_count_towards_the_shorter_limit(self):
        data = run_checks([True] + [False] * 11, code="http_503")
        _, sources = health.record(data, [result(False, code="dns", error="Address not found")], hour(12))
        self.assertEqual((sources[0]["status"], sources[0]["gone_checks"]), ("temporary", 1))
        data = run_checks([True] + [False] * 11, code="http_404")
        _, sources = health.record(data, [result(False, code="timeout", error="No answer in time")], hour(12))
        self.assertEqual((sources[0]["status"], sources[0]["gone_checks"]), ("temporary", 0))

    def test_a_second_gone_answer_in_the_same_hour_is_counted_once(self):
        gone = {"code": "http_404", "error": "Page not found (HTTP 404)"}
        checks, sources = health.record({}, [result(False, **gone)], "2026-03-01T10:07:00Z")
        data = {"checks": checks, "sources": sources}
        checks, sources = health.record(data, [result(False, **gone)], "2026-03-01T10:47:00Z")
        self.assertEqual((sources[0]["history"], sources[0]["gone_checks"]), ("0", 1))
        data = {"checks": checks, "sources": sources}
        _, sources = health.record(data, [result(False, **gone)], "2026-03-01T11:07:00Z")
        self.assertEqual((sources[0]["history"], sources[0]["gone_checks"]), ("00", 2))

    def test_a_gone_answer_replacing_another_failure_in_the_same_hour_counts_one(self):
        checks, sources = health.record({}, [result(False, code="timeout", error="No answer in time")],
                                        "2026-03-01T10:07:00Z")
        data = {"checks": checks, "sources": sources}
        _, sources = health.record(data, [result(False, code="http_404", error="Page not found (HTTP 404)")],
                                   "2026-03-01T10:47:00Z")
        self.assertEqual((sources[0]["history"], sources[0]["gone_checks"]), ("0", 1))

    def test_a_same_hour_rerun_with_a_full_record_keeps_48_slots(self):
        data = run_checks([True] * health.SLOTS)
        again = data["checks"][-1].replace(":07:", ":50:")
        checks, sources = health.record(data, [result(False, code="timeout", error="x")], again)
        self.assertEqual((len(checks), checks[-1], sources[0]["history"]), (48, again, "1" * 47 + "0"))

    def test_malformed_earlier_data_never_stops_a_run(self):
        damaged = [5, {"checks": 5, "sources": 5}, {"sources": [{"id": ["a"]}, None, 7]},
                   {"checks": [hour(0), 12], "sources": [{"id": "Zxqv Blog", "history": "11"}]},
                   {"checks": ["junk"], "sources": [{"id": "Zxqv Blog", "history": 9, "ok": False,
                                                     "down_since": 123, "last_ok": "junk", "gone_checks": "3"}]}]
        for previous in damaged:
            with self.subTest(previous=previous):
                checks, sources = health.record(previous, [result(False, code="http_404", error="x")], hour(1))
                self.assertEqual((checks, sources[0]["history"], sources[0]["down_since"], sources[0]["status"]),
                                 ([hour(1)], "0", hour(1), "temporary"))
                self.assertNotIn("last_ok", sources[0])

    def test_a_new_source_is_marked_not_checked_for_earlier_hours(self):
        data = run_checks([True, True, True])
        newcomer = {**result(), "id": "New Feed", "name": "New Feed"}
        _, sources = health.record(data, [result(), newcomer], hour(3))
        self.assertEqual([source["history"] for source in sources], ["1111", "---1"])

    def test_earlier_data_without_a_check_list_is_accepted(self):
        old = {"sources": [{"name": "Zxqv Blog", "kind": "Feed", "ok": True, "found": 2}, "junk"], "checks": None}
        checks, sources = health.record(old, [result(part="News") | {"id": "Zxqv Blog: News"}, result()], hour(0))
        self.assertEqual(checks, [hour(0)])
        self.assertEqual([(source["id"], source["history"]) for source in sources],
                         [("Zxqv Blog: News", "1"), ("Zxqv Blog", "1")])
        self.assertEqual(sources[0]["part"], "News")

    def test_a_damaged_history_starts_again(self):
        data = {"checks": [hour(0), hour(1)], "sources": [{"id": "Zxqv Blog", "history": "1x"}]}
        self.assertEqual(health.record(data, [result()], hour(2))[1][0]["history"], "--1")


class SummaryTest(unittest.TestCase):
    def test_lists_only_the_sources_that_are_down(self):
        down = run_checks([True] + [False] * 73)["sources"][0]
        fine = {**result(), "id": "Fine Feed", "status": "ok"}
        text = health.summary([fine, down], hour(73))
        self.assertIn("1 of 2 sources answered", text)
        self.assertIn("| Zxqv Blog | Unavailable, likely permanent | 2026-03-01T01:07:00Z | Server error (HTTP 503) |", text)
        self.assertNotIn("Fine Feed", text)
        self.assertNotIn("|", health.summary([fine], hour(0)))

    def test_text_cannot_break_the_table(self):
        odd = {**run_checks([True, False])["sources"][0], "error": "a|b\nc"}
        self.assertIn("| a/b c |", health.summary([odd], hour(1)))


if __name__ == "__main__":
    unittest.main()
