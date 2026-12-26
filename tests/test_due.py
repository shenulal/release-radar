"""Whether the sources are due for a check: the workflow tries often and runs the check about once an hour."""
import json
import os
import tempfile
import unittest

from radar import due

NOW = "2026-03-01T10:07:00Z"


class IsDueTest(unittest.TestCase):
    def test_is_not_due_when_the_last_check_is_recent(self):
        self.assertFalse(due.is_due("2026-03-01T09:37:00Z", NOW, 55))

    def test_is_not_due_one_minute_before_the_gap(self):
        self.assertFalse(due.is_due("2026-03-01T09:13:00Z", NOW, 55))

    def test_is_due_once_the_gap_is_reached(self):
        self.assertTrue(due.is_due("2026-03-01T09:12:00Z", NOW, 55))

    def test_is_due_after_a_long_silence(self):
        self.assertTrue(due.is_due("2026-02-27T09:12:00Z", NOW, 55))

    def test_is_due_when_the_last_check_time_is_missing_or_unreadable(self):
        for value in (None, "", "yesterday", 17, ["2026-03-01T09:37:00Z"]):
            with self.subTest(value=value):
                self.assertTrue(due.is_due(value, NOW, 55))

    def test_is_due_when_the_last_check_claims_to_be_in_the_future(self):
        self.assertTrue(due.is_due("2026-03-01T11:00:00Z", NOW, 55))


class LastCheckTest(unittest.TestCase):
    def write(self, text):
        handle = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8")
        handle.write(text)
        handle.close()
        self.addCleanup(os.unlink, handle.name)
        return handle.name

    def test_reads_the_time_of_the_last_check(self):
        path = self.write(json.dumps({"updated": "2026-03-01T09:37:00Z", "count": 3}))
        self.assertEqual(due.last_check(path), "2026-03-01T09:37:00Z")

    def test_returns_nothing_for_a_missing_file(self):
        self.assertIsNone(due.last_check(os.path.join(tempfile.gettempdir(), "zxqv-no-such-file.json")))

    def test_returns_nothing_for_a_damaged_file(self):
        for text in ("{not json", "[]", '"text"'):
            with self.subTest(text=text):
                self.assertIsNone(due.last_check(self.write(text)))


class MainTest(unittest.TestCase):
    def run_main(self, updated, minutes="55"):
        handle = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8")
        json.dump({"updated": updated}, handle)
        handle.close()
        self.addCleanup(os.unlink, handle.name)
        return due.main([handle.name, minutes], now=NOW)

    def test_reports_not_due_for_a_recent_check(self):
        self.assertEqual(self.run_main("2026-03-01T09:37:00Z"), "due=false")

    def test_reports_due_for_an_old_check(self):
        self.assertEqual(self.run_main("2026-03-01T08:07:00Z"), "due=true")

    def test_reports_due_when_the_gap_is_not_a_number(self):
        for minutes in ("soon", "nan", "inf"):
            with self.subTest(minutes=minutes):
                self.assertEqual(self.run_main("2026-03-01T09:37:00Z", minutes), "due=true")

    def test_reports_due_when_arguments_are_missing(self):
        self.assertEqual(due.main([], now=NOW), "due=true")


if __name__ == "__main__":
    unittest.main()
