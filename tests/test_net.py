"""HTTP helper: URL checks, retries and where the GitHub token may go."""
import io
import json
import unittest
import urllib.error
from unittest import mock

from radar import net


class Reply(io.BytesIO):
    headers = {}

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class NetTest(unittest.TestCase):
    def test_refuses_anything_but_http(self):
        for url in ("file:///etc/passwd", "ftp://example.com/x", "javascript:alert(1)"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                net.get(url)

    def test_the_token_is_sent_to_the_github_api_only(self):
        seen = []

        def fake(request, timeout):
            self.assertNotIn("Authorization", request.headers, "the token must not follow a redirect")
            seen.append((request.full_url, request.get_header("Authorization")))
            return Reply(b"{}")
        with mock.patch.dict(net.os.environ, {"GITHUB_TOKEN": "secret"}), \
                mock.patch.object(net.urllib.request, "urlopen", side_effect=fake):
            net.get("https://api.github.com/graphql")
            net.get("https://api.github.com.evil.example/graphql")
            net.get("https://example.com/feed")
        self.assertEqual([auth for _, auth in seen], ["Bearer secret", None, None])

    def test_retries_transient_errors_and_gives_up_on_others(self):
        busy = urllib.error.HTTPError("https://example.com", 503, "busy", None, None)
        gone = urllib.error.HTTPError("https://example.com", 404, "gone", None, None)
        with mock.patch.object(net.time, "sleep"), \
                mock.patch.object(net.urllib.request, "urlopen", side_effect=[busy, Reply(b"ok")]) as urlopen:
            self.assertEqual(net.get("https://example.com"), b"ok")
            self.assertEqual(urlopen.call_count, 2)
        with mock.patch.object(net.urllib.request, "urlopen", side_effect=gone) as urlopen:
            with self.assertRaises(urllib.error.HTTPError):
                net.get("https://example.com")
            self.assertEqual(urlopen.call_count, 1)
        with mock.patch.object(net.time, "sleep"), \
                mock.patch.object(net.urllib.request, "urlopen", side_effect=TimeoutError("slow")):
            with self.assertRaises(TimeoutError):
                net.get("https://example.com", retries=1)

    def test_cut_off_and_oversized_replies_are_errors(self):
        short = Reply(b"abc")
        short.headers = {"Content-Length": "10"}
        with mock.patch.object(net.time, "sleep"), \
                mock.patch.object(net.urllib.request, "urlopen", return_value=short), self.assertRaises(ConnectionError):
            net.get("https://example.com", retries=0)
        with mock.patch.object(net, "MAX_BYTES", 4), \
                mock.patch.object(net.urllib.request, "urlopen", return_value=Reply(b"12345")), \
                self.assertRaises(ValueError):
            net.get("https://example.com", retries=0)

    def test_graphql_needs_a_token_and_reports_errors(self):
        with mock.patch.dict(net.os.environ, {"GITHUB_TOKEN": ""}), self.assertRaises(RuntimeError):
            net.graphql("query {}")
        with mock.patch.dict(net.os.environ, {"GITHUB_TOKEN": "t"}):
            with mock.patch.object(net, "get", return_value=json.dumps({"data": {"a": 1}, "errors": ["x"]}).encode()):
                self.assertEqual(net.graphql("query {}"), {"a": 1})
            with mock.patch.object(net, "get", return_value=b'{"errors": ["bad"]}'), self.assertRaises(RuntimeError):
                net.graphql("query {}")


if __name__ == "__main__":
    unittest.main()
