import email.message
import http.client
import gzip
import http.server
import importlib
import io
import os
import pathlib
import sys
import threading
import time
import unittest
import urllib.error
import urllib.request
import zlib
from contextlib import contextmanager
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lib"))

nzfetch = importlib.import_module("nzfetch")

PROXY_ENV_VARS = (
    "FETCH_PROXY",
    "HTTPS_PROXY",
    "https_proxy",
    "PROXY_RETRIES",
)


class FakeResponse:
    def __init__(
        self,
        body=b"ok",
        content_type="text/plain",
        final_url="https://example.test/data",
        content_encoding=None,
    ):
        self._body = body
        self.headers = {"Content-Type": content_type}
        if content_encoding is not None:
            self.headers["Content-Encoding"] = content_encoding
        self._final_url = final_url
        self.read_sizes = []

    def read(self, size=-1):
        self.read_sizes.append(size)
        if size is None or size < 0:
            result, self._body = self._body, b""
            return result
        result, self._body = self._body[:size], self._body[size:]
        return result

    def geturl(self):
        return self._final_url


def http_error(status, retry_after=None):
    headers = {"Retry-After": retry_after} if retry_after is not None else {}
    return urllib.error.HTTPError(
        "https://example.test/data", status, "blocked", headers, None
    )


@contextmanager
def local_server(headers: list, sent: bytes, status: int = 200, stall: float = 0):
    """Serve exactly these framing headers and bytes, wait if asked, then close the connection."""

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            pass

        def do_GET(self):
            self.send_response(status)
            self.send_header("Content-Type", "text/csv")
            for name, value in headers:
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(sent)
            self.wfile.flush()
            time.sleep(stall)
            self.close_connection = True

        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            self.send_response(303)
            self.send_header("Location", self.path)
            self.end_headers()

        do_HEAD = do_GET

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/data"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def local_server_closing_early(declared: int, sent: bytes):
    """Serve a body that stops before its declared Content-Length."""
    return local_server([("Content-Length", str(declared))], sent)


@contextmanager
def local_cross_origin_redirect():
    """Run an origin and redirect target on distinct local origins."""
    origin_requests = []
    target_requests = []

    class QuietHandler(http.server.BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            pass

    class TargetHandler(QuietHandler):
        def do_GET(self):
            target_requests.append(self.headers)
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", "2")
            self.end_headers()
            self.wfile.write(b"ok")

    target_server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), TargetHandler)
    target_thread = threading.Thread(target=target_server.serve_forever, daemon=True)
    target_thread.start()
    target_url = f"http://127.0.0.1:{target_server.server_port}/target"

    class OriginHandler(QuietHandler):
        def do_GET(self):
            origin_requests.append(self.headers)
            self.send_response(302)
            self.send_header("Location", target_url)
            self.send_header("Content-Length", "0")
            self.end_headers()

    origin_server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), OriginHandler)
    origin_thread = threading.Thread(target=origin_server.serve_forever, daemon=True)
    origin_thread.start()
    origin_url = f"http://127.0.0.1:{origin_server.server_port}/start"

    try:
        yield origin_url, origin_requests, target_requests
    finally:
        origin_server.shutdown()
        target_server.shutdown()
        origin_server.server_close()
        target_server.server_close()
        origin_thread.join(timeout=2)
        target_thread.join(timeout=2)


class NzfetchTests(unittest.TestCase):
    def setUp(self):
        self.saved_environment = {
            name: os.environ[name] for name in PROXY_ENV_VARS if name in os.environ
        }
        for name in PROXY_ENV_VARS:
            os.environ.pop(name, None)

    def tearDown(self):
        for name in PROXY_ENV_VARS:
            os.environ.pop(name, None)
        os.environ.update(self.saved_environment)

    @mock.patch("nzfetch.urllib.request.urlopen")
    def test_direct_success_uses_one_request(self, urlopen):
        urlopen.return_value = FakeResponse(
            body=b"payload",
            content_type="application/octet-stream",
            final_url="https://example.test/final",
        )

        result = nzfetch.fetch_bytes("https://example.test/data")

        self.assertEqual(
            result,
            (b"payload", "application/octet-stream", "https://example.test/final"),
        )
        urlopen.assert_called_once()

    @mock.patch("nzfetch.urllib.request.urlopen")
    def test_wire_response_exactly_at_limit_is_accepted(self, urlopen):
        response = FakeResponse(body=b"12345678")
        urlopen.return_value = response

        with mock.patch.object(nzfetch, "MAX_COMPRESSED_RESPONSE_BYTES", 8):
            body, _content_type, _final_url = nzfetch.fetch_bytes(
                "https://example.test/data"
            )

        self.assertEqual(body, b"12345678")
        self.assertTrue(
            all(isinstance(size, int) and size > 0 for size in response.read_sizes)
        )

    @mock.patch("nzfetch.urllib.request.urlopen")
    def test_caller_response_exactly_at_limit_is_accepted(self, urlopen):
        response = FakeResponse(body=b"12345678")
        urlopen.return_value = response

        body, _content_type, _final_url = nzfetch.fetch_bytes(
            "https://example.test/data", max_bytes=8
        )

        self.assertEqual(body, b"12345678")
        self.assertTrue(response.read_sizes)
        self.assertLessEqual(max(response.read_sizes), 9)

    def test_body_shorter_than_content_length_is_a_retryable_failure(self):
        # Regression: HTTPResponse.read(amt) returns a short body without raising
        # when the connection closes early, and the 13 bytes were returned as the
        # whole 100-byte download.
        with local_server_closing_early(100, b"PAR1 partial!") as url:
            with self.assertRaisesRegex(
                nzfetch.FetchError,
                r"network error: incomplete read \(connection closed after 13 of 100",
            ) as caught:
                nzfetch.fetch_bytes(url, timeout=5)
        self.assertNotIsInstance(caught.exception, nzfetch.Blocked)
        with local_server_closing_early(13, b"PAR1 partial!") as url:
            self.assertEqual(nzfetch.fetch_bytes(url, timeout=5)[0], b"PAR1 partial!")

    @mock.patch("nzfetch.urllib.request.urlopen")
    def test_http_error_keeps_its_status_and_retry_time(self, urlopen):
        for headers, wait in (({"Retry-After": "900"}, "900"), ({}, None), (None, None)):
            urlopen.side_effect = urllib.error.HTTPError("https://example.test/data", 503, "down", headers, None)
            with self.assertRaises(nzfetch.FetchError) as caught:
                nzfetch.fetch_bytes("https://example.test/data")
            self.assertEqual((caught.exception.status, caught.exception.retry_after), (503, wait))
            self.assertFalse(caught.exception.no_answer)
        for failure in (TimeoutError("timed out"), urllib.error.URLError("no route")):
            urlopen.side_effect = failure
            with self.assertRaises(nzfetch.FetchError) as caught:
                nzfetch.fetch_bytes("https://example.test/data")
            self.assertEqual((caught.exception.status, caught.exception.retry_after, caught.exception.no_answer), (None, None, True))
        # A reply that arrived but can't be used is not silence.
        urlopen.side_effect = None
        urlopen.return_value = FakeResponse(b'{"error":', "application/json")
        with self.assertRaises(nzfetch.FetchError) as caught:
            nzfetch.fetch_json("https://example.test/data")
        self.assertFalse(caught.exception.no_answer)

    @mock.patch("nzfetch.urllib.request.build_opener")
    @mock.patch("nzfetch.urllib.request.urlopen")
    def test_a_dead_proxy_does_not_replace_what_the_source_said(self, urlopen, build_opener):
        """Regression: a 429 followed by a refused proxy became "no answer" and lost the retry time."""
        os.environ["FETCH_PROXY"] = "http://proxy.example:8080"
        os.environ["PROXY_RETRIES"] = "2"
        url = "https://example.test/data"

        def attempt(direct, proxy):
            urlopen.side_effect = [direct]
            build_opener.return_value.open.side_effect = [proxy, proxy]
            with self.assertRaises(nzfetch.FetchError) as caught:
                nzfetch.fetch_json(url)
            return caught.exception

        limited = attempt(http_error(429, "120"), http.client.IncompleteRead(b""))
        self.assertEqual(limited.retry_after, "120")
        for dead in (urllib.error.URLError("refused"), TimeoutError("timed out")):
            limited = attempt(http_error(429, "120"), dead)
            self.assertIsInstance(limited, nzfetch.RateLimited)
            self.assertEqual((limited.retry_after, limited.no_answer), ("120", False))
            for reply in (http_error(403), FakeResponse(b"<html>Down for maintenance</html>", "text/html")):
                blocked = attempt(reply, dead)
                self.assertIsInstance(blocked, nzfetch.Blocked)
                self.assertFalse(blocked.no_answer)
            cut = attempt(http.client.IncompleteRead(b""), dead)
            self.assertFalse(cut.no_answer)
            self.assertIn("incomplete read", str(cut))
            self.assertTrue(attempt(TimeoutError("timed out"), dead).no_answer)
        # The other way round, the reply that came through the proxy counts.
        self.assertEqual(attempt(TimeoutError("timed out"), http_error(429, "60")).retry_after, "60")

    @mock.patch("nzfetch.urllib.request.build_opener")
    @mock.patch("nzfetch.urllib.request.urlopen")
    def test_a_later_block_keeps_an_earlier_wait(self, urlopen, build_opener):
        """Regression: 429 with a wait, then a 403 through the proxy, lost the wait."""
        os.environ["FETCH_PROXY"] = "http://proxy.example:8080"
        os.environ["PROXY_RETRIES"] = "1"
        challenge = FakeResponse(b"<html>Checking your browser - Incapsula</html>", "text/html")
        for later, kind in ((http_error(403), nzfetch.Blocked), (challenge, nzfetch.Blocked), (http_error(503), nzfetch.FetchError)):
            urlopen.side_effect = [http_error(429, "417")]
            build_opener.return_value.open.side_effect = [later]
            with self.assertRaises(kind) as caught:
                nzfetch.fetch_bytes("https://example.test/data")
            self.assertEqual(caught.exception.retry_after, "417")
            self.assertEqual(nzfetch.error_text(caught.exception).count("retry after: 417"), 1)

    @mock.patch("nzfetch.urllib.request.build_opener")
    @mock.patch("nzfetch.urllib.request.urlopen")
    def test_the_wait_that_ends_last_is_kept(self, urlopen, build_opener):
        """Regression: 429 asking for 120 seconds, then a 403 asking for 5, said to retry after 5."""
        os.environ["FETCH_PROXY"] = "http://proxy.example:8080"
        os.environ["PROXY_RETRIES"] = "1"
        date = "Fri, 31 Dec 2100 00:00:00 GMT"
        for first, second, kept in (("120", "5", "120"), ("5", "120", "120"), (date, "5", date), ("5", date, date), ("soon", "5", "5"), ("5", "soon", "5")):
            for status in (403, 429, 503):
                urlopen.side_effect = [http_error(429, first)]
                build_opener.return_value.open.side_effect = [http_error(status, second)]
                with self.subTest(first=first, second=second, status=status), self.assertRaises(nzfetch.FetchError) as caught:
                    nzfetch.fetch_bytes("https://example.test/data")
                self.assertEqual(caught.exception.retry_after, kept)

    @mock.patch("nzfetch.time.monotonic")
    @mock.patch("nzfetch.urllib.request.build_opener")
    @mock.patch("nzfetch.urllib.request.urlopen")
    def test_a_wait_counts_from_when_it_was_asked_for(self, urlopen, build_opener, clock):
        """Regression: 100 seconds asked for at 0, then 80 at 30, was reported as 100 at 30."""
        os.environ["FETCH_PROXY"] = "http://proxy.example:8080"
        os.environ["PROXY_RETRIES"] = "1"
        for first, second, left in (("100", "80", "80"), ("100", "20", "70"), ("100", None, "70"), ("20", None, None), ("20", "5", "5")):
            now = [1000.0]
            clock.side_effect = lambda now=now: now[0]

            def later(*_args, now=now, second=second, **_kwargs):
                now[0] += 30
                raise http_error(429, second)

            urlopen.side_effect = [http_error(429, first)]
            build_opener.return_value.open.side_effect = later
            with self.subTest(first=first, second=second), self.assertRaises(nzfetch.RateLimited) as caught:
                nzfetch.fetch_bytes("https://example.test/data")
            self.assertEqual(caught.exception.retry_after, left)

    @mock.patch("nzfetch.urllib.request.build_opener")
    @mock.patch("nzfetch.urllib.request.urlopen")
    def test_an_unusable_reply_keeps_an_earlier_wait(self, urlopen, build_opener):
        """Regression: 429 with a wait, then a corrupt or oversized reply through the proxy, lost the wait."""
        os.environ["FETCH_PROXY"] = "http://proxy.example:8080"
        os.environ["PROXY_RETRIES"] = "1"
        corrupt = FakeResponse(b"\x1f\x8b\x08\x00", "application/json", content_encoding="gzip")
        for later, kind in ((corrupt, nzfetch.InvalidCompressedBody), (FakeResponse(b"x" * 50, "text/plain"), nzfetch.ResponseTooLarge)):
            urlopen.side_effect = [http_error(429, "417")]
            build_opener.return_value.open.side_effect = [later]
            with self.subTest(kind=kind), self.assertRaises(kind) as caught:
                nzfetch.fetch_bytes("https://example.test/data", max_bytes=20)
            self.assertEqual(caught.exception.retry_after, "417")

    @mock.patch("nzfetch.urllib.request.build_opener")
    @mock.patch("nzfetch.urllib.request.urlopen")
    def test_a_wait_sent_with_a_success_is_kept(self, urlopen, build_opener):
        """Regression: a waiting page can answer 200. Its Retry-After was dropped, so a 404 on the retry read as "no such file"."""
        os.environ["FETCH_PROXY"] = "http://proxy.example:8080"
        os.environ["PROXY_RETRIES"] = "1"
        page = FakeResponse(b"<html>Checking your browser - Incapsula</html>", "text/html")
        page.headers["Retry-After"] = "417"
        urlopen.side_effect = [page]
        build_opener.return_value.open.side_effect = [http_error(404)]
        with self.assertRaises(nzfetch.FetchError) as caught:
            nzfetch.fetch_bytes("https://example.test/data")
        self.assertEqual((caught.exception.retry_after, caught.exception.limited), ("417", True))
        # Regression: that 404 was raised as UnexpectedReply, so skills said the source had changed.
        self.assertNotIsInstance(caught.exception, nzfetch.UnexpectedReply)
        urlopen.side_effect = [http_error(404)]
        with self.assertRaises(nzfetch.UnexpectedReply):
            nzfetch.fetch_bytes("https://example.test/data")

    def test_the_body_of_an_error_reply_is_decoded(self):
        text = b'{"success": false}'
        for coding, body, expected in (("gzip", gzip.compress(text), text), (None, text, text), ("gzip", b"broken", b""), ("br", text, b""), ("gzip", b"", b"")):
            with self.subTest(coding=coding, body=body):
                failure = nzfetch.FetchError("HTTP 409")
                failure.__cause__ = urllib.error.HTTPError("https://example.test", 409, "x", {"Content-Encoding": coding} if coding else {}, io.BytesIO(body))
                self.assertEqual(nzfetch.error_reply(failure), expected)
        self.assertEqual(nzfetch.error_reply(nzfetch.FetchError("timed out")), b"")

    @mock.patch("nzfetch.urllib.request.build_opener")
    @mock.patch("nzfetch.urllib.request.urlopen")
    def test_a_caller_can_ask_what_an_earlier_attempt_was_told(self, urlopen, build_opener):
        os.environ["FETCH_PROXY"] = "http://proxy.example:8080"
        os.environ["PROXY_RETRIES"] = "1"
        urlopen.side_effect = [http_error(429, "417"), FakeResponse(b"fine", "text/plain")]
        build_opener.return_value.open.side_effect = [FakeResponse(b"not a table", "text/plain")]
        self.assertEqual(nzfetch.fetch_bytes("https://example.test/data")[0], b"not a table")
        self.assertEqual(nzfetch.earlier_wait(), "417")
        self.assertEqual([nzfetch.wait_with(code) for code in (2, 4, 5, 6, 7)], [None, "417", "417", "417", None])
        # Regression: a failure known to have no wait was given the latest fetch's, which was about another address.
        self.assertEqual([nzfetch.wait_with(5, stated) for stated in (nzfetch.NO_WAIT, "90", None)], [None, "90", "417"])
        nzfetch.forget_wait()
        self.assertEqual((nzfetch.earlier_wait(), nzfetch.wait_with(6)), (None, None))
        nzfetch.fetch_bytes("https://example.test/other")
        self.assertIsNone(nzfetch.earlier_wait())

    def test_a_stalled_body_still_counts_as_an_answer(self):
        """Regression: headers arrived and the body stalled, but the source was called unreachable."""
        with local_server([("Content-Length", "20")], b"partial", stall=1.5) as url:
            with self.assertRaises(nzfetch.FetchError) as caught:
                nzfetch.fetch_bytes(url, timeout=0.3)
        self.assertFalse(caught.exception.no_answer)
        self.assertIn("timed out", str(caught.exception))

    @mock.patch("nzfetch.urllib.request.build_opener")
    @mock.patch("nzfetch.urllib.request.urlopen")
    def test_a_stalled_body_through_the_proxy_keeps_an_earlier_block(self, urlopen, build_opener):
        os.environ["FETCH_PROXY"] = "http://proxy.example:8080"
        os.environ["PROXY_RETRIES"] = "1"
        stalled = FakeResponse()
        stalled.read = mock.Mock(side_effect=TimeoutError("timed out"))
        for first, retry_after in ((http_error(429, "120"), "120"), (urllib.error.URLError("refused"), None)):
            urlopen.side_effect = [first]
            build_opener.return_value.open.side_effect = [stalled]
            with self.assertRaises(nzfetch.FetchError) as caught:
                nzfetch.fetch_bytes("https://example.test/data")
            self.assertEqual((caught.exception.retry_after, caught.exception.no_answer), (retry_after, False))

    @mock.patch("nzfetch.urllib.request.build_opener")
    @mock.patch("nzfetch.urllib.request.urlopen")
    def test_truncated_body_is_retried_through_the_proxy(self, urlopen, build_opener):
        os.environ["FETCH_PROXY"] = "http://proxy.example:8080"
        os.environ["PROXY_RETRIES"] = "1"
        short = FakeResponse(body=b"abc")
        short.headers["Content-Length"] = "6"
        whole = FakeResponse(body=b"abcdef")
        whole.headers["Content-Length"] = "6"
        urlopen.return_value = short
        build_opener.return_value.open.return_value = whole

        self.assertEqual(nzfetch.fetch_bytes("https://example.test/data")[0], b"abcdef")
        build_opener.return_value.open.assert_called_once()

    def test_content_length_is_only_enforced_when_it_frames_the_body(self):
        cases = {
            "absent": ({}, {}),
            "chunked": ({"Content-Length": "9", "Transfer-Encoding": "chunked"}, {}),
            "malformed": ({"Content-Length": "9x"}, {}),
            "negative": ({"Content-Length": "-9"}, {}),
            "contradictory but chunked": ({"Content-Length": "9, 4", "Transfer-Encoding": "chunked"}, {}),
            "contradictory reply to head": ({"Content-Length": "9, 4"}, {"_method": "HEAD"}),
            "huge but chunked": ({"Content-Length": "9" * 4400, "Transfer-Encoding": "chunked"}, {}),
            "no content": ({"Content-Length": "9"}, {"status": 204}),
            "not modified": ({"Content-Length": "9"}, {"status": 304}),
            "head": ({"Content-Length": "9"}, {"_method": "HEAD"}),
            "repeated equal": ({"Content-Length": "3, 3"}, {}),
            "repeated equal with a leading zero": ({"Content-Length": "3, 03"}, {}),
        }
        for name, (headers, attributes) in cases.items():
            with self.subTest(name):
                response = FakeResponse(body=b"abc")
                response.headers.update(headers)
                for attribute, value in attributes.items():
                    setattr(response, attribute, value)
                self.assertEqual(nzfetch._read_response_limited(response), b"abc")
        response = FakeResponse(body=b"abc")
        response.headers.update({"Content-Length": "4", "Content-Encoding": "gzip"})
        with self.assertRaises(nzfetch.IncompleteResponse):
            nzfetch._read_response_limited(response)

    def test_contradictory_lengths_are_rejected_when_http_client_reads_the_first(self):
        # Regression: older http.client reads only to the first length, so a CSV lost its last row.
        # Newer versions refuse the reply themselves; the next test covers whichever is installed.
        for lengths in (("15", "19"), ("19", "15"), ("15, 19",), ("19", "19x"), ("9" * 4400,)):
            response = FakeResponse(body=b"id,name\n1,aa\n2")
            response.headers = email.message.Message()
            for value in lengths:
                response.headers["Content-Length"] = value
            with self.subTest(lengths=[value[:12] for value in lengths]), mock.patch(
                "nzfetch.urllib.request.urlopen", return_value=response
            ), self.assertRaisesRegex(nzfetch.FetchError, "Content-Length"):
                nzfetch.fetch_bytes("https://example.test/data.csv")

    def test_contradictory_or_implausible_lengths_are_a_typed_failure(self):
        rows = b"id,name\n1,aa\n2,bbb\n"
        for lengths in (("15", "19"), ("19", "15"), ("15, 19",), ("19", "19", "15"), ("19", "19x"), ("9" * 4400,), ("0" * 4399 + "7",), ("9" * 19,)):
            with self.subTest(lengths=[value[:12] for value in lengths]), local_server(
                [("Content-Length", value) for value in lengths], rows
            ) as url:
                with self.assertRaises(nzfetch.FetchError):
                    nzfetch.fetch_bytes(url, timeout=5)
        with local_server([("Content-Length", "15"), ("Content-Length", "19"), ("Transfer-Encoding", "identity")], rows) as url:
            with self.assertRaises(nzfetch.FetchError):
                nzfetch.fetch_bytes(url, timeout=5)
        with local_server([("Content-Length", "19"), ("Content-Length", "19")], rows) as url:
            self.assertEqual(nzfetch.fetch_bytes(url, timeout=5)[0], rows)

    def test_reply_without_a_body_may_name_an_encoding(self):
        headers = [("Content-Encoding", "gzip"), ("Content-Length", "120")]
        with local_server(headers, b"") as url:
            body, content_type, _ = nzfetch.fetch_bytes(url, method="HEAD", timeout=5)
        self.assertEqual((body, content_type), (b"", "text/csv"))
        with local_server([("Content-Encoding", "gzip")], b"", status=204) as url:
            self.assertEqual(nzfetch.fetch_bytes(url, timeout=5)[0], b"")
        with local_server([("Content-Encoding", "gzip"), ("Content-Length", "0")], b"") as url:
            with self.assertRaises(nzfetch.InvalidCompressedBody):
                nzfetch.fetch_bytes(url, timeout=5)

    @mock.patch("nzfetch.urllib.request.urlopen")
    def test_invalid_caller_limit_is_rejected_before_network(self, urlopen):
        for max_bytes in (0, -1, True, 1.5, "8"):
            with self.subTest(max_bytes=max_bytes), self.assertRaisesRegex(
                ValueError, "positive integer"
            ):
                nzfetch.fetch_bytes(
                    "https://example.test/data", max_bytes=max_bytes
                )
        urlopen.assert_not_called()

    @mock.patch("nzfetch.urllib.request.urlopen")
    def test_bounded_gzip_and_deflate_responses_are_decoded(self, urlopen):
        for encoding, encoded in (
            ("gzip", gzip.compress(b"decoded")),
            ("deflate", zlib.compress(b"decoded")),
        ):
            with self.subTest(encoding=encoding):
                urlopen.return_value = FakeResponse(
                    body=encoded, content_encoding=encoding
                )
                body, _content_type, _final_url = nzfetch.fetch_bytes(
                    "https://example.test/data"
                )
                self.assertEqual(body, b"decoded")

    @mock.patch("nzfetch.urllib.request.urlopen")
    def test_content_encoding_lists_are_decoded_in_reverse_application_order(
        self, urlopen
    ):
        cases = (
            ("gzip, deflate", zlib.compress(gzip.compress(b"decoded"))),
            ("deflate,gzip", gzip.compress(zlib.compress(b"decoded"))),
        )
        for encoding, encoded in cases:
            with self.subTest(encoding=encoding):
                urlopen.return_value = FakeResponse(
                    body=encoded, content_encoding=encoding
                )
                body, _content_type, _final_url = nzfetch.fetch_bytes(
                    "https://example.test/data"
                )
                self.assertEqual(body, b"decoded")

    @mock.patch("nzfetch.urllib.request.urlopen")
    def test_identity_content_encoding_is_a_bounded_passthrough(self, urlopen):
        urlopen.return_value = FakeResponse(
            body=b"decoded", content_encoding="identity"
        )

        body, _content_type, _final_url = nzfetch.fetch_bytes(
            "https://example.test/data"
        )

        self.assertEqual(body, b"decoded")

    @mock.patch("nzfetch.urllib.request.urlopen")
    def test_unsupported_or_malformed_content_encodings_raise_typed_failures(
        self, urlopen
    ):
        for encoding in ("br", "plaintext", "gzip,", ",gzip", "identity, gzip"):
            with self.subTest(encoding=encoding):
                urlopen.return_value = FakeResponse(
                    body=b"opaque", content_encoding=encoding
                )
                with self.assertRaisesRegex(
                    nzfetch.FetchError, "Content-Encoding"
                ) as caught:
                    nzfetch.fetch_bytes("https://example.test/data")
                self.assertNotIsInstance(
                    caught.exception, nzfetch.InvalidCompressedBody
                )

    @mock.patch("nzfetch.urllib.request.urlopen")
    def test_plaintext_advertised_as_gzip_raises_typed_failure(self, urlopen):
        urlopen.return_value = FakeResponse(
            body=b"<html><body>valid-looking source page</body></html>",
            content_encoding="gzip",
        )

        with self.assertRaisesRegex(
            nzfetch.InvalidCompressedBody, "invalid gzip response body"
        ):
            nzfetch.fetch_bytes("https://example.test/data")

    @mock.patch("nzfetch.urllib.request.urlopen")
    def test_plaintext_advertised_as_deflate_raises_typed_failure(self, urlopen):
        urlopen.return_value = FakeResponse(
            body=b"<html><body>valid-looking source page</body></html>",
            content_encoding="deflate",
        )

        with self.assertRaisesRegex(
            nzfetch.InvalidCompressedBody, "invalid deflate response body"
        ):
            nzfetch.fetch_bytes("https://example.test/data")

    @mock.patch("nzfetch.urllib.request.urlopen")
    def test_empty_advertised_compressed_body_raises_typed_failure(self, urlopen):
        for encoding in ("gzip", "deflate"):
            with self.subTest(encoding=encoding):
                urlopen.return_value = FakeResponse(body=b"", content_encoding=encoding)
                with self.assertRaisesRegex(
                    nzfetch.InvalidCompressedBody,
                    f"invalid {encoding} response body",
                ):
                    nzfetch.fetch_bytes("https://example.test/data")

    @mock.patch("nzfetch.urllib.request.urlopen")
    def test_trailing_garbage_in_advertised_compressed_body_raises_typed_failure(
        self, urlopen
    ):
        for encoding, encoded in (
            ("gzip", gzip.compress(b"decoded") + b"trailing garbage"),
            ("deflate", zlib.compress(b"decoded") + b"trailing garbage"),
        ):
            with self.subTest(encoding=encoding):
                urlopen.return_value = FakeResponse(
                    body=encoded,
                    content_encoding=encoding,
                )
                with self.assertRaisesRegex(
                    nzfetch.InvalidCompressedBody,
                    f"invalid {encoding} response body",
                ):
                    nzfetch.fetch_bytes("https://example.test/data")

    @mock.patch("nzfetch.urllib.request.urlopen")
    def test_truncated_advertised_compression_raises_invalid_body(self, urlopen):
        for encoding, encoded in (
            ("gzip", gzip.compress(b"decoded payload")[:-4]),
            ("deflate", zlib.compress(b"decoded payload")[:-2]),
        ):
            with self.subTest(encoding=encoding):
                urlopen.return_value = FakeResponse(
                    body=encoded,
                    content_encoding=encoding,
                )
                with self.assertRaises(nzfetch.InvalidCompressedBody):
                    nzfetch.fetch_bytes("https://example.test/data")

    @mock.patch("nzfetch.urllib.request.urlopen")
    def test_valid_raw_deflate_fallback_is_retained(self, urlopen):
        compressor = zlib.compressobj(wbits=-zlib.MAX_WBITS)
        encoded = compressor.compress(b"decoded raw stream") + compressor.flush()
        urlopen.return_value = FakeResponse(body=encoded, content_encoding="deflate")

        body, _content_type, _final_url = nzfetch.fetch_bytes(
            "https://example.test/data"
        )

        self.assertEqual(body, b"decoded raw stream")

    @mock.patch("nzfetch.urllib.request.urlopen")
    def test_concatenated_gzip_members_are_decoded(self, urlopen):
        urlopen.return_value = FakeResponse(
            body=gzip.compress(b"first") + gzip.compress(b"second"),
            content_encoding="gzip",
        )

        body, _content_type, _final_url = nzfetch.fetch_bytes(
            "https://example.test/data"
        )

        self.assertEqual(body, b"firstsecond")

    @mock.patch("nzfetch.urllib.request.urlopen")
    def test_concatenated_gzip_member_limit_raises_typed_failure(self, urlopen):
        urlopen.return_value = FakeResponse(
            body=b"".join(gzip.compress(value) for value in (b"one", b"two", b"three")),
            content_encoding="gzip",
        )

        with (
            mock.patch.object(nzfetch, "MAX_GZIP_MEMBERS", 2),
            self.assertRaisesRegex(nzfetch.ResponseTooLarge, "gzip member limit"),
        ):
            nzfetch.fetch_bytes("https://example.test/data")

    @mock.patch("nzfetch.urllib.request.urlopen")
    def test_wire_response_limit_raises_typed_failure_without_unbounded_read(
        self, urlopen
    ):
        response = FakeResponse(body=b"x" * 9)
        urlopen.return_value = response

        with (
            mock.patch.object(nzfetch, "MAX_COMPRESSED_RESPONSE_BYTES", 8),
            self.assertRaises(nzfetch.ResponseTooLarge),
        ):
            nzfetch.fetch_bytes("https://example.test/data")

        self.assertTrue(response.read_sizes)
        self.assertTrue(
            all(isinstance(size, int) and size > 0 for size in response.read_sizes)
        )

    @mock.patch("nzfetch.urllib.request.urlopen")
    def test_caller_wire_limit_rejects_before_decompression(self, urlopen):
        response = FakeResponse(body=b"x" * 9, content_encoding="gzip")
        urlopen.return_value = response

        with self.assertRaisesRegex(nzfetch.ResponseTooLarge, "8-byte"):
            nzfetch.fetch_bytes("https://example.test/data", max_bytes=8)

        self.assertEqual(response.read_sizes, [9])

    @mock.patch("nzfetch.urllib.request.urlopen")
    def test_caller_limit_does_not_relax_global_wire_limit(self, urlopen):
        response = FakeResponse(body=b"x" * 9)
        urlopen.return_value = response

        with (
            mock.patch.object(nzfetch, "MAX_COMPRESSED_RESPONSE_BYTES", 8),
            self.assertRaisesRegex(nzfetch.ResponseTooLarge, "8-byte"),
        ):
            nzfetch.fetch_bytes("https://example.test/data", max_bytes=10)

        self.assertEqual(response.read_sizes, [9])

    @mock.patch("nzfetch.urllib.request.urlopen")
    def test_gzip_decompressed_limit_raises_typed_failure(self, urlopen):
        urlopen.return_value = FakeResponse(
            body=gzip.compress(b"expanded!"),
            content_encoding="gzip",
        )

        with (
            mock.patch.object(nzfetch, "MAX_DECOMPRESSED_RESPONSE_BYTES", 8),
            self.assertRaises(nzfetch.ResponseTooLarge),
        ):
            nzfetch.fetch_bytes("https://example.test/data")

    @mock.patch("nzfetch.urllib.request.urlopen")
    def test_caller_limit_rejects_decompression_overrun(self, urlopen):
        encoded = gzip.compress(b"x" * 1000)
        self.assertLessEqual(len(encoded), 64)
        urlopen.return_value = FakeResponse(
            body=encoded,
            content_encoding="gzip",
        )

        with self.assertRaisesRegex(nzfetch.ResponseTooLarge, "64-byte"):
            nzfetch.fetch_bytes("https://example.test/data", max_bytes=64)

    @mock.patch("nzfetch.urllib.request.urlopen")
    def test_caller_decompressed_response_exactly_at_limit_is_accepted(self, urlopen):
        encoded = gzip.compress(b"x" * 64)
        self.assertLessEqual(len(encoded), 64)
        urlopen.return_value = FakeResponse(
            body=encoded,
            content_encoding="gzip",
        )

        body, _content_type, _final_url = nzfetch.fetch_bytes(
            "https://example.test/data", max_bytes=64
        )

        self.assertEqual(body, b"x" * 64)

    @mock.patch("nzfetch.urllib.request.urlopen")
    def test_caller_limit_does_not_relax_global_decompressed_limit(self, urlopen):
        urlopen.return_value = FakeResponse(
            body=gzip.compress(b"expanded!"),
            content_encoding="gzip",
        )

        with (
            mock.patch.object(nzfetch, "MAX_DECOMPRESSED_RESPONSE_BYTES", 8),
            self.assertRaisesRegex(nzfetch.ResponseTooLarge, "8-byte"),
        ):
            nzfetch.fetch_bytes("https://example.test/data", max_bytes=64)

    @mock.patch("nzfetch.urllib.request.urlopen")
    def test_deflate_decompressed_limit_raises_typed_failure(self, urlopen):
        urlopen.return_value = FakeResponse(
            body=zlib.compress(b"expanded!"),
            content_encoding="deflate",
        )

        with (
            mock.patch.object(nzfetch, "MAX_DECOMPRESSED_RESPONSE_BYTES", 8),
            self.assertRaises(nzfetch.ResponseTooLarge),
        ):
            nzfetch.fetch_bytes("https://example.test/data")

    @mock.patch("nzfetch.urllib.request.urlopen")
    def test_blocked_direct_request_without_proxy_raises_blocked(self, urlopen):
        urlopen.side_effect = http_error(403)

        with self.assertRaises(nzfetch.Blocked):
            nzfetch.fetch_bytes("https://example.test/data")

        urlopen.assert_called_once()

    @mock.patch("nzfetch.urllib.request.urlopen")
    def test_direct_timeout_is_unavailable_not_blocked(self, urlopen):
        urlopen.side_effect = TimeoutError("synthetic socket timeout")

        with self.assertRaises(nzfetch.FetchError) as caught:
            nzfetch.fetch_bytes("https://example.test/data")

        self.assertNotIsInstance(caught.exception, nzfetch.Blocked)
        urlopen.assert_called_once()

    @mock.patch("nzfetch.urllib.request.build_opener")
    @mock.patch("nzfetch.urllib.request.urlopen")
    def test_configured_proxy_runs_after_direct_request(self, urlopen, build_opener):
        os.environ["FETCH_PROXY"] = "http://proxy.test:8080"
        os.environ["PROXY_RETRIES"] = "2"
        urlopen.side_effect = http_error(403)
        opener = mock.Mock()
        opener.open.side_effect = [http_error(403), http_error(403)]
        build_opener.return_value = opener

        with self.assertRaises(nzfetch.Blocked):
            nzfetch.fetch_bytes("https://example.test/data")

        urlopen.assert_called_once()
        self.assertEqual(opener.open.call_count, 2)

    def test_published_data_may_contain_block_page_words(self):
        """Regression: a search that found the book "Just a moment" was reported as blocked."""
        for marker in ("Just a moment", "Attention required", "awswaf"):
            self.assertFalse(nzfetch._looks_like_challenge('\ufeff {"title": "%s"}' % marker, "application/json", expected_json=True))
            self.assertFalse(nzfetch._looks_like_challenge('[{"title": "%s"}]' % marker, "text/html"))
            for page in ("<title>%s</title>", "{%s", "%s"):
                self.assertTrue(nzfetch._looks_like_challenge(page % marker, "text/html"), page)

    @mock.patch("nzfetch.urllib.request.build_opener")
    @mock.patch("nzfetch.urllib.request.urlopen")
    def test_callers_own_block_test_is_retried_through_the_proxy(self, urlopen, build_opener):
        os.environ["FETCH_PROXY"] = "http://proxy.example.test:8080"
        os.environ["PROXY_RETRIES"] = "1"
        urlopen.return_value = FakeResponse(b"The requested URL was rejected")
        build_opener.return_value.open.return_value = FakeResponse(b"data")
        def rejected(text):
            return "rejected" in text
        self.assertEqual(nzfetch.fetch_bytes("https://example.test/data", is_challenge=rejected)[0], b"data")
        urlopen.return_value = FakeResponse(b"The requested URL was rejected")  # a response can be read once
        build_opener.return_value.open.return_value = FakeResponse(b"The requested URL was rejected")
        with self.assertRaises(nzfetch.Blocked):
            nzfetch.fetch_bytes("https://example.test/data", is_challenge=rejected)

    @mock.patch("nzfetch.urllib.request.build_opener")
    @mock.patch("nzfetch.urllib.request.urlopen")
    def test_successful_proxy_attempt_returns_normally(self, urlopen, build_opener):
        os.environ["FETCH_PROXY"] = "http://proxy.test:8080"
        urlopen.side_effect = http_error(403)
        opener = mock.Mock()
        opener.open.return_value = FakeResponse(body=b"from proxy")
        build_opener.return_value = opener

        body, content_type, final_url = nzfetch.fetch_bytes("https://example.test/data")

        self.assertEqual(body, b"from proxy")
        self.assertEqual(content_type, "text/plain")
        self.assertEqual(final_url, "https://example.test/data")
        opener.open.assert_called_once()

    @mock.patch("nzfetch.urllib.request.urlopen")
    def test_exhausted_block_statuses_remain_blocked(self, urlopen):
        for status in (403, 406, 451):
            with self.subTest(status=status):
                urlopen.reset_mock()
                urlopen.side_effect = http_error(status)
                with self.assertRaises(nzfetch.Blocked):
                    nzfetch.fetch_bytes("https://example.test/data")
                urlopen.assert_called_once()

    @mock.patch("nzfetch.urllib.request.urlopen")
    def test_http_200_challenge_body_remains_blocked(self, urlopen):
        urlopen.return_value = FakeResponse(
            body=b"<html>Checking your browser - Incapsula</html>",
            content_type="text/html",
        )

        with self.assertRaises(nzfetch.Blocked):
            nzfetch.fetch_bytes("https://example.test/data")

    @mock.patch("nzfetch.urllib.request.urlopen")
    def test_exhausted_429_raises_rate_limited_without_header(self, urlopen):
        urlopen.side_effect = http_error(429)

        with self.assertRaises(nzfetch.RateLimited) as caught:
            nzfetch.fetch_bytes("https://example.test/data")

        self.assertIsInstance(caught.exception, nzfetch.Blocked)
        self.assertIsNone(caught.exception.retry_after)

    @mock.patch("nzfetch.urllib.request.build_opener")
    @mock.patch("nzfetch.urllib.request.urlopen")
    def test_final_proxy_429_preserves_retry_after(self, urlopen, build_opener):
        os.environ["FETCH_PROXY"] = "http://proxy.test:8080"
        os.environ["PROXY_RETRIES"] = "2"
        urlopen.side_effect = http_error(429, "60")
        opener = mock.Mock()
        opener.open.side_effect = [http_error(429, "90"), http_error(429, "120")]
        build_opener.return_value = opener

        with self.assertRaises(nzfetch.RateLimited) as caught:
            nzfetch.fetch_bytes("https://example.test/data")

        self.assertEqual(caught.exception.retry_after, "120")
        self.assertEqual(opener.open.call_count, 2)

    @mock.patch("nzfetch.urllib.request.build_opener")
    @mock.patch("nzfetch.urllib.request.urlopen")
    def test_final_429_without_header_keeps_most_recent_retry_after(
        self, urlopen, build_opener
    ):
        os.environ["FETCH_PROXY"] = "http://proxy.test:8080"
        os.environ["PROXY_RETRIES"] = "1"
        urlopen.side_effect = http_error(429, "60")
        opener = mock.Mock()
        opener.open.side_effect = http_error(429)
        build_opener.return_value = opener

        with self.assertRaises(nzfetch.RateLimited) as caught:
            nzfetch.fetch_bytes("https://example.test/data")

        self.assertEqual(caught.exception.retry_after, "60")

    @mock.patch("nzfetch.urllib.request.build_opener")
    @mock.patch("nzfetch.urllib.request.urlopen")
    def test_final_non_429_status_remains_blocked(self, urlopen, build_opener):
        os.environ["FETCH_PROXY"] = "http://proxy.test:8080"
        os.environ["PROXY_RETRIES"] = "1"
        urlopen.side_effect = http_error(429, "60")
        opener = mock.Mock()
        opener.open.side_effect = http_error(403)
        build_opener.return_value = opener

        with self.assertRaises(nzfetch.Blocked) as caught:
            nzfetch.fetch_bytes("https://example.test/data")

        self.assertNotIsInstance(caught.exception, nzfetch.RateLimited)

    @mock.patch("nzfetch.urllib.request.build_opener")
    @mock.patch("nzfetch.urllib.request.urlopen")
    def test_invalid_proxy_retries_is_actionable(self, urlopen, build_opener):
        os.environ["FETCH_PROXY"] = "http://proxy.test:8080"
        os.environ["PROXY_RETRIES"] = "many"

        with self.assertRaisesRegex(
            nzfetch.FetchError, "PROXY_RETRIES must be an integer"
        ):
            nzfetch.fetch_bytes("https://example.test/data")

        urlopen.assert_not_called()
        build_opener.assert_not_called()

    @mock.patch("nzfetch.urllib.request.build_opener")
    @mock.patch("nzfetch.urllib.request.urlopen")
    def test_negative_proxy_retries_retains_one_proxy_attempt(
        self, urlopen, build_opener
    ):
        os.environ["FETCH_PROXY"] = "http://proxy.test:8080"
        os.environ["PROXY_RETRIES"] = "-4"
        urlopen.side_effect = http_error(403)
        opener = mock.Mock()
        opener.open.side_effect = http_error(403)
        build_opener.return_value = opener

        with self.assertRaises(nzfetch.Blocked):
            nzfetch.fetch_bytes("https://example.test/data")

        opener.open.assert_called_once()

    @mock.patch("nzfetch.urllib.request.build_opener")
    @mock.patch("nzfetch.urllib.request.urlopen")
    def test_blocked_message_does_not_leak_proxy_credentials(
        self, urlopen, build_opener
    ):
        os.environ["FETCH_PROXY"] = "http://user:secret@proxy.test:8080"
        os.environ["PROXY_RETRIES"] = "1"
        urlopen.side_effect = http_error(403)
        opener = mock.Mock()
        opener.open.side_effect = http_error(403)
        build_opener.return_value = opener

        with self.assertRaises(nzfetch.Blocked) as caught:
            nzfetch.fetch_bytes("https://example.test/data")

        message = str(caught.exception)
        self.assertNotIn("user:secret", message)
        self.assertNotIn("proxy.test", message)

    def test_same_page_rejects_post_redirect_to_get_at_same_url(self):
        with local_server([], b"empty") as url:
            with self.assertRaises(nzfetch.WrongPage):
                nzfetch.fetch_bytes(url, data=b"q=kea", same_page=True)

    def test_same_page_refuses_an_answer_to_a_different_question(self):
        asked = "https://www.example.test/find?name=kea&page=2"
        for final in ("https://www.example.test/find", "https://www.example.test/find?name=tui&page=2",
                      "https://www.example.test/find?name=kea&page=2&page=3",
                      "https://www.example.test/?name=kea&page=2", "https://other.test/find?name=kea&page=2"):
            with self.subTest(final=final), mock.patch.object(
                    urllib.request, "urlopen", side_effect=lambda *_a, **_k: FakeResponse(b"{}", final_url=final)):
                for fetch in (nzfetch.fetch_text, nzfetch.fetch_json, nzfetch.fetch_bytes):
                    with self.assertRaisesRegex(nzfetch.WrongPage, "different page"):
                        fetch(asked, same_page=True)
                self.assertEqual(nzfetch.fetch_text(asked), "{}")

    def test_same_page_accepts_only_another_way_of_writing_the_address(self):
        for asked, finals in (
            ("http://www.example.test/Find%20it?name=a%20b&empty=&tag=1&tag=2", (
                "http://www.example.test/Find%20it?name=a%20b&empty=&tag=1&tag=2",
                "https://example.test/Find it/?empty=&name=a+b&tag=1&tag=2", "https://example.test:443/Find%20it?tag=1&tag=2&empty=&name=a%20b#top")),
            ("https://example.test", ("https://example.test/", "https://www.example.test")),
            ("https://example.test/caf%C3%A9/%7Eann", ("https://example.test/caf\u00e9/~ann", "https://example.test/caf%c3%a9/%7eann/")),
        ):
            for final in finals:
                with self.subTest(final=final):
                    self.assertTrue(nzfetch._is_same_page(asked, final))
        with mock.patch.object(urllib.request, "urlopen", return_value=FakeResponse(final_url="https://www.example.test/a/")):
            self.assertEqual(nzfetch.fetch_text("https://example.test/a", same_page=True), "ok")

    def test_same_page_refuses_every_other_change(self):
        asked = "https://www.example.test/Shop/Item%2FOne?name=kea&tag=1&tag=2"
        for final in (asked + "&page=3", asked + "&lang=en", asked.replace("/Shop/", "/shop/"), asked.replace("%2F", "/"),
                      asked.replace("%2F", "%252F"), asked.replace("kea", "Kea"), asked.replace("tag=1&tag=2", "tag=2&tag=1"),
                      asked.replace("&tag=2", ""), asked.replace("https:", "http:"), asked.replace(".test/", ".test:8443/"),
                      asked.replace("www.", "shop."), asked.replace("One?", "One//?"), asked.replace("/Shop/", "//Shop/"),
                      asked.replace("One?", "One;page=2?"), asked.replace("name=kea", "name=kea%26page=2")):
            with self.subTest(final=final):
                self.assertFalse(nzfetch._is_same_page(asked, final))

    def test_part_of_a_reply_is_refused_when_all_of_it_was_asked_for(self):
        whole = b'{"results": []}'
        for status, content_range in ((206, None), (206, "bytes 0-14/900"), (200, "bytes 0-14/900")):
            def reply(*_args, **_kw):
                answer = FakeResponse(whole, "application/json")
                answer.status = status
                if content_range:
                    answer.headers["Content-Range"] = content_range
                return answer
            with self.subTest(status=status), mock.patch.object(urllib.request, "urlopen", side_effect=reply):
                for fetch in (nzfetch.fetch_json, nzfetch.fetch_text, nzfetch.fetch_bytes):
                    with self.assertRaisesRegex(nzfetch.FetchError, "sent part of the reply"):
                        fetch("https://example.test/")
            nzfetch._check_whole_reply(reply(), {"Range": "bytes=0-14"})  # asked for in part

    def test_same_page_refuses_a_reply_that_is_not_finished(self):
        for status in (202, 204, 205):
            reply = FakeResponse(b"[]")
            reply.status = status
            with self.subTest(status=status), mock.patch.object(urllib.request, "urlopen", return_value=reply):
                with self.assertRaisesRegex(nzfetch.WrongPage, f"HTTP {status}"):
                    nzfetch.fetch_bytes("https://example.test/", same_page=True)

    @mock.patch("nzfetch.urllib.request.build_opener")
    def test_allowlist_rejects_initial_undeclared_host_before_network(
        self, build_opener
    ):
        with self.assertRaisesRegex(nzfetch.FetchError, "declared allowlist"):
            nzfetch.fetch_bytes(
                "https://attacker.example/data",
                allowed_hosts={"example.test"},
            )
        build_opener.assert_not_called()

    def test_allowlist_redirect_handler_rejects_undeclared_host(self):
        handler = nzfetch._AllowlistRedirectHandler(frozenset({"example.test"}))
        with self.assertRaisesRegex(nzfetch.FetchError, "declared allowlist") as caught:
            handler.redirect_request(
                object(), None, 302, "Found", {}, "https://attacker.example/collect"
            )
        self.assertEqual(caught.exception.refused_redirect, "https://attacker.example/collect")

    def test_allowlist_redirect_handler_rejects_credentials_on_origin_change(self):
        handler = nzfetch._AllowlistRedirectHandler(
            frozenset({"example.test", "redirect.example.test"})
        )
        request = urllib.request.Request(
            "https://example.test/data",
            headers={
                "Authorization": "Bearer secret",
                "Proxy-Authorization": "Basic proxy-secret",
                "Cookie": "session=secret",
                "Cookie2": "legacy=secret",
                "X-Request-ID": "safe",
            },
        )

        with self.assertRaisesRegex(nzfetch.FetchError, "credential headers"):
            handler.redirect_request(
                request,
                None,
                302,
                "Found",
                {},
                "https://redirect.example.test/data",
            )

    def test_allowlist_redirect_handler_rejects_supported_api_credentials_case_insensitively(
        self,
    ):
        handler = nzfetch._AllowlistRedirectHandler(
            frozenset({"example.test", "redirect.example.test"})
        )
        for header in (
            "x-API-key",
            "OCP-APIM-subscription-KEY",
            "X-Auth-Token",
            "X-Access-Token",
        ):
            with self.subTest(header=header):
                request = urllib.request.Request(
                    "https://example.test/data",
                    headers={header: "secret"},
                )
                with self.assertRaisesRegex(nzfetch.FetchError, "credential headers"):
                    handler.redirect_request(
                        request,
                        None,
                        302,
                        "Found",
                        {},
                        "https://redirect.example.test/data",
                    )

    def test_allowlist_redirect_handler_rejects_custom_sensitive_header(self):
        handler = nzfetch._AllowlistRedirectHandler(
            frozenset({"example.test", "redirect.example.test"}),
            sensitive_headers={"X-Partner-Credential"},
        )
        request = urllib.request.Request(
            "https://example.test/data",
            headers={"x-PARTNER-credential": "secret"},
        )

        with self.assertRaisesRegex(nzfetch.FetchError, "credential headers"):
            handler.redirect_request(
                request,
                None,
                302,
                "Found",
                {},
                "https://redirect.example.test/data",
            )

    def test_allowlist_redirect_handler_rejects_sensitive_unredirected_header(self):
        handler = nzfetch._AllowlistRedirectHandler(
            frozenset({"example.test", "redirect.example.test"}),
            sensitive_headers={"X-Partner-Credential"},
        )
        request = urllib.request.Request("https://example.test/data")
        request.add_unredirected_header("x-PARTNER-credential", "secret")

        with self.assertRaisesRegex(nzfetch.FetchError, "credential headers"):
            handler.redirect_request(
                request,
                None,
                302,
                "Found",
                {},
                "https://redirect.example.test/data",
            )

    def test_allowlist_redirect_handler_preserves_non_sensitive_header_across_origins(
        self,
    ):
        handler = nzfetch._AllowlistRedirectHandler(
            frozenset({"example.test", "redirect.example.test"})
        )
        request = urllib.request.Request(
            "https://example.test/data",
            headers={"X-Request-ID": "safe"},
        )

        redirected = handler.redirect_request(
            request,
            None,
            302,
            "Found",
            {},
            "https://redirect.example.test/data",
        )

        self.assertIsNotNone(redirected)
        assert redirected is not None
        self.assertEqual(redirected.get_header("X-request-id"), "safe")

    @mock.patch("nzfetch.urllib.request.build_opener")
    def test_fetch_bytes_wires_custom_sensitive_headers_into_redirect_policy(
        self, build_opener
    ):
        opener = mock.Mock()
        opener.open.return_value = FakeResponse(body=b"safe")
        build_opener.return_value = opener

        nzfetch.fetch_bytes(
            "https://example.test/data",
            allowed_hosts={"example.test", "redirect.example.test"},
            sensitive_headers={"X-Partner-Credential"},
        )

        redirect_handler = next(
            handler
            for handler in build_opener.call_args.args
            if isinstance(handler, nzfetch._AllowlistRedirectHandler)
        )
        request = urllib.request.Request(
            "https://example.test/data",
            headers={"X-Partner-Credential": "secret"},
        )
        with self.assertRaisesRegex(nzfetch.FetchError, "credential headers"):
            redirect_handler.redirect_request(
                request,
                None,
                302,
                "Found",
                {},
                "https://redirect.example.test/data",
            )

    @mock.patch("nzfetch.urllib.request.build_opener")
    @mock.patch("nzfetch.urllib.request.urlopen")
    def test_fetch_bytes_guards_sensitive_headers_without_allowlist(
        self, urlopen, build_opener
    ):
        urlopen.return_value = FakeResponse(body=b"unsafe default path")
        opener = mock.Mock()
        opener.open.return_value = FakeResponse(body=b"safe")
        build_opener.return_value = opener

        nzfetch.fetch_bytes(
            "https://example.test/data",
            headers={"x-API-key": "secret"},
        )

        urlopen.assert_not_called()
        redirect_handler = next(
            handler
            for handler in build_opener.call_args.args
            if isinstance(handler, nzfetch._AllowlistRedirectHandler)
        )
        request = urllib.request.Request(
            "https://example.test/data",
            headers={"x-API-key": "secret"},
        )
        with self.assertRaisesRegex(nzfetch.FetchError, "credential headers"):
            redirect_handler.redirect_request(
                request,
                None,
                302,
                "Found",
                {},
                "https://redirect.example.test/data",
            )

    @mock.patch("nzfetch.urllib.request.build_opener")
    @mock.patch("nzfetch.urllib.request.urlopen")
    def test_fetch_bytes_wires_redirect_policy_into_direct_and_proxy_openers(
        self, urlopen, build_opener
    ):
        os.environ["FETCH_PROXY"] = "http://proxy.test:8080"
        os.environ["PROXY_RETRIES"] = "1"
        direct_opener = mock.Mock()
        direct_opener.open.side_effect = http_error(403)
        proxy_opener = mock.Mock()
        proxy_opener.open.return_value = FakeResponse(body=b"safe")
        build_opener.side_effect = [direct_opener, proxy_opener]

        body, _content_type, _final_url = nzfetch.fetch_bytes(
            "https://example.test/data",
            headers={"Authorization": "Bearer secret"},
        )

        self.assertEqual(body, b"safe")
        urlopen.assert_not_called()
        self.assertEqual(build_opener.call_count, 2)
        for opener_call in build_opener.call_args_list:
            with self.subTest(handlers=opener_call.args):
                self.assertTrue(
                    any(
                        isinstance(handler, nzfetch._AllowlistRedirectHandler)
                        for handler in opener_call.args
                    )
                )

    @mock.patch("nzfetch.urllib.request.build_opener")
    @mock.patch("nzfetch.urllib.request.urlopen")
    def test_fetch_bytes_treats_unknown_caller_header_as_sensitive(
        self, urlopen, build_opener
    ):
        urlopen.return_value = FakeResponse(body=b"unsafe default path")
        opener = mock.Mock()
        opener.open.return_value = FakeResponse(body=b"safe")
        build_opener.return_value = opener

        nzfetch.fetch_bytes(
            "https://example.test/data",
            headers={"X-Partner-Credential": "secret"},
        )

        urlopen.assert_not_called()
        redirect_handler = next(
            handler
            for handler in build_opener.call_args.args
            if isinstance(handler, nzfetch._AllowlistRedirectHandler)
        )
        request = urllib.request.Request(
            "https://example.test/data",
            headers={"X-Partner-Credential": "secret"},
        )
        with self.assertRaisesRegex(nzfetch.FetchError, "credential headers"):
            redirect_handler.redirect_request(
                request,
                None,
                302,
                "Found",
                {},
                "https://redirect.example.test/data",
            )

    @mock.patch("nzfetch.urllib.request.build_opener")
    @mock.patch("nzfetch.urllib.request.urlopen")
    def test_fetch_bytes_keeps_non_sensitive_caller_header_on_default_path(
        self, urlopen, build_opener
    ):
        urlopen.return_value = FakeResponse(body=b"safe")

        body, _content_type, _final_url = nzfetch.fetch_bytes(
            "https://example.test/data",
            headers={"X-Request-ID": "trace-only"},
        )

        self.assertEqual(body, b"safe")
        urlopen.assert_called_once()
        build_opener.assert_not_called()

    def test_fetch_bytes_stops_supported_credentials_before_real_cross_origin_redirect(
        self,
    ):
        credential_headers = {
            "Authorization": "Bearer secret",
            "Proxy-Authorization": "Basic proxy-secret",
            "Cookie": "session=secret",
            "Cookie2": "legacy=secret",
            "X-API-Key": "api-secret",
            "Ocp-Apim-Subscription-Key": "subscription-secret",
            "X-Auth-Token": "auth-secret",
            "X-Access-Token": "access-secret",
        }
        with local_cross_origin_redirect() as (
            origin_url,
            origin_requests,
            target_requests,
        ):
            with self.assertRaisesRegex(nzfetch.FetchError, "credential headers"):
                nzfetch.fetch_bytes(
                    origin_url,
                    headers=credential_headers,
                    browser_headers=False,
                    timeout=2,
                )

            self.assertEqual(len(origin_requests), 1)
            for name, value in credential_headers.items():
                with self.subTest(header=name):
                    self.assertEqual(origin_requests[0].get(name), value)
            self.assertEqual(target_requests, [])

    def test_fetch_bytes_stops_custom_credential_before_real_cross_origin_redirect(
        self,
    ):
        with local_cross_origin_redirect() as (
            origin_url,
            origin_requests,
            target_requests,
        ):
            with self.assertRaisesRegex(nzfetch.FetchError, "credential headers"):
                nzfetch.fetch_bytes(
                    origin_url,
                    headers={"X-Request-ID": "partner-secret"},
                    sensitive_headers={"x-request-id"},
                    browser_headers=False,
                    timeout=2,
                )

            self.assertEqual(len(origin_requests), 1)
            self.assertEqual(origin_requests[0].get("X-Request-ID"), "partner-secret")
            self.assertEqual(target_requests, [])

    def test_fetch_bytes_allows_safe_header_across_real_cross_origin_redirect(self):
        safe_headers = {
            "Origin": "http://public.example",
            "Referer": "http://public.example/page",
            "X-Request-ID": "trace-only",
        }
        with local_cross_origin_redirect() as (
            origin_url,
            origin_requests,
            target_requests,
        ):
            body, _content_type, _final_url = nzfetch.fetch_bytes(
                origin_url,
                headers=safe_headers,
                browser_headers=False,
                timeout=2,
            )

            self.assertEqual(body, b"ok")
            self.assertEqual(len(origin_requests), 1)
            self.assertEqual(len(target_requests), 1)
            for name, value in safe_headers.items():
                with self.subTest(header=name):
                    self.assertEqual(target_requests[0].get(name), value)

    def test_a_redirect_whose_own_body_stalls_is_still_followed(self):
        """Regression: the redirect's unread body timed out, so a working server was called dead."""
        with local_server([("Content-Length", "2")], b"ok") as target:
            with local_server([("Location", target), ("Content-Length", "50")], b"moved", 302, stall=2) as origin, \
                    mock.patch.object(nzfetch, "_validate_outbound_url"):  # it refuses the test servers' ports
                body, _content_type, final_url = nzfetch.fetch_bytes(
                    origin, browser_headers=False, timeout=1, allowed_hosts={"127.0.0.1"}
                )
        self.assertEqual((body, final_url), (b"ok", target))

    def test_allowlist_redirect_handler_preserves_credentials_on_same_origin(self):
        handler = nzfetch._AllowlistRedirectHandler(frozenset({"example.test"}))
        request = urllib.request.Request(
            "https://example.test/data",
            headers={"Authorization": "Bearer secret", "Cookie": "session=secret"},
        )

        redirected = handler.redirect_request(
            request, None, 302, "Found", {}, "https://example.test/other"
        )

        self.assertIsNotNone(redirected)
        assert redirected is not None
        self.assertEqual(redirected.get_header("Authorization"), "Bearer secret")
        self.assertEqual(redirected.get_header("Cookie"), "session=secret")

    def test_allowlist_redirect_handler_normalises_default_port_for_same_origin(self):
        handler = nzfetch._AllowlistRedirectHandler(frozenset({"example.test"}))
        request = urllib.request.Request(
            "https://example.test/data",
            headers={"Authorization": "Bearer secret"},
        )

        redirected = handler.redirect_request(
            request, None, 302, "Found", {}, "https://example.test:443/other"
        )

        self.assertIsNotNone(redirected)
        assert redirected is not None
        self.assertEqual(redirected.get_header("Authorization"), "Bearer secret")

    def test_allowlist_redirect_handler_rejects_credentials_on_scheme_upgrade(self):
        handler = nzfetch._AllowlistRedirectHandler(frozenset({"example.test"}))
        request = urllib.request.Request(
            "http://example.test/data",
            headers={"Authorization": "Bearer secret"},
        )

        with self.assertRaisesRegex(nzfetch.FetchError, "credential headers"):
            handler.redirect_request(
                request, None, 302, "Found", {}, "https://example.test/other"
            )

    def test_allowlist_redirect_handler_rejects_https_downgrade(self):
        handler = nzfetch._AllowlistRedirectHandler(frozenset({"example.test"}))
        request = urllib.request.Request(
            "https://example.test/data",
            headers={"Authorization": "Bearer secret"},
        )

        with self.assertRaisesRegex(nzfetch.FetchError, "HTTPS redirect downgrade"):
            handler.redirect_request(
                request, None, 302, "Found", {}, "http://example.test/collect"
            )

    @mock.patch("nzfetch.urllib.request.build_opener")
    def test_allowlisted_request_accepts_exact_host(self, build_opener):
        opener = mock.Mock()
        opener.open.return_value = FakeResponse(body=b"safe")
        build_opener.return_value = opener

        body, _content_type, final_url = nzfetch.fetch_bytes(
            "https://example.test/data",
            allowed_hosts={"example.test"},
        )

        self.assertEqual(body, b"safe")
        self.assertEqual(final_url, "https://example.test/data")
        opener.open.assert_called_once()

    @mock.patch("nzfetch.urllib.request.build_opener")
    def test_allowlisted_request_rejects_escaped_final_url(self, build_opener):
        opener = mock.Mock()
        opener.open.return_value = FakeResponse(
            final_url="https://attacker.example/collect"
        )
        build_opener.return_value = opener

        with self.assertRaisesRegex(nzfetch.FetchError, "declared allowlist"):
            nzfetch.fetch_bytes(
                "https://example.test/data",
                allowed_hosts={"example.test"},
            )


if __name__ == "__main__":
    unittest.main()
