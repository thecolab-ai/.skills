"""nzfetch — shared HTTP helper for For Good skills (Python stdlib only).

Fetches public, unauthenticated NZ sources through one consistent HTTP policy.
It sends a browser-shaped User-Agent and, on a block, retries through a proxy
when one is configured. A rotating pool may provide a different route for each
bounded attempt; a single-IP proxy re-attempts through the same route.

Import it from a skill's `scripts/cli.py` (it lives at the repo's `lib/`, three
parents up from the skill's scripts dir):

    import pathlib, sys
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "lib"))
    import nzfetch

    data = nzfetch.fetch_json("https://catalogue.data.govt.nz/api/3/action/...")

Handle the typed errors so an exhausted block SKIPS rather than hard-fails:

    try:
        data = nzfetch.fetch_json(url)
    except nzfetch.RateLimited as e:
        die(f"network error: rate_limited: retry_after={e.retry_after}: {e}")
    except nzfetch.Blocked as e:
        die(f"network error: {e}")        # smoke tests treat 'network error' as SKIP
    except nzfetch.FetchError as e:
        die(str(e))

nzfetch owns the browser fingerprint. Every request carries a consistent current
Chrome header set by default (User-Agent + matching sec-ch-ua / Sec-Fetch-* /
Accept-Language / Priority). A skill should NOT pass its own fingerprint headers:
a skill User-Agent or sec-ch-ua that disagrees with the rest of the set is itself
a bot signal. Pass ``headers={...}`` only for SEMANTIC headers a source needs (an
API key, Authorization, Referer, Content-Type, X-Requested-With) — those merge
over the defaults and win. nzfetch stays fully capable of overrides: set
``NZFETCH_UA`` for the User-Agent, pass any header in ``headers=`` (it wins), or
use ``browser_headers=False`` for a lean set — but default to nzfetch's headers
wherever they already work.

Environment (all optional):
    FETCH_PROXY / HTTPS_PROXY   rotating proxy URL, e.g. http://user:pass@host:port
                               — a SECRET. Never hard-code it, never print it, never
                               commit it. nzfetch reads it from the env only.
    PROXY_RETRIES              bounded retries through the proxy on a block or a
                               truncated read (default 3, minimum 1). Must be an
                               integer. A rotating pool may provide a different route
                               per retry; a single-IP proxy uses the same route.
    NZFETCH_UA                 override the User-Agent if a source needs a specific one.

Resource limits:
    Responses are read in bounded chunks and capped at 32 MiB of wire/compressed
    bytes. gzip/deflate output is capped independently at 64 MiB, and concatenated
    gzip streams are capped at 100 members. Exceeding a ceiling raises
    ``ResponseTooLarge``, a typed ``FetchError``.

No proxy set → nzfetch just does the single direct request (same as before), so a
skill that imports it keeps working unchanged when no proxy is configured.
"""

from __future__ import annotations

import http.client
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
from collections.abc import Callable, Iterable
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

# Keep the UA version and the sec-ch-ua brand list in sync — a real Chrome sends a
# UA and Client-Hints that agree, and a mismatch is itself a bot signal. Bump this
# one constant to track current stable Chrome. Values below mirror a real Chrome
# request captured from DevTools (macOS, Chrome 149).
CHROME_VERSION = "149"
DEFAULT_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    f"(KHTML, like Gecko) Chrome/{CHROME_VERSION}.0.0.0 Safari/537.36"
)
# The GREASE-style brand list Chrome 149 emits (order + the "Not)A;Brand" token
# match the real header exactly).
SEC_CH_UA = f'"Google Chrome";v="{CHROME_VERSION}", "Chromium";v="{CHROME_VERSION}", "Not)A;Brand";v="24"'
MAX_COMPRESSED_RESPONSE_BYTES = 32 * 1024 * 1024
MAX_DECOMPRESSED_RESPONSE_BYTES = 64 * 1024 * 1024
MAX_GZIP_MEMBERS = 100
MAX_CONTENT_LENGTH_DIGITS = 18
READ_CHUNK_BYTES = 64 * 1024
SENSITIVE_REDIRECT_HEADERS = frozenset(
    {
        "access-token",
        "api-key",
        "apikey",
        "authorization",
        "cookie",
        "cookie2",
        "ocp-apim-subscription-key",
        "proxy-authorization",
        "subscription-key",
        "x-access-token",
        "x-api-key",
        "x-auth-token",
    }
)
SAFE_CALLER_REDIRECT_HEADERS = frozenset(
    {
        "accept",
        "accept-encoding",
        "accept-language",
        "cache-control",
        "content-type",
        "origin",
        "pragma",
        "priority",
        "referer",
        "sec-ch-ua",
        "sec-ch-ua-mobile",
        "sec-ch-ua-platform",
        "sec-fetch-dest",
        "sec-fetch-mode",
        "sec-fetch-site",
        "upgrade-insecure-requests",
        "user-agent",
        "x-request-id",
        "x-requested-with",
    }
)


class FetchError(Exception):
    """A non-recoverable fetch failure (a real HTTP error, bad URL, bad body).

    ``status`` is the HTTP status when the source answered with an error, and
    ``retry_after`` its raw Retry-After header, which a 503 can carry too.
    Both are None for any other failure. ``no_answer`` is True only when the source
    could not be reached or timed out, not when its reply could not be used.
    ``limited`` is True when any attempt was told to slow down, even if that wait is
    over by now: a 404 on the retry is then no proof that the file is missing.
    ``refused_redirect`` is where the source tried to send the request when that host is
    not declared, so a skill can recognise its source's own "out of service" page.
    """

    status: int | None = None
    retry_after: str | None = None
    no_answer: bool = False
    asked_to_wait: bool = False
    refused_redirect: str | None = None

    @property
    def limited(self) -> bool:
        return self.asked_to_wait or self.retry_after is not None


def error_text(exc: FetchError) -> str:
    """The message with any wait the source asked for, for errors shown as plain text."""
    wait = f"(retry after: {exc.retry_after})" if exc.retry_after else ""
    return str(exc) if wait in str(exc) else f"{exc} {wait}"


def retry_seconds(value: str, now: datetime | None = None) -> float | None:
    """Seconds asked for by a Retry-After value: a number, or an HTTP date."""
    try:
        return float(int(value))
    except ValueError:
        pass
    try:
        when = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return (when - (now or datetime.now(timezone.utc))).total_seconds()


class _Wait:
    """Of the waits a source asked for across attempts, the one that ends last.

    Each counts from when its own reply arrived, so a later, shorter one can end last.
    """

    def __init__(self) -> None:
        self._header: str | None = None
        self._arrived = 0.0
        self._ends = float("-inf")
        self.asked = False

    def ask(self, headers, status: int | None = None) -> None:
        self.asked = self.asked or status == 429
        header = headers.get("Retry-After") if headers is not None else None
        if header is None:
            return
        self.asked = True
        now = time.monotonic()
        seconds = retry_seconds(header)
        ends = float("-inf") if seconds is None else now + seconds
        if self._header is None or ends >= self._ends:
            self._header, self._arrived, self._ends = header, now, ends

    def left(self) -> str | None:
        """What is left of it now: a date as sent, or a number less the time since it arrived."""
        try:
            seconds = int(self._header or "")
        except ValueError:
            return self._header
        passed = int(time.monotonic() - self._arrived)
        if passed < 1:
            return self._header
        return str(seconds - passed) if seconds > passed else None

    def on(self, failure: FetchError) -> FetchError:
        """Put what the source asked for on a failure that is about to be raised."""
        failure.retry_after, failure.asked_to_wait = self.left(), self.asked
        return failure


_latest = threading.local()


def earlier_wait() -> str | None:
    """What is left of any wait the source asked for during this thread's latest fetch.

    For a caller that finds the reply it got cannot be used: an earlier attempt may have
    been told to slow down, and that still stands.
    """
    wait = getattr(_latest, "wait", None)
    return wait.left() if wait else None


def forget_wait() -> None:
    """Call when an answer comes from a saved copy: an earlier request's wait is not about it."""
    _latest.wait = None


NO_WAIT = ""  # say this to wait_with when the failure is known to have no wait


def wait_with(code: int, stated: str | None = None) -> str | None:
    """The wait to report with a failure: the one stated, or for a refused or unusable reply (exit 4 to 6) the earlier one.

    Check each reply before asking for the next: this is about the latest fetch only. A failure
    that is not about it (repeated later, or several put together) passes its own wait or NO_WAIT.
    """
    if stated is None and code in (4, 5, 6):
        return earlier_wait()
    return stated or None


class UnexpectedReply(FetchError):
    """The source answered, but rejected the request or sent something that is not JSON.

    Raised for HTTP 4xx, other than blocks, the temporary 408 and 425, and any that follow a
    request to slow down. The source has changed or the request is wrong, so callers should
    not report it as an outage.
    """


class WrongPage(ValueError):
    """With ``same_page``: a redirect answered with something other than what was asked for.

    A ``ValueError``, like any other reply whose content cannot be trusted: the source was
    reached and did not block, but reading its reply would answer a different question.
    """


class ResponseTooLarge(FetchError):
    """The upstream response exceeded a documented in-memory safety ceiling."""


class InvalidCompressedBody(FetchError):
    """The advertised compressed response body was corrupt or incomplete."""


class IncompleteResponse(FetchError):
    """Only part of the reply arrived: the connection closed before the declared
    Content-Length, or the source sent 206 Partial Content to a request for all of it.

    ``fetch_bytes`` retries it like any other truncated read; a caller that
    reads responses itself should treat it as the source being unavailable.
    """


class Blocked(FetchError):
    """Bounded attempts ended at a block or challenge, not a dead source.

    Callers should return an explicit blocked state or soft-fail rather than
    treating it as a citation defect. ``RateLimited`` is the compatible subtype
    for a terminal HTTP 429.
    """


class RateLimited(Blocked):
    """Bounded attempts ended with HTTP 429.

    ``retry_after`` preserves the raw upstream header because it may be either
    delta-seconds or an HTTP date.
    """

    def __init__(self, message: str, *, retry_after: str | None = None):
        super().__init__(message)
        self.retry_after = retry_after


def _browser_headers(url: str, accept: str) -> dict:
    """A realistic current-Chrome request header set. Beyond the User-Agent it
    sends the language, encoding, cache, and Client-Hint / Sec-Fetch-* headers a
    real browser does, and a same-origin Referer — which clears a lot of
    fingerprint-based bot walls at the HTTP layer. Sec-Fetch-* + Accept adapt to
    a document navigation vs an API/asset request.

    NOTE: this cannot change urllib's TLS ClientHello fingerprint (a Python
    signature some advanced WAFs still detect) — for those, the stealth browser
    (fetch.mjs's cloak rung) remains the strongest public-page fallback. Browser-shaped headers
    plus a rotating IP clear the common cases."""
    ua = os.environ.get("NZFETCH_UA") or DEFAULT_UA
    try:
        p = urllib.parse.urlparse(url)
        origin = f"{p.scheme}://{p.netloc}" if p.scheme and p.netloc else ""
    except (ValueError, UnicodeError):
        origin = ""
    is_doc = "text/html" in accept or accept in ("*/*", "")
    h = {
        "User-Agent": ua,
        "Accept": accept
        if accept
        else "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-GB,en-US;q=0.9,en;q=0.8",
        "Accept-Encoding": "gzip, deflate",  # only what we can decode in stdlib
        "Cache-Control": "no-cache",
        "Pragma": "no-cache",
        "sec-ch-ua": SEC_CH_UA,
        "sec-ch-ua-mobile": "?0",
        "sec-ch-ua-platform": '"macOS"',
        # Chrome's Fetch Priority hint: u=0 (highest) for a document navigation,
        # u=1 for an API/subresource fetch. Matches a real request exactly.
        "Priority": "u=0, i" if is_doc else "u=1, i",
        "Sec-Fetch-Dest": "document" if is_doc else "empty",
        "Sec-Fetch-Mode": "navigate" if is_doc else "cors",
        "Sec-Fetch-Site": "same-origin",
    }
    if is_doc:
        h["Upgrade-Insecure-Requests"] = "1"
    if origin:
        h["Referer"] = origin + "/"
    return h


def _minimal_headers(accept: str) -> dict:
    """A LEAN header set — just a browser-ish User-Agent, Accept, language and
    encoding, like a plain urllib request. Some hosts return a clean 200 to a bare
    request but trip a fingerprint bot-wall on the full Client-Hint / Sec-Fetch-*
    set in `_browser_headers` (observed on Interislander / Bluebridge / Eventfinda
    / Auckland Leisure). For those, pass ``browser_headers=False`` so the fetch
    still gets nzfetch's rotating-proxy fallback WITHOUT the headers that make it
    strictly worse than plain urllib."""
    ua = os.environ.get("NZFETCH_UA") or DEFAULT_UA
    return {
        "User-Agent": ua,
        "Accept": accept if accept else "*/*",
        "Accept-Language": "en-NZ,en;q=0.8",
        "Accept-Encoding": "gzip, deflate",
    }


def _has_no_body(response) -> bool:
    """True for responses that never carry a body: 1xx, 204, 304 and replies to HEAD."""
    status = getattr(response, "status", None)
    if isinstance(status, int) and (100 <= status < 200 or status in (204, 304)):
        return True
    return str(getattr(response, "_method", "") or "").upper() == "HEAD"


def _declared_body_length(response) -> int | None:
    """Return the Content-Length that frames *response*'s body, if any.

    ``None`` when the header is absent or not a number, when chunked
    Transfer-Encoding frames the body instead (http.client raises
    ``IncompleteRead`` for a cut-off chunked body), and for responses that
    carry no body. Raises ``FetchError`` when the declared lengths contradict
    each other: http.client reads only as far as the first one, so the body it
    returns may be missing its end. The same goes for a length too large to be
    real, which ``int()`` may refuse to parse.
    """
    headers = getattr(response, "headers", None)
    if headers is None or _has_no_body(response):
        return None
    # http.client ignores any other Transfer-Encoding and uses Content-Length.
    if str(headers.get("Transfer-Encoding") or "").strip().lower() == "chunked":
        return None
    get_all = getattr(headers, "get_all", None)
    values = get_all("Content-Length") if callable(get_all) else [headers.get("Content-Length")]
    declared = {
        part.strip()
        for value in values or ()
        if value is not None
        for part in str(value).split(",")
    }
    longest = max((len(value) for value in declared if value.isdecimal()), default=0)
    if longest > MAX_CONTENT_LENGTH_DIGITS:
        raise FetchError(f"implausible Content-Length of {longest} digits")
    declared = {
        value.lstrip("0") or "0" if value and all("0" <= char <= "9" for char in value) else value
        for value in declared
    }
    if len(declared) > 1:
        raise FetchError("contradictory Content-Length values; the response body may be cut off")
    value = next(iter(declared), "")
    if not value or not all("0" <= char <= "9" for char in value):
        return None
    return int(value)


def _read_response_limited(response, max_bytes: int | None = None) -> bytes:
    """Read at most the documented wire/compressed ceiling, never unbounded.

    ``HTTPResponse.read(amt)`` returns a short body without raising when the
    connection closes early, so a body shorter than its valid Content-Length
    raises ``IncompleteResponse`` instead of being returned as complete.
    Contradictory lengths raise ``FetchError`` before anything is read.
    """
    limit = MAX_COMPRESSED_RESPONSE_BYTES if max_bytes is None else max_bytes
    declared = _declared_body_length(response)
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = response.read(min(READ_CHUNK_BYTES, limit + 1 - total))
        if not chunk:
            if declared is not None and total < declared:
                raise IncompleteResponse(
                    f"connection closed after {total} of {declared} declared bytes"
                )
            return b"".join(chunks)
        chunks.append(chunk)
        total += len(chunk)
        if total > limit:
            raise ResponseTooLarge(
                f"response exceeded the {limit}-byte wire/compressed limit"
            )


def _zlib_decompress_limited(
    body: bytes,
    wbits: int,
    *,
    concatenated: bool = False,
    max_bytes: int | None = None,
) -> bytes:
    """Decompress with a hard output ceiling, including concatenated gzip members."""
    if not body:
        raise zlib.error("empty compressed response")
    limit = MAX_DECOMPRESSED_RESPONSE_BYTES if max_bytes is None else max_bytes
    output = bytearray()
    pending = body
    member_count = 0
    while pending:
        member_count += 1
        if concatenated and member_count > MAX_GZIP_MEMBERS:
            raise ResponseTooLarge(
                f"compressed response exceeded the {MAX_GZIP_MEMBERS}-member gzip member limit"
            )
        decompressor = zlib.decompressobj(wbits)
        remaining = limit - len(output)
        output.extend(decompressor.decompress(pending, remaining + 1))
        if len(output) > limit or decompressor.unconsumed_tail:
            raise ResponseTooLarge(
                f"decompressed response exceeded the {limit}-byte limit"
            )
        remaining = limit - len(output)
        output.extend(decompressor.flush(remaining + 1))
        if len(output) > limit:
            raise ResponseTooLarge(
                f"decompressed response exceeded the {limit}-byte limit"
            )
        if not decompressor.eof:
            raise zlib.error("incomplete compressed response")
        if not concatenated and decompressor.unused_data:
            raise zlib.error("trailing data after compressed response")
        pending = decompressor.unused_data if concatenated else b""
    return bytes(output)


def _content_encoding_tokens(content_encoding: str | None) -> list[str]:
    """Parse the ordered HTTP Content-Encoding list and reject ambiguity."""
    if content_encoding is None or not content_encoding.strip():
        return []
    tokens = [token.strip().lower() for token in content_encoding.split(",")]
    if any(not token for token in tokens):
        raise FetchError("malformed Content-Encoding header")
    if tokens == ["identity"]:
        return []
    if "identity" in tokens:
        raise FetchError("identity cannot be combined with another Content-Encoding")
    unsupported = [token for token in tokens if token not in {"gzip", "deflate"}]
    if unsupported:
        raise FetchError(f"unsupported Content-Encoding: {unsupported[0]}")
    return tokens


def _decompress(
    body: bytes, content_encoding: str | None, max_bytes: int | None = None
) -> bytes:
    """Decode supported codings in reverse application order within hard limits.

    Invalid advertised compression fails closed. The only compatibility fallback
    retained is decoding a valid raw DEFLATE stream after zlib-wrapped decoding
    fails; malformed input never falls back to unverified response bytes.
    """
    decoded = body
    for encoding in reversed(_content_encoding_tokens(content_encoding)):
        if encoding == "gzip":
            try:
                decoded = _zlib_decompress_limited(
                    decoded,
                    16 + zlib.MAX_WBITS,
                    concatenated=True,
                    max_bytes=max_bytes,
                )
            except zlib.error as exc:
                raise InvalidCompressedBody("invalid gzip response body") from exc
            continue
        try:
            decoded = _zlib_decompress_limited(
                decoded, zlib.MAX_WBITS, max_bytes=max_bytes
            )
        except zlib.error:
            try:
                decoded = _zlib_decompress_limited(
                    decoded, -zlib.MAX_WBITS, max_bytes=max_bytes
                )
            except zlib.error as exc:
                raise InvalidCompressedBody("invalid deflate response body") from exc
    return decoded


def _normalise_allowed_hosts(
    allowed_hosts: Iterable[str] | None,
) -> frozenset[str] | None:
    if allowed_hosts is None:
        return None
    return frozenset(
        str(host).strip().lower().rstrip(".")
        for host in allowed_hosts
        if str(host).strip()
    )


def _validate_outbound_url(url: str, allowed_hosts: frozenset[str]) -> None:
    try:
        parsed = urllib.parse.urlparse(url)
        port = parsed.port
    except ValueError as exc:
        raise FetchError(f"invalid outbound URL: {url!r}") from exc
    hostname = (parsed.hostname or "").lower().rstrip(".")
    default_port = (
        443 if parsed.scheme == "https" else 80 if parsed.scheme == "http" else None
    )
    if (
        parsed.scheme not in {"http", "https"}
        or not hostname
        or hostname not in allowed_hosts
        or parsed.username is not None
        or parsed.password is not None
        or port not in {None, default_port}
    ):
        raise FetchError(
            f"outbound URL host is not in the declared allowlist: {hostname or url!r}"
        )


def _url_origin(parsed: urllib.parse.ParseResult) -> tuple[str, str, int | None]:
    """Return an RFC-style origin with default ports normalised."""
    scheme = parsed.scheme.lower()
    port = parsed.port
    if port is None:
        port = 443 if scheme == "https" else 80 if scheme == "http" else None
    return scheme, (parsed.hostname or "").lower().rstrip("."), port


class _AllowlistRedirectHandler(urllib.request.HTTPRedirectHandler):
    def __init__(
        self,
        allowed_hosts: frozenset[str] | None,
        *,
        same_page: bool = False,
        sensitive_headers: Iterable[str] | None = None,
    ):
        super().__init__()
        self.same_page = same_page
        self.allowed_hosts = allowed_hosts
        self.sensitive_headers = SENSITIVE_REDIRECT_HEADERS | frozenset(
            str(name).strip().lower()
            for name in sensitive_headers or ()
            if str(name).strip()
        )

    def _has_sensitive_headers(self, request) -> bool:
        return any(
            name.lower() in self.sensitive_headers
            for header_map in (request.headers, request.unredirected_hdrs)
            for name in header_map
        )

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if self.allowed_hosts is not None:
            try:
                _validate_outbound_url(newurl, self.allowed_hosts)
            except FetchError as exc:
                exc.refused_redirect = newurl
                raise
        old = urllib.parse.urlparse(req.full_url)
        new = urllib.parse.urlparse(newurl)
        old_scheme = old.scheme.lower()
        new_scheme = new.scheme.lower()
        if old_scheme == "https" and new_scheme == "http":
            raise FetchError("HTTPS redirect downgrade is not allowed")

        old_origin = _url_origin(old)
        new_origin = _url_origin(new)
        if old_origin != new_origin and self._has_sensitive_headers(req):
            raise FetchError(
                "cross-origin redirect with credential headers is not allowed"
            )
        following = super().redirect_request(req, fp, code, msg, headers, newurl)
        if self.same_page and following and (following.get_method() != req.get_method() or following.data != req.data):
            if fp is not None:
                fp.close()
            raise WrongPage("Redirect changed the request method or body")
        # urllib reads the redirect's own body to the end before following it. That body is not
        # needed, and one that stalls would look like a server that never answered.
        if following is not None and fp is not None:
            fp.read = lambda *_args: b""
        return following


_ESCAPED = re.compile("%([0-9a-fA-F]{2})")
_UNRESERVED = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~")


def _canonical_path(path: str) -> str:
    """The path with only equivalent escapes made equal (RFC 3986, 6.2.2). "%2F" is not "/"."""

    def one(found: re.Match) -> str:
        char = chr(int(found[1], 16))
        return char if char in _UNRESERVED else found[0].upper()

    # Characters sent raw by one side and escaped by the other, other than the ones with a meaning.
    path = urllib.parse.quote(path, safe="/%:@!$&'()*+,;=~")
    path = _ESCAPED.sub(one, path)
    return path[:-1] if path.endswith("/") else path


def _is_same_page(url: str, final_url: str) -> bool:
    """Whether *final_url* is only another way of writing *url*.

    The changes allowed are the ones a site makes to its own canonical address: ``www.`` added
    or dropped, http to https, one trailing slash, and equivalent escapes. The path keeps its
    letter case and its encoded separators, and the query keeps every name and value with none
    added. The fragment is never sent, so it does not count.
    """
    old, new = urllib.parse.urlsplit(url), urllib.parse.urlsplit(final_url)
    if (old.scheme.lower(), new.scheme.lower()) not in {("http", "http"), ("http", "https"), ("https", "https")}:
        return False

    def site(parsed: urllib.parse.SplitResult) -> tuple[str, int | None]:
        usual = {"http": 80, "https": 443}[parsed.scheme.lower()]
        port = parsed.port
        return (parsed.hostname or "").lower().rstrip(".").removeprefix("www."), None if port in (None, usual) else port

    def query(parsed: urllib.parse.SplitResult) -> list[tuple[str, str]]:
        # Sorted by name only, so repeated values stay in the order they were sent.
        return sorted(urllib.parse.parse_qsl(parsed.query, keep_blank_values=True, errors="surrogateescape"), key=lambda pair: pair[0])

    try:
        return (site(old), _canonical_path(old.path), query(old)) == (site(new), _canonical_path(new.path), query(new))
    except ValueError:
        return False


def _check_whole_reply(response, headers_sent: dict) -> None:
    """Refuse part of a reply when all of it was asked for."""
    if any(name.lower() == "range" for name in headers_sent):
        return
    status = getattr(response, "status", None)
    headers = getattr(response, "headers", None)
    if status == 206 or (headers is not None and headers.get("Content-Range")):
        raise IncompleteResponse("the source sent part of the reply to a request for all of it")


def proxy_url() -> str:
    """The configured rotating-proxy URL, or "" for direct. A SECRET — read from
    the env only, never returned to logs by callers."""
    return (
        os.environ.get("FETCH_PROXY")
        or os.environ.get("HTTPS_PROXY")
        or os.environ.get("https_proxy")
        or ""
    )


def _proxy_retries() -> int:
    """Return the configured retry count with the existing minimum of one."""
    raw = os.environ.get("PROXY_RETRIES", "3")
    try:
        return max(1, int(raw))
    except ValueError as exc:
        raise FetchError("PROXY_RETRIES must be an integer") from exc


# Reliable bot-wall fingerprints — a real page NEVER contains these, so they flag
# a challenge regardless of content type (safe for HTML/XML sources).
_CHALLENGE_MARKERS = (
    "incapsula",
    "_incapsula_resource",
    "request unsuccessful",
    "checking your browser",
    "cf-browser-verification",
    "cf-chl-",
    "cf_chl_",
    "attention required",
    "just a moment",
    "verifying you are human",
    "verify you are human",
    "enable javascript and cookies to continue",
    "performing security verification",
    "ddos protection by",
    "unusual traffic from your",
    "<title>radware page</title>",
    # AWS WAF challenge / CAPTCHA shell (served at HTTP 200, so status alone
    # misses it; without these an AWS-WAF-walled API reads as an empty success —
    # the ADR-0006 mirror risk. Seen on eventfinda.co.nz and some *.govt.nz).
    "token.awswaf.com",
    "awswaf",
    "gokuprops",
)


def _is_json_document(body: str) -> bool:
    """True for a complete JSON object or array."""
    text = body.lstrip("\ufeff").strip()
    if text[:1] not in ("{", "["):
        return False
    try:
        json.loads(text)
    except (ValueError, RecursionError):
        return False
    return True


def _looks_like_challenge(
    body: str, content_type: str, *, expected_json: bool = False
) -> bool:
    """True if the response is a bot-wall interstitial rather than the real page.

    Two signals: (1) a reliable challenge fingerprint anywhere in the body — a
    real page never contains these, but published data can ("Just a moment" is a
    book title), so a body that parses as JSON is data; (2) ONLY when the caller expected JSON, an
    HTML body / markup (an API answering with an interstitial instead of data).
    Plain HTML or XML on its own is NOT flagged — legitimate HTML-scraper and
    OData/RSS/XML skills fetch exactly that."""
    low = body[:6000].lower()
    if any(m in low for m in _CHALLENGE_MARKERS):
        return not _is_json_document(body)
    if expected_json:
        head = body.lstrip()[:1]
        # Actual JSON despite a mislabelled text/html Content-Type (several NZ
        # govt APIs do this) is NOT a challenge.
        if head in ("{", "["):
            return False
        # An API that answers with markup instead of data is a challenge.
        if head == "<" or "text/html" in content_type:
            return True
    return False


def fetch_bytes(
    url: str,
    *,
    timeout: int = 30,
    accept: str = "*/*",
    headers: dict | None = None,
    data: bytes | None = None,
    method: str | None = None,
    context=None,
    expect_json: bool | None = None,
    browser_headers: bool = True,
    allowed_hosts: Iterable[str] | None = None,
    sensitive_headers: Iterable[str] | None = None,
    max_bytes: int | None = None,
    is_challenge: Callable[[str], bool] | None = None,
    same_page: bool = False,
    _wait: _Wait | None = None,
) -> tuple[bytes, str, str]:
    """Fetch *url* → (body, content_type, final_url). GET by default; pass
    ``data`` (bytes) for a POST. A full drop-in for a skill's own
    ``urllib.request`` call:

    - ``headers`` — extra request headers (e.g. an API key / Authorization),
      merged OVER the default browser User-Agent + Accept (so callers can
      override either). Auth headers are preserved through the proxy.
    - ``data`` / ``method`` — request body / HTTP method for non-GET calls.
    - ``context`` — a custom ``ssl.SSLContext`` if a source needs one.
    - ``expect_json`` — whether an HTML/markup body should count as a bot-wall
      interstitial (an API answering a challenge instead of data). ``None``
      (default) infers it from the ``accept`` string (``"json"`` present). The
      typed entrypoints set it EXPLICITLY: ``fetch_text`` passes ``False`` so a
      real HTML/XML page is never mis-flagged no matter what ``accept`` it sends,
      and ``fetch_json`` passes ``True``. This removes the footgun where an HTML
      fetch that left ``application/json`` in ``accept`` got its real page flagged.
    - ``browser_headers`` — ``True`` (default) sends the full Chrome header set;
      ``False`` sends only a lean UA + Accept + language + encoding. Use ``False``
      for the few hosts that 200 on a bare request but bot-wall the full
      Client-Hint / Sec-Fetch-* set — the fetch still gets the rotating-proxy
      fallback without the headers that make it worse than plain urllib.
    - ``allowed_hosts`` — optional exact host allowlist. The initial URL and
      every redirect are rejected before a request can leave the declared host
      set. Credential-bearing callers should provide this defence in depth;
      redirect credential protection is also enforced when it is omitted.
    - ``sensitive_headers`` — optional additional caller credential-header names.
      Known auth, cookie, API-key, subscription-key, and access-token names are
      protected by default. Unknown caller-provided header names are treated as
      sensitive too; the small explicit safe set contains only standard request
      controls such as Accept, User-Agent, and X-Request-ID. Any cross-origin
      redirect carrying a protected header is rejected, while same-origin
      redirects preserve it. Use this option to mark an otherwise-safe name as
      source-specific credential material.
    - ``is_challenge`` — optional extra test of a successful reply's decoded text.
      True means a block page the built-in fingerprints miss; it is then retried
      through the proxy and reported like any other challenge.
    - ``same_page`` — ``True`` raises ``WrongPage`` when a redirect ends anywhere but another
      way of writing the same address: another site, path or letter case, or a query value
      lost, changed or added. It also refuses method or body loss and HTTP 202, 204 or 205. Use it wherever the reply
      itself does not prove which question it answers: a search that redirects to a blank
      form would otherwise read as no results.
    - ``max_bytes`` — optional positive per-call cap for both wire/compressed and
      decoded bytes. It can only tighten, never relax, the global safety ceilings.

    Tries a DIRECT request first; on HTTP 403/406/429/451 or a recognised HTML
    challenge, runs the configured bounded proxy attempts. Raises ``RateLimited``
    if the final attempt is HTTP 429, ``Blocked`` for other exhausted block or
    challenge outcomes, and ``FetchError`` for other HTTP/URL failures."""
    if max_bytes is not None and (
        isinstance(max_bytes, bool) or not isinstance(max_bytes, int) or max_bytes <= 0
    ):
        raise ValueError("max_bytes must be a positive integer")
    wire_limit = (
        min(max_bytes, MAX_COMPRESSED_RESPONSE_BYTES)
        if max_bytes
        else MAX_COMPRESSED_RESPONSE_BYTES
    )
    decoded_limit = (
        min(max_bytes, MAX_DECOMPRESSED_RESPONSE_BYTES)
        if max_bytes
        else MAX_DECOMPRESSED_RESPONSE_BYTES
    )

    allowed = _normalise_allowed_hosts(allowed_hosts)
    if allowed is not None:
        _validate_outbound_url(url, allowed)
    caller_header_names = frozenset(str(name).lower() for name in headers or {})
    protected_headers = (
        SENSITIVE_REDIRECT_HEADERS
        | (caller_header_names - SAFE_CALLER_REDIRECT_HEADERS)
        | frozenset(
            str(name).strip().lower()
            for name in sensitive_headers or ()
            if str(name).strip()
        )
    )
    caller_has_sensitive_headers = bool(caller_header_names & protected_headers)
    hdrs = (
        _browser_headers(url, accept) if browser_headers else _minimal_headers(accept)
    )
    if headers:
        hdrs.update(headers)  # caller headers (API key, auth, custom UA/Accept) win
    # Whether an HTML body counts as a challenge. Explicit from the entrypoint
    # (fetch_text=False, fetch_json=True) when given; else inferred from accept.
    expects_json = (
        expect_json if expect_json is not None else ("json" in (accept or "").lower())
    )
    proxy = proxy_url()
    guard_redirect = allowed is not None or caller_has_sensitive_headers or (
        same_page and (data is not None or method == "POST"))
    if not guard_redirect:
        openers: list = [None]  # attempt 1 = direct urlopen for backwards compatibility
    else:
        direct_handlers: list = [
            _AllowlistRedirectHandler(allowed, sensitive_headers=protected_headers, same_page=same_page)
        ]
        if context is not None:
            direct_handlers.append(urllib.request.HTTPSHandler(context=context))
        openers = [urllib.request.build_opener(*direct_handlers)]
    if proxy:
        handler = urllib.request.ProxyHandler({"http": proxy, "https": proxy})
        # A custom SSL context must be baked into an HTTPSHandler on the opener —
        # OpenerDirector.open() does NOT accept a context= kwarg (passing it raises
        # TypeError), so it can't be forwarded per-call like urlopen's.
        extra = (
            [_AllowlistRedirectHandler(allowed, sensitive_headers=protected_headers, same_page=same_page)]
            if guard_redirect
            else []
        )
        if context is not None:
            extra.append(urllib.request.HTTPSHandler(context=context))
        retries = _proxy_retries()
        openers += [urllib.request.build_opener(handler, *extra)] * retries
    # context= only goes to the direct urlopen; the proxy openers carry it in their handler.
    direct_kw = {"timeout": timeout}
    if context is not None:
        direct_kw["context"] = context
    last = "no attempt made"
    last_status = None
    wait = _latest.wait = _wait or _Wait()
    last_was_block = False
    # Once any attempt got a reply, a later one that can't connect (often the proxy itself)
    # must not replace that outcome: it is what the source said, with its retry time.
    answered = False
    for opener in openers:
        replied = False  # this attempt's headers arrived, whatever happens to the body
        req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
        try:
            resp = (
                opener.open(req, timeout=timeout)
                if opener
                else urllib.request.urlopen(req, **direct_kw)
            )
            replied = True
            wait.ask(resp.headers)  # a waiting page can answer 200, with the wait in its headers
            final_url = resp.geturl()
            if allowed is not None:
                _validate_outbound_url(final_url, allowed)
            _check_whole_reply(resp, hdrs)
            body = _read_response_limited(resp, wire_limit)
            # A HEAD or 204 reply describes an encoding without sending a body.
            if body or not _has_no_body(resp):
                body = _decompress(
                    body, resp.headers.get("Content-Encoding"), decoded_limit
                )
            content_type = (resp.headers.get("Content-Type") or "").lower()
        except urllib.error.HTTPError as e:
            # WAF bot-walls: 403/429 classic, 406 is Akamai's "Not Acceptable"
            # bot block (seen on aucklandcouncil.govt.nz — a bare curl gets it
            # too), 451 some edge WAFs. Rotate to a fresh IP and retry; if every
            # attempt hits it, it surfaces as a typed blocked/rate-limited state.
            answered = True
            if e.code in (403, 406, 429, 451):
                last = f"HTTP {e.code}"
                last_status = e.code
                last_was_block = True
                # A wait the source asked for still stands when a later attempt is blocked.
                wait.ask(e.headers, e.code)
                continue
            wait.ask(e.headers)
            # After a request to slow down, a refusal is no proof that the source has changed.
            changed = 400 <= e.code < 500 and e.code not in (408, 425) and not wait.asked
            failure = (UnexpectedReply if changed else FetchError)(f"HTTP {e.code} from {url}")
            failure.status = e.code
            raise wait.on(failure) from e
        except urllib.error.URLError as e:
            if answered:
                continue
            last = f"network error: {e.reason}"
            last_status = None
            last_was_block = False
            continue
        except (TimeoutError, OSError) as e:  # bare socket timeout / connection reset
            # A body that stalls or is cut off still came from a source that answered.
            if last_was_block or (answered and not replied):
                answered = answered or replied
                continue
            answered = replied
            last = f"network error: {e}"
            last_status = None
            last_was_block = False
            continue
        except WrongPage:
            raise
        except ValueError as e:
            # http.client may raise this itself for a Content-Length too long to parse.
            failure = FetchError(f"invalid URL or response header from {url}: {str(e)[:200]}")
            raise wait.on(failure) from e
        except http.client.HTTPException as e:
            # A truncated / malformed response body — most often
            # http.client.IncompleteRead when a chunked response is cut off
            # mid-stream (common through a proxy on a large body). Transient:
            # retry (a fresh connection / IP usually completes it).
            answered = True
            if last_was_block:
                continue
            last = f"network error: incomplete read ({type(e).__name__})"
            last_status = None
            last_was_block = False
            continue
        except IncompleteResponse as e:
            # The same failure when Content-Length framed the body: retry.
            answered = True
            if last_was_block:
                continue
            last = f"network error: incomplete read ({e})"
            last_status = None
            last_was_block = False
            continue
        except FetchError as e:
            # A reply that can't be used (corrupt, too large) doesn't cancel an earlier wait.
            wait.on(e)
            raise
        text = body.decode("utf-8", "replace")
        if _looks_like_challenge(text, content_type, expected_json=expects_json) or (
            is_challenge is not None and is_challenge(text)
        ):
            answered = True
            last = "bot-challenge interstitial"
            last_status = None
            last_was_block = True
            continue  # rotate and retry
        if same_page and getattr(resp, "status", None) in (202, 204, 205):
            # Accepted, or finished with nothing to send, is not an answer to a question.
            raise WrongPage(f"{url} answered HTTP {resp.status}, which is not a finished reply")
        if same_page and not _is_same_page(url, final_url):
            raise WrongPage(f"{url} was answered by a different page: {final_url[:300]}")
        return body, content_type, final_url
    retry_after = wait.left()
    if last_status == 429:
        raise wait.on(
            RateLimited(f"{url} rate-limited after {len(openers)} attempt(s); retry later.")
        )
    if last_was_block:
        blocked = Blocked(
            f"{url} blocked after {len(openers)} attempt(s) ({last}). The public source is "
            f"blocking this network; use an official fallback or configure FETCH_PROXY "
            f"for bounded proxy retries."
            # Most callers print this message only, so it carries the wait itself.
            + (f" (retry after: {retry_after})" if retry_after else "")
        )
        raise wait.on(blocked)
    failure = FetchError(f"{url} unavailable after {len(openers)} attempt(s) ({last})")
    failure.no_answer = not answered
    raise wait.on(failure)


def error_reply(exc: FetchError, max_bytes: int = 100_000) -> bytes:
    """The decoded body sent with an HTTP error, or b"" if there is none or it can't be decoded.

    Reading it can raise OSError or http.client.HTTPException if the source stops partway.
    """
    reply = exc.__cause__
    if not isinstance(reply, urllib.error.HTTPError):
        return b""
    body = reply.read(max_bytes)
    if not body:
        return b""
    try:
        return _decompress(body, (reply.headers or {}).get("Content-Encoding"), max_bytes)
    except FetchError:
        return b""


def fetch_text(url: str, *, encoding: str = "utf-8", **kw) -> str:
    # Text/HTML/XML callers never want their real page read as a JSON challenge.
    kw.setdefault("expect_json", False)
    body, _ct, _final = fetch_bytes(url, **kw)
    return body.decode(encoding, "replace")


def fetch_json(url: str, **kw):
    kw.setdefault("accept", "application/json,*/*")
    kw.setdefault("expect_json", True)  # an HTML answer here IS a challenge
    wait = _Wait()  # still stands if the reply that ends the attempts is not JSON
    body, content_type, _final = fetch_bytes(url, _wait=wait, **kw)
    raw = body.decode("utf-8", "replace")
    try:
        return json.loads(raw)
    except json.JSONDecodeError as e:
        # A challenge that returned HTTP 200 + real-looking length can slip past
        # fetch_bytes; catch it here so it reads as a block, not malformed JSON.
        if _looks_like_challenge(raw, content_type, expected_json=True):
            raise wait.on(
                Blocked(f"{url} returned a non-JSON bot-challenge (blocked, not a dead source).")
            ) from e
        raise wait.on(UnexpectedReply(f"invalid JSON from {url}: {e}")) from e
