#!/usr/bin/env python3
"""Query NZ government ministers, their portfolios, and their press releases.

Data source: beehive.govt.nz (the official NZ Government website).

- `latest`    : newest government releases/speeches site-wide. Keyless — reads the
                allowlisted RSS feed, works with no browser.
- `minister`  : a single minister's profile (name, portfolios, recent articles).
- `articles`  : all releases/speeches/features attributed to a given minister.

Data source: dpmc.govt.nz Ministerial List (needs no browser clearance).

- `list`      : every minister with every role, and the list's date.
- `portfolio` : who holds a portfolio, including acting and associate ministers.

`minister` and `articles` read minister pages that sit behind Incapsula bot
protection. Pass `--browser` once to clear the challenge with CloakBrowser
(https://github.com/CloakHQ/CloakBrowser); the clearance cookies are cached in a
temp file and reused by plain HTTP for ~10 minutes, so subsequent calls need no
browser. See references/api-notes.md for detail.
"""
from __future__ import annotations

import argparse
import contextlib
from datetime import datetime, timezone
from html import unescape as _html_unescape
import json
import math
import os
import pathlib
import re
import sys
import tempfile
import time
import urllib.parse
import xml.etree.ElementTree as ET
from typing import Any

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "lib"))
import ministerial_list  # noqa: E402
import nzfetch  # noqa: E402

BASE = "https://www.beehive.govt.nz"
ALLOWED_HOSTS = frozenset({"www.beehive.govt.nz"})
RSS_URL = f"{BASE}/rss.xml"
CACHE_FILE = os.path.join(tempfile.gettempdir(), "nz-ministers-incap.json")
CACHE_TTL_SECONDS = 300  # reuse browser-obtained Incapsula clearance (sessions are short-lived)
ARTICLE_TYPES = ("release", "speech", "feature")


class ApiError(RuntimeError):
    """Upstream/network failure with a clean human message."""


class BlockedError(ApiError):
    """Upstream returned a bot-protection / Incapsula block."""


class SchemaError(ApiError):
    """Upstream returned unparseable or unexpected schema content."""


class InputError(ApiError):
    """The caller asked for something that does not exist."""


class ClearanceUnavailable(RuntimeError):
    """Minister pages need Incapsula clearance and none is available."""


# ---------------------------------------------------------------------------
# HTTP helpers
# ---------------------------------------------------------------------------

def _open(url: str, headers: dict[str, str], timeout: int = 10) -> str:
    """Fetch `url` as text via the shared nzfetch helper. Raises nzfetch.Blocked
    on a bot wall / network error and nzfetch.FetchError on a real HTTP error;
    callers translate those into the skill's own ApiError / clearance flow."""
    accept = headers.get("Accept") or "*/*"
    extra = {k: v for k, v in headers.items() if k.lower() != "accept"}
    return nzfetch.fetch_text(
        url,
        headers=extra,
        accept=accept,
        timeout=timeout,
        allowed_hosts=ALLOWED_HOSTS,
    )


# Markers of the page we actually asked for. A body carrying any of these is
# the real content even if Imperva injected its `_Incapsula_Resource` script.
MINISTER_PAGE_MARKERS = ("minister__title", "taxonomy-term--type-ministers")
RSS_MARKERS = ("<rss", "<channel")

# Signals that a body IS the Incapsula interstitial, not merely a normal page
# with the vendor's tracking script injected: the challenge iframe, the
# "incident ID" notice, or the "Request unsuccessful" title text.
_INCAP_CHALLENGE_RE = re.compile(
    r"<iframe\b[^>]*\bsrc=[\"']?[^\"'>]*_incapsula_resource"
    r"|incapsula\s+incident\s+id"
    r"|request\s+unsuccessful",
    re.I,
)
# Interstitials are tiny; a page this short with an Incapsula marker and none
# of the expected content is treated as a challenge.
_CHALLENGE_MAX_BYTES = 5000


def is_incapsula(text: str, expected: tuple[str, ...] = MINISTER_PAGE_MARKERS) -> bool:
    """True only when `text` is an Incapsula challenge page.

    A vendor-string hit alone is not enough (Imperva injects
    `_Incapsula_Resource` scripts into normal pages). The page must also lack
    the expected content AND show a challenge signal (challenge iframe /
    incident notice, or a short interstitial-sized body)."""
    low = text.lower()
    if "incapsula" not in low:
        return False
    if any(marker in low for marker in expected):
        return False
    return bool(_INCAP_CHALLENGE_RE.search(text)) or len(text) < _CHALLENGE_MAX_BYTES


def fetch_rss() -> str:
    """The root RSS feed is allowlisted and needs no clearance."""
    try:
        text = _open(RSS_URL, {"Accept": "application/rss+xml, application/xml, */*"})
    except nzfetch.Blocked as e:
        raise BlockedError("beehive RSS feed is temporarily blocked; try again shortly") from e
    except nzfetch.FetchError as e:
        raise ApiError(f"network error contacting beehive.govt.nz: {e}") from e
    if is_incapsula(text, RSS_MARKERS):
        raise BlockedError("beehive RSS feed is temporarily blocked; try again shortly")
    return text


# ---------------------------------------------------------------------------
# Incapsula clearance (cookie bootstrap via CloakBrowser, cached for reuse)
# ---------------------------------------------------------------------------

def load_clearance() -> dict[str, str] | None:
    try:
        with open(CACHE_FILE, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or not data.get("cookie") or not data.get("ua"):
        return None
    try:
        ts = float(data.get("ts", 0))
    except (TypeError, ValueError):
        return None
    if not math.isfinite(ts) or time.time() - ts > CACHE_TTL_SECONDS:
        return None
    return {"ua": data["ua"], "cookie": data["cookie"]}


def save_clearance(ua: str, cookie: str) -> None:
    # Session cookies are sensitive; keep the cache file private (temp dirs are
    # world-readable on multi-user hosts).
    tmp = CACHE_FILE + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump({"ua": ua, "cookie": cookie, "ts": time.time()}, fh, allow_nan=False)
    os.replace(tmp, CACHE_FILE)


def _http_get(url: str, clearance: dict[str, str]) -> str:
    try:
        return _open(
            url,
            {
                "User-Agent": clearance["ua"],
                "Cookie": clearance["cookie"],
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "en-NZ,en;q=0.9",
                "Referer": BASE + "/",
            },
        )
    except nzfetch.Blocked:
        # beehive re-challenged this bare HTTP client (or the network is down).
        # Return the Incapsula marker fetch_protected already checks for so it
        # falls back to the browser path exactly as before.
        return "_incapsula_resource"
    except nzfetch.FetchError as e:
        # A real HTTP status (e.g. 404 for an unknown minister slug). Preserve the
        # "HTTP <code>" text so _resolve_minister's 404 detection still works.
        raise ApiError(str(e)) from e


class BrowserSessionLimit(ClearanceUnavailable):
    """CloakBrowser refused a session because the licence's concurrent-session limit is in use."""


class BrowserLaunchFailed(ClearanceUnavailable):
    """CloakBrowser is installed but failed to start for any reason other than the session limit."""


# CloakBrowser >= 0.7: the Pro binary exits 76 when the licence's concurrent-session
# limit is reached, and the Python wrapper re-raises that as CloakBrowserLicenseError
# with this fixed message (cloakbrowser/license.py _LICENSE_EXIT_MESSAGES[76]). Only
# that exact state is "seat busy". Codes 77-79 (invalid/missing key, licence server
# unreachable, local config) and every other launch error are real failures.
CLOAKBROWSER_SESSION_LIMIT_EXIT = 76
CLOAKBROWSER_SESSION_LIMIT_TEXT = "CloakBrowser Pro: session limit reached"


def _is_cloakbrowser_licence_error(exc: BaseException) -> bool:
    """Any CloakBrowserLicenseError (exit 76-79), including one raised after the CDP handshake."""
    return type(exc).__name__ == "CloakBrowserLicenseError"


def _is_cloakbrowser_session_limit(exc: BaseException) -> bool:
    return _is_cloakbrowser_licence_error(exc) and str(exc).lstrip().startswith(
        CLOAKBROWSER_SESSION_LIMIT_TEXT
    )


def _browser_start_error(exc: BaseException) -> ClearanceUnavailable:
    """Classify a CloakBrowser start-up failure: session limit (exit 76) or launch failure."""
    if _is_cloakbrowser_session_limit(exc):
        return BrowserSessionLimit(
            "browser_session_limit: CloakBrowser concurrent-session limit reached "
            f"(CloakBrowserLicenseError, binary exit {CLOAKBROWSER_SESSION_LIMIT_EXIT})"
        )
    lines = str(exc).strip().splitlines()
    detail = lines[0][:240] if lines else ""
    return BrowserLaunchFailed(
        f"browser_launch_failed: CloakBrowser is installed but failed to start ({type(exc).__name__}: {detail})"
    )


def _browser_fetch(url: str) -> tuple[str, str, str]:
    """Open `url` in CloakBrowser, clear the Incapsula challenge, and return
    (html, user_agent, cookie_header).

    Reading the page from the browser itself — rather than replaying cookies over
    plain HTTP — is what reliably gets past the challenge (Incapsula re-challenges
    a bare HTTP client even with valid cookies when the IP is under scrutiny). The
    returned cookies are still cached so quiet periods can use the fast HTTP path.
    """
    try:
        import cloakbrowser  # noqa: F401
    except Exception as exc:  # pragma: no cover - optional host dependency
        raise ClearanceUnavailable(
            "cloakbrowser_not_installed: install CloakBrowser to clear beehive's bot "
            "protection (https://github.com/CloakHQ/CloakBrowser)."
        ) from exc

    from cloakbrowser import launch

    browser = None
    try:
        # CloakBrowser prints a banner to stdout on some versions — keep stdout clean.
        with contextlib.redirect_stdout(sys.stderr):
            try:
                browser = launch(
                    headless=True,
                    args=["--no-sandbox", "--disable-dev-shm-usage"],
                    timezone="Pacific/Auckland",
                    locale="en-NZ",
                )
                page = browser.new_page()
            except Exception as exc:
                raise _browser_start_error(exc) from exc
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=10000)
            except Exception as exc:
                if _is_cloakbrowser_licence_error(exc):
                    raise _browser_start_error(exc) from exc
                if 'timeout' in type(exc).__name__.lower() or 'ERR_TIMED_OUT' in str(exc):
                    raise ClearanceUnavailable('browser_blocked: Beehive browser navigation timed out') from exc
                raise ApiError(f'Beehive browser navigation failed: {type(exc).__name__}') from exc
            html = ""
            cleared = False
            for _ in range(4):
                page.wait_for_timeout(1000)
                html = page.content()
                if not is_incapsula(html) and len(html) > _CHALLENGE_MAX_BYTES:
                    cleared = True
                    break
            if not cleared:
                raise ClearanceUnavailable(
                    "browser_blocked: CloakBrowser could not clear the beehive bot challenge"
                )
            ua = page.evaluate("() => navigator.userAgent")
            cookie = "; ".join(f'{c["name"]}={c["value"]}' for c in page.context.cookies())
    except Exception as exc:
        if _is_cloakbrowser_licence_error(exc):
            raise _browser_start_error(exc) from exc
        raise
    finally:
        if browser is not None:
            with contextlib.suppress(Exception):
                browser.close()
    return html, ua, cookie


def fetch_protected(url: str, *, allow_browser: bool) -> str:
    """Fetch a bot-protected beehive page.

    Fast path: replay cached Incapsula clearance cookies over plain HTTP. If there
    is no cache, it is stale, or beehive re-challenges the HTTP client, fall back
    (when --browser is allowed) to reading the page directly in CloakBrowser, and
    refresh the cookie cache for subsequent fast calls.
    """
    clearance = load_clearance()
    if clearance is not None:
        html = _http_get(url, clearance)
        if not is_incapsula(html):
            return html
        if not allow_browser:
            raise ClearanceUnavailable(
                "clearance_expired: cached beehive clearance is stale. Re-run with --browser."
            )
    elif not allow_browser:
        raise ClearanceUnavailable(
            "clearance_required: beehive minister pages are behind Incapsula bot "
            "protection. Run this command once with --browser (CloakBrowser) to clear "
            "it; clearance cookies are cached and reused for a few minutes."
        )

    html, ua, cookie = _browser_fetch(url)
    if cookie:
        save_clearance(ua, cookie)
    return html


# ---------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------

def _strip_tags(text: str) -> str:
    stripped = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", _html_unescape(stripped)).strip()


def article_type_from_path(path: str) -> str:
    seg = path.lstrip("/").split("/", 1)[0]
    return seg if seg in ARTICLE_TYPES else "article"


def parse_rss_items(xml_text: str) -> list[dict[str, Any]]:
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as e:
        raise SchemaError(f"could not parse beehive RSS: {e}") from e
    # Fail closed on anything that is not an RSS document: a 200 HTML error
    # page ("Service unavailable") is well-formed XML but not a feed.
    channel = root.find("channel") if root.tag == "rss" else None
    if channel is None:
        raise SchemaError(
            f"beehive RSS is not an <rss><channel> feed (root <{root.tag}>); "
            "the feed may be down or its format has changed"
        )
    raw_items = channel.findall("item")
    items: list[dict[str, Any]] = []
    for item in raw_items:
        title = _html_unescape((item.findtext("title") or "").strip())
        link = (item.findtext("link") or "").strip()
        pub = (item.findtext("pubDate") or "").strip()
        if not link:
            continue
        path = urllib.parse.urlparse(link).path
        items.append(
            {
                "title": title,
                "url": link,
                "slug": path.rstrip("/").split("/")[-1],
                "type": article_type_from_path(path),
                "published": pub,
            }
        )
    if raw_items and not items:
        raise SchemaError("beehive RSS items have no links; the feed format has changed")
    return items


# Each article on a minister page is a <article class="teaser ..."> block.
_TEASER_RE = re.compile(r'<article\b[^>]*class="[^"]*\bteaser\b[^"]*"[^>]*>(.*?)</article>', re.S)
_TYPE_RE = re.compile(r'meta__content-type"[^>]*>(.*?)<', re.S)
_TIME_RE = re.compile(r'<time[^>]*datetime="([^"]+)"[^>]*>(.*?)</time>', re.S)
_TITLE_RE = re.compile(
    r'field--name-node-title.*?<a\s+href="(/[^"#?]+)"[^>]*>(.*?)</a>', re.S
)


def parse_minister_articles(html: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for block in _TEASER_RE.findall(html):
        tm = _TITLE_RE.search(block)
        if not tm:
            continue
        path, title = tm.group(1), _strip_tags(tm.group(2))
        ctype = _TYPE_RE.search(block)
        time_m = _TIME_RE.search(block)
        out.append(
            {
                "title": title,
                "url": BASE + path,
                "slug": path.rstrip("/").split("/")[-1],
                "type": (_strip_tags(ctype.group(1)).lower() if ctype else article_type_from_path(path)),
                "published": time_m.group(1) if time_m else "",
                "published_label": _strip_tags(time_m.group(2)) if time_m else "",
            }
        )
    return out


# The appointments view lists each role as one row (either a <tr> table row or a
# Drupal views-row container):
#   <span class="views-field views-field-field-portfolio"><a href="/portfolio/..">Health</a></span>
#   - <span class="views-field views-field-field-position">Minister</span>
#   <span class="views-field views-field-field-archived"><span class="field-content">..</span></span>
# Extraction is bounded per <tr> row when table rows are present, and the row regex
# itself forbids crossing <tr>, </tr>, or another views-field-field-portfolio so an
# incomplete row can never leak into or swallow the next row.
_TR_RE = re.compile(r"<tr\b[^>]*>(.*?)</tr>", re.S | re.I)
_APPT_SPLIT_RE = re.compile(r"(?=views-field-field-portfolio\b)", re.I)
_APPT_ROW_RE = re.compile(
    r'views-field-field-portfolio\b[^"]*"[^>]*>'
    r'(?:(?!</?tr\b|views-field-field-portfolio).)*?'
    r'<a\b[^>]*\bhref="([^"]+)"[^>]*>((?:(?!</a>).)*?)</a>'
    r'(?:(?!</?tr\b|views-field-field-portfolio).)*?'
    r'views-field-field-position\b[^"]*"[^>]*>((?:(?!</?tr\b|</(?:span|td|div)>|views-field-field-portfolio).)*?)</(?:span|td|div)>'
    r'(?:(?!</?tr\b|views-field-field-portfolio).)*?'
    r'views-field-field-archived\b[^"]*"[^>]*>'
    r'(?:\s*<span\s+class="field-content"[^>]*>((?:(?!</span>).)*?)</span>|((?:(?!</(?:span|td|div)>).)*?)</(?:span|td|div)>)',
    re.S | re.I,
)


def _extract_appt_row(fragment: str) -> tuple[str, str, str, str] | None:
    m = _APPT_ROW_RE.search(fragment)
    if not m:
        return None
    url, portfolio, position, archived_span, archived_plain = m.groups()
    archived = archived_span if archived_span is not None else (archived_plain or "")
    return url, portfolio, position, archived


def parse_minister_roles(
    html: str, base_url: str = BASE + "/", *, require_rows: bool = False
) -> list[dict[str, Any]]:
    """Roles & responsibilities: each portfolio the minister holds + their position.

    With `require_rows`, a page with no parseable appointment rows (current or
    archived) raises SchemaError instead of returning [] — that is markup drift
    or an error page, not a minister with no roles."""
    roles: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    tr_rows = [
        m.group(1) for m in _TR_RE.finditer(html) if "views-field-field-portfolio" in m.group(1)
    ]
    fragments = tr_rows if tr_rows else [
        chunk for chunk in _APPT_SPLIT_RE.split(html) if "views-field-field-portfolio" in chunk
    ]
    matches = [row for fragment in fragments if (row := _extract_appt_row(fragment)) is not None]
    if require_rows and not any(_strip_tags(portfolio) for _, portfolio, _, _ in matches):
        raise SchemaError(
            "no roles & responsibilities rows found on the beehive minister page; "
            "the page layout may have changed"
        )
    for url, portfolio, position, archived in matches:
        name = _strip_tags(portfolio)
        pos = _strip_tags(position)
        key = (name, pos)
        if not name or key in seen:
            continue
        seen.add(key)
        position = pos or "Minister"
        roles.append(
            {
                "portfolio": name,
                "position": position,
                # Mirror beehive's own "Health - Minister" phrasing rather than
                # forcing "of"/"for", which varies by portfolio.
                "title": f"{name} — {position}",
                "url": urllib.parse.urljoin(base_url, _html_unescape(url).strip()),
                "archived": bool(_strip_tags(archived)),
            }
        )
    return [r for r in roles if not r["archived"]]


def parse_biography_url(html: str) -> str | None:
    m = re.search(r'href="(/minister/biography/[^"#?]+)"', html)
    return BASE + m.group(1) if m else None


def parse_minister_id(html: str) -> str | None:
    m = re.search(r"ministers(?:%3A|:)(\d+)", html)
    return m.group(1) if m else None


def parse_latest_diary(html: str, base_url: str = BASE + "/") -> dict[str, Any] | None:
    """The most recent ministerial diary (the minister's published calendar)."""
    view = re.search(
        r"view-ministerial-diaries\b.*?(?=</aside>|</section>|<aside\b|$)", html, re.S
    )
    if not view:
        return None
    block = view.group(0)
    title = re.search(r'views-field-title">\s*<strong[^>]*>(.*?)</strong>', block, re.S)
    when = re.search(r'<time[^>]*datetime="([^"]+)"[^>]*>(.*?)</time>', block, re.S)
    pdf = re.search(r'href="([^"]+\.pdf[^"]*)"', block, re.I)
    if not (title or pdf):
        return None
    pdf_url = (
        urllib.parse.urljoin(base_url, _html_unescape(pdf.group(1)).strip())
        if pdf
        else None
    )
    return {
        "title": _strip_tags(title.group(1)) if title else "",
        "published": when.group(1) if when else "",
        "published_label": _strip_tags(when.group(2)) if when else "",
        "pdf_url": pdf_url,
    }


def diary_archive_url(html: str) -> str | None:
    m = re.search(r'href="(/search\?[^"]*ministerial_diary[^"]*)"', html)
    return urllib.parse.urljoin(BASE + "/", _html_unescape(m.group(1))) if m else None


def parse_minister_profile(html: str, slug: str) -> dict[str, Any]:
    h1 = re.search(r"<h1[^>]*>(.*?)</h1>", html, re.S)
    name = _strip_tags(h1.group(1)) if h1 else slug
    page_url = f"{BASE}/minister/{slug}"
    return {
        "name": name,
        "slug": slug,
        "url": page_url,
        "roles": parse_minister_roles(html, base_url=page_url),
        "biography_url": parse_biography_url(html),
        "latest_diary": parse_latest_diary(html, base_url=page_url),
        "diary_archive_url": diary_archive_url(html),
    }


# ---------------------------------------------------------------------------
# Slug handling
# ---------------------------------------------------------------------------

def slugify(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", text.strip().lower()).strip("-")
    return s


# Minister slugs carry honorific prefixes: "hon-", "rt-hon-" (Prime Minister /
# senior ministers), and a "dr-" element for ministers styled "Dr" (e.g.
# hon-dr-shane-reti). Strip any of these from the supplied name, then try each
# combination, cheapest/most-common first.
_HONORIFIC_PREFIX_RE = re.compile(r"^(rt-)?(hon-)?(dr-)?")
_SLUG_PREFIXES = ("hon-", "rt-hon-", "hon-dr-", "rt-hon-dr-", "dr-", "")


def minister_slug_candidates(value: str) -> list[str]:
    raw = value.strip()
    base = slugify(raw)
    candidates = []
    # If the caller already passed a slug, honour it first.
    if "/" not in raw and " " not in raw and base == raw.lower():
        candidates.append(raw.lower())
    candidates.append(base)
    bare = _HONORIFIC_PREFIX_RE.sub("", base)
    for prefix in _SLUG_PREFIXES:
        candidates.append(prefix + bare)
    # de-dup preserving order
    out: list[str] = []
    for c in candidates:
        if c and c not in out:
            out.append(c)
    return out


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------

def with_provenance(payload):
    payload['meta'] = {'source_url': payload.get('source') or payload.get('url') or BASE,
                       'publisher': 'New Zealand Government',
                       'retrieved_at': datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')}
    return payload


def cmd_latest(args: argparse.Namespace) -> int:
    items = parse_rss_items(fetch_rss())
    if args.type:
        items = [i for i in items if i["type"] == args.type]
    items = items[: args.limit]
    payload = {"source": RSS_URL, "count": len(items), "results": items}
    if args.json:
        print(json.dumps(with_provenance(payload), indent=2, ensure_ascii=False, allow_nan=False))
    else:
        print(f"Latest NZ government releases ({len(items)})")
        for i in items:
            print(f"  [{i['type']}] {i['published']}")
            print(f"    {i['title']}")
            print(f"    {i['url']}")
    return 0


def _resolve_minister(value: str, *, allow_browser: bool) -> tuple[str, str]:
    """Return (slug, html) for the first candidate slug that resolves to a page."""
    saw_404 = False
    clearance_err: ClearanceUnavailable | None = None
    for slug in minister_slug_candidates(value):
        url = f"{BASE}/minister/{slug}"
        try:
            html = fetch_protected(url, allow_browser=allow_browser)
        except ClearanceUnavailable as e:
            clearance_err = e  # bot-wall, not a name problem — report it, don't keep trying
            break
        except ApiError as e:
            if "HTTP 404" in str(e):
                saw_404 = True
                continue
            raise  # genuine network/upstream error
        # Confirm this is a real minister profile, not a 404 / search-results page
        # (beehive serves a "Search" page for unknown minister slugs). Profile
        # pages carry these minister-specific Drupal markers.
        if ("minister__title" in html or "taxonomy-term--type-ministers" in html) and (
            f"/minister/{slug}" in html
        ):
            return slug, html
        saw_404 = True
    if clearance_err is not None:
        raise clearance_err
    if saw_404:
        raise ApiError(
            f"no minister found for {value!r} — try the exact beehive slug, e.g. 'hon-simeon-brown'"
        )
    raise ApiError(f"could not resolve minister {value!r}")


def cmd_minister(args: argparse.Namespace) -> int:
    slug, html = _resolve_minister(args.minister, allow_browser=args.browser)
    profile = parse_minister_profile(html, slug)
    articles = parse_minister_articles(html)
    profile["recent_articles"] = articles[:5]
    profile["article_count_on_page"] = len(articles)
    if args.json:
        print(json.dumps(with_provenance(profile), indent=2, ensure_ascii=False, allow_nan=False))
    else:
        print(profile["name"])
        print(f"  {profile['url']}")
        if profile["roles"]:
            print("  Roles & responsibilities:")
            for r in profile["roles"]:
                print(f"    {r['title']}")
        if profile.get("biography_url"):
            print(f"  Biography: {profile['biography_url']}")
        diary = profile.get("latest_diary")
        if diary:
            label = diary.get("published_label") or diary.get("published") or ""
            print(f"  Latest diary: {diary.get('title') or 'Ministerial diary'} ({label})")
            if diary.get("pdf_url"):
                print(f"    {diary['pdf_url']}")
        if profile["recent_articles"]:
            print("  Recent articles:")
            for a in profile["recent_articles"]:
                print(f"    [{a['type']}] {a.get('published_label') or a['published']} — {a['title']}")
    return 0


def cmd_roles(args: argparse.Namespace) -> int:
    slug, html = _resolve_minister(args.minister, allow_browser=args.browser)
    page_url = f"{BASE}/minister/{slug}"
    roles = parse_minister_roles(html, base_url=page_url, require_rows=True)
    name_m = re.search(r"<h1[^>]*>(.*?)</h1>", html, re.S)
    payload = {
        "minister": slug,
        "name": _strip_tags(name_m.group(1)) if name_m else slug,
        "url": page_url,
        "count": len(roles),
        "roles": roles,
    }
    if args.json:
        print(json.dumps(with_provenance(payload), indent=2, ensure_ascii=False, allow_nan=False))
    else:
        print(f"{payload['name']} — roles & responsibilities ({len(roles)})")
        for r in roles:
            print(f"  {r['title']}")
            print(f"    {r['url']}")
    return 0


def fetch_ministerial_list() -> dict[str, Any]:
    url = ministerial_list.URL
    try:
        text = nzfetch.fetch_text(url, timeout=30, allowed_hosts=frozenset({"www.dpmc.govt.nz"}))
    except nzfetch.Blocked as e:
        raise BlockedError(f"dpmc.govt.nz refused this request, so the Ministerial List was not read. Open {url} in a browser, or try from a New Zealand connection.") from e
    except nzfetch.FetchError as e:
        raise ApiError(f"network error contacting dpmc.govt.nz: {e}") from e
    if is_incapsula(text, ("ministerial-list-table",)):
        raise BlockedError(f"dpmc.govt.nz answered with an access challenge, so the Ministerial List was not read. Open {url} in a browser.")
    try:
        data = ministerial_list.parse_list(text)
    except ministerial_list.ListFormatError as e:
        raise SchemaError(str(e)) from e
    payload = with_provenance({"source": url, **data})
    payload["meta"].update(publisher="Department of the Prime Minister and Cabinet", licence=ministerial_list.LICENCE, latest_data=data["list_date"])
    return payload


def _print_list_header(data: dict[str, Any]) -> None:
    print(f"Ministerial List as at {data['list_date']} ({data['source']})")
    for note in data["notes"]:
        print(f"  Note: {note}")


def cmd_list(args: argparse.Namespace) -> int:
    data = fetch_ministerial_list()
    data = {**{k: v for k, v in data.items() if k != "ministers"}, "count": len(data["ministers"]), "results": data["ministers"]}
    if args.json:
        print(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False))
        return 0
    _print_list_header(data)
    for m in data["results"]:
        print(f"\n{m['name']} — {m['party']}, {m['rank']}")
        for role in m["roles"]:
            print(f"  {role['role']}")
    return 0


def cmd_portfolio(args: argparse.Namespace) -> int:
    data = fetch_ministerial_list()
    found, others = ministerial_list.find_portfolio(data["ministers"], args.portfolio)
    if not found:
        raise InputError(f"no portfolio matching {args.portfolio!r} in the Ministerial List as at {data['list_date']}; run 'list' to see them all")
    data = {**{k: v for k, v in data.items() if k != "ministers"}, "query": args.portfolio, "count": len(found), "results": found, "similar_portfolios": others}
    if args.json:
        print(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False))
        return 0
    _print_list_header(data)
    for row in found:
        print(f"\n{row['role']}: {row['minister']} ({row['party']}, {row['rank']})")
    if others:
        print("\nSimilar portfolios: " + "; ".join(others))
    return 0


def cmd_diary(args: argparse.Namespace) -> int:
    slug, html = _resolve_minister(args.minister, allow_browser=args.browser)
    page_url = f"{BASE}/minister/{slug}"
    diary = parse_latest_diary(html, base_url=page_url)
    payload = {
        "minister": slug,
        "url": page_url,
        "latest_diary": diary,
        "archive_url": diary_archive_url(html),
        "note": "Beehive publishes the latest ministerial diary on the minister page. "
        "The full diary archive is behind a JavaScript search at archive_url.",
    }
    if args.json:
        print(json.dumps(with_provenance(payload), indent=2, ensure_ascii=False, allow_nan=False))
    else:
        if diary:
            label = diary.get("published_label") or diary.get("published") or ""
            print(f"Latest ministerial diary for {slug}: {diary.get('title') or ''} ({label})")
            if diary.get("pdf_url"):
                print(f"  PDF: {diary['pdf_url']}")
        else:
            print(f"No published ministerial diary found for {slug}.")
        if payload["archive_url"]:
            print(f"  Full diary archive: {payload['archive_url']}")
    return 0


def cmd_articles(args: argparse.Namespace) -> int:
    slug, html = _resolve_minister(args.minister, allow_browser=args.browser)
    articles = parse_minister_articles(html)
    if args.type:
        articles = [a for a in articles if a["type"] == args.type]
    articles = articles[: args.limit]
    payload = {
        "minister": slug,
        "url": f"{BASE}/minister/{slug}",
        "count": len(articles),
        "results": articles,
    }
    if args.json:
        print(json.dumps(with_provenance(payload), indent=2, ensure_ascii=False, allow_nan=False))
    else:
        print(f"Articles by {slug} ({len(articles)})")
        for a in articles:
            print(f"  [{a['type']}] {a.get('published_label') or a['published']}")
            print(f"    {a['title']}")
            print(f"    {a['url']}")
    return 0


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _positive_int(value: str) -> int:
    try:
        n = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid int value: {value!r}") from exc
    if n <= 0:
        raise argparse.ArgumentTypeError("value must be a positive integer")
    return n


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        description="Query NZ government ministers, portfolios, and press releases (beehive.govt.nz and dpmc.govt.nz)."
    )
    sub = ap.add_subparsers(dest="command", required=True)

    p_latest = sub.add_parser("latest", help="latest government releases/speeches (keyless RSS)")
    p_latest.add_argument("--limit", type=_positive_int, default=20, help="max items (default 20)")
    p_latest.add_argument("--type", choices=ARTICLE_TYPES, help="filter by content type")
    p_latest.add_argument("--json", action="store_true", help="emit JSON")
    p_latest.set_defaults(func=cmd_latest)

    p_min = sub.add_parser("minister", help="a minister's profile: roles, biography, diary, recent articles")
    p_min.add_argument("minister", help="minister slug or name, e.g. 'hon-simeon-brown' or 'Simeon Brown'")
    p_min.add_argument("--browser", action="store_true", help="use CloakBrowser to clear beehive bot protection")
    p_min.add_argument("--json", action="store_true", help="emit JSON")
    p_min.set_defaults(func=cmd_minister)

    p_roles = sub.add_parser("roles", help="a minister's roles & responsibilities (portfolios + position)")
    p_roles.add_argument("minister", help="minister slug or name, e.g. 'hon-simeon-brown'")
    p_roles.add_argument("--browser", action="store_true", help="use CloakBrowser to clear beehive bot protection")
    p_roles.add_argument("--json", action="store_true", help="emit JSON")
    p_roles.set_defaults(func=cmd_roles)

    p_list = sub.add_parser("list", help="every minister and role from the official Ministerial List, with its date")
    p_list.add_argument("--json", action="store_true", help="emit JSON")
    p_list.set_defaults(func=cmd_list)

    p_port = sub.add_parser("portfolio", help="who holds a portfolio, including acting and associate ministers")
    p_port.add_argument("portfolio", help="portfolio name, e.g. 'health' or 'Minister of Finance'")
    p_port.add_argument("--json", action="store_true", help="emit JSON")
    p_port.set_defaults(func=cmd_portfolio)

    p_diary = sub.add_parser("diary", help="a minister's latest published diary (calendar) + archive link")
    p_diary.add_argument("minister", help="minister slug or name, e.g. 'hon-simeon-brown'")
    p_diary.add_argument("--browser", action="store_true", help="use CloakBrowser to clear beehive bot protection")
    p_diary.add_argument("--json", action="store_true", help="emit JSON")
    p_diary.set_defaults(func=cmd_diary)

    p_art = sub.add_parser("articles", help="releases/speeches attributed to a minister")
    p_art.add_argument("minister", help="minister slug or name, e.g. 'hon-simeon-brown'")
    p_art.add_argument("--limit", type=_positive_int, default=20, help="max items (default 20)")
    p_art.add_argument("--type", choices=ARTICLE_TYPES, help="filter by content type")
    p_art.add_argument("--browser", action="store_true", help="use CloakBrowser to clear beehive bot protection")
    p_art.add_argument("--json", action="store_true", help="emit JSON")
    p_art.set_defaults(func=cmd_articles)

    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except ClearanceUnavailable as e:
        msg = str(e)
        code = msg.split(":", 1)[0]
        is_blocked = not isinstance(e, (BrowserSessionLimit, BrowserLaunchFailed))
        if getattr(args, "json", False):
            err_payload: dict[str, Any] = {
                "error": code,
                "message": msg,
                "recommendation": (
                    "Another CloakBrowser session holds the licence's only seat. Close it and "
                    "retry (a killed session frees its seat within about 4 minutes), or use "
                    "`latest` which needs no browser."
                    if isinstance(e, BrowserSessionLimit)
                    else "CloakBrowser is installed but could not start; check the CloakBrowser "
                    "install and licence, or use `latest` which needs no browser."
                    if isinstance(e, BrowserLaunchFailed)
                    else "Run once with --browser (requires CloakBrowser) to mint "
                    "beehive clearance cookies, or use `latest` which needs no browser."
                ),
            }
            if is_blocked:
                err_payload["blocked"] = True
            print(
                json.dumps(err_payload, indent=2, ensure_ascii=False, allow_nan=False),
                file=sys.stderr,
            )
        else:
            print(f"nz-ministers: {msg}", file=sys.stderr)
        if isinstance(e, BrowserSessionLimit):
            return CLOAKBROWSER_SESSION_LIMIT_EXIT
        if isinstance(e, BrowserLaunchFailed):
            return 1
        return 4
    except BlockedError as e:
        if getattr(args, "json", False):
            print(
                json.dumps(
                    {"error": "blocked", "blocked": True, "message": str(e)},
                    indent=2,
                    ensure_ascii=False,
                    allow_nan=False,
                ),
                file=sys.stderr,
            )
        else:
            print(f"nz-ministers: {e}", file=sys.stderr)
        return 4
    except InputError as e:
        if getattr(args, "json", False):
            print(json.dumps({"error": "invalid_input", "message": str(e)}, indent=2, ensure_ascii=False, allow_nan=False), file=sys.stderr)
        else:
            print(f"nz-ministers: {e}", file=sys.stderr)
        return 2
    except SchemaError as e:
        if getattr(args, "json", False):
            print(
                json.dumps(
                    {"error": "schema_failure", "message": str(e)},
                    indent=2,
                    ensure_ascii=False,
                    allow_nan=False,
                ),
                file=sys.stderr,
            )
        else:
            print(f"nz-ministers: {e}", file=sys.stderr)
        return 6
    except ApiError as e:
        if getattr(args, "json", False):
            print(
                json.dumps(
                    {"error": "upstream_error", "message": str(e)},
                    indent=2,
                    ensure_ascii=False,
                    allow_nan=False,
                ),
                file=sys.stderr,
            )
        else:
            print(f"nz-ministers: {e}", file=sys.stderr)
        return 5


if __name__ == "__main__":
    raise SystemExit(main())
