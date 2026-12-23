#!/usr/bin/env python3
"""Read-only CLI for selected New Zealand public library networks."""

from __future__ import annotations

import argparse
import datetime
import html as html_lib
import http.client
import json
import pathlib
import re
import sys
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from http.cookiejar import CookieJar

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "lib"))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import json_reply  # noqa: E402
import nzfetch  # noqa: E402
import nztime  # noqa: E402


USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/146.0.0.0 Safari/537.36"
)

DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]

NETWORKS = {
    "auckland": {
        "name": "Auckland Libraries",
        "aliases": ["akl", "auckland-libraries"],
        "backend": "Vega / Innovative Interfaces",
        "homepage": "https://www.aucklandlibraries.govt.nz/",
        "catalogue": "https://discover.aucklandlibraries.govt.nz/",
        "catalogue_search": True,
        "branch_hours": True,
        "availability": "Branch-level availability via Vega drawer endpoints for physical tabs",
        "notes": "56-branch Auckland Council Libraries network.",
    },
    "wellington": {
        "name": "Wellington City Libraries",
        "aliases": ["wcl", "wellington-city"],
        "backend": "Spydus",
        "homepage": "https://www.wcl.govt.nz/",
        "catalogue": "https://catalogue.wcl.govt.nz/",
        "catalogue_search": True,
        "branch_hours": True,
        "availability": "Branch/item availability via public Spydus XHLD tables for ids returned by search",
        "notes": "Branch hours and detail pages are served by wcl.govt.nz.",
    },
    "christchurch": {
        "name": "Christchurch City Libraries",
        "aliases": ["chch", "ccc"],
        "backend": "BiblioCommons",
        "homepage": "https://christchurchcitylibraries.com/",
        "catalogue": "https://christchurch.bibliocommons.com/",
        "catalogue_search": True,
        "branch_hours": True,
        "availability": "Branch-level copies, due dates and status from the public BiblioCommons JSON",
        "notes": "BiblioCommons catalogue and branch list, with holiday closures.",
    },
    "hamilton": {
        "name": "Hamilton City Libraries",
        "aliases": ["hcl"],
        "backend": "SirsiDynix Enterprise / Kotui",
        "homepage": "https://hamiltonlibraries.co.nz/",
        "catalogue": "https://ent.kotui.org.nz/client/en_AU/hamilton/",
        "catalogue_search": True,
        "branch_hours": False,
        "availability": "Sirsi Enterprise detail item fields when available; branch-hours page not wired",
        "profile": "hamilton",
        "notes": "Catalogue uses the Kotui Enterprise tenant.",
    },
    "dunedin": {
        "name": "Dunedin Public Libraries",
        "aliases": ["dpl"],
        "backend": "SirsiDynix Enterprise / Kotui",
        "homepage": "https://www.dunedinlibraries.govt.nz/",
        "catalogue": "https://ent.kotui.org.nz/client/en_AU/dunedin/",
        "catalogue_search": True,
        "branch_hours": False,
        "availability": "Sirsi Enterprise detail item fields when available; branch-hours page not wired",
        "profile": "dunedin",
        "notes": "Catalogue uses the Kotui Enterprise tenant.",
    },
    "tauranga": {
        "name": "Tauranga City Libraries",
        "aliases": ["tga", "tauranga-city"],
        "backend": "SirsiDynix Enterprise / Kotui",
        "homepage": "https://library.tauranga.govt.nz/",
        "catalogue": "https://ent.kotui.org.nz/client/en_AU/tauranga/",
        "catalogue_search": True,
        "branch_hours": False,
        "availability": "Sirsi Enterprise detail item fields when available; branch-hours page not wired",
        "profile": "tauranga",
        "notes": "Catalogue uses the Kotui Enterprise tenant.",
    },
}

# How each source answered when last tested from an overseas server and from New Zealand.
ACCESS_CHECKED = "2026-12-22"
KOTUI_BLOCKED = "The shared catalogue host (ent.kotui.org.nz) refuses this tool with a 'Checking your connection' page, in New Zealand and overseas. Open the catalogue link in a browser."
ACCESS = {
    "auckland": ("working", "Catalogue works. The branch and opening-hours page may refuse connections from outside New Zealand."),
    "wellington": ("restricted", "Works from New Zealand. The catalogue refuses some overseas networks."),
    "christchurch": ("working", "Catalogue, branch availability and opening hours work."),
    "hamilton": ("blocked", KOTUI_BLOCKED),
    "dunedin": ("blocked", KOTUI_BLOCKED),
    "tauranga": ("blocked", KOTUI_BLOCKED),
}
CATALOGUE_SEARCH_LINKS = {
    "auckland": "https://discover.aucklandlibraries.govt.nz/search?query={q}",
    "wellington": "https://catalogue.wcl.govt.nz/cgi-bin/spydus.exe/ENQ/OPAC/BIBENQ?ENTRY={q}&ENTRY_NAME=BS&ENTRY_TYPE=K",
    "christchurch": "https://christchurch.bibliocommons.com/v2/search?query={q}&searchType=smart",
    "hamilton": "https://ent.kotui.org.nz/client/en_AU/hamilton/search/results?qu={q}",
    "dunedin": "https://ent.kotui.org.nz/client/en_AU/dunedin/search/results?qu={q}",
    "tauranga": "https://ent.kotui.org.nz/client/en_AU/tauranga/search/results?qu={q}",
}

ALIASES = {}
for key, cfg in NETWORKS.items():
    ALIASES[key] = key
    for alias in cfg.get("aliases", []):
        ALIASES[alias] = key

AUCKLAND_DISCOVER = "https://discover.aucklandlibraries.govt.nz"
AUCKLAND_API = "https://ap.iiivega.com"
AUCKLAND_SITE = "https://www.aucklandlibraries.govt.nz/en/locations-and-services.html"
_AUCKLAND_CUSTOMER_DOMAIN = None

WCL_BASE = "https://www.wcl.govt.nz"
WCL_LOCATIONS = f"{WCL_BASE}/visit/locations/"
WCL_HOURS = f"{WCL_BASE}/visit/opening-hours/"
WCL_CATALOGUE = "https://catalogue.wcl.govt.nz"

BIBLIO_COMMONS = {
    "christchurch": "christchurch.bibliocommons.com",
}
# The JSON source the BiblioCommons pages load from. The pages themselves now sit behind a bot check.
BIBLIO_COMMONS_API = "https://gateway.bibliocommons.com/v2/libraries/"


EXIT_INVALID_INPUT = 2
EXIT_BLOCKED = 4
EXIT_UPSTREAM_UNAVAILABLE = 5
EXIT_SCHEMA_FAILURE = 6

MAX_RESPONSE_BYTES = 16 * 1024 * 1024
READ_CHUNK_BYTES = 64 * 1024

ALLOWED_HOSTS = frozenset(
    {
        "ap.iiivega.com",
        "catalogue.wcl.govt.nz",
        "christchurch.bibliocommons.com",
        "christchurchcitylibraries.com",
        "discover.aucklandlibraries.govt.nz",
        "ent.kotui.org.nz",
        "gateway.bibliocommons.com",
        "hamiltonlibraries.co.nz",
        "library.tauranga.govt.nz",
        "www.aucklandlibraries.govt.nz",
        "www.dunedinlibraries.govt.nz",
        "www.wcl.govt.nz",
    }
)


class SkillError(Exception):
    def __init__(self, message: str, *, code: int = EXIT_UPSTREAM_UNAVAILABLE):
        super().__init__(message)
        self.code = code


def classify_failure_code(codes: list[int]) -> int:
    if not codes:
        return EXIT_UPSTREAM_UNAVAILABLE
    unique = set(codes)
    if len(unique) == 1:
        return codes[0]
    if EXIT_UPSTREAM_UNAVAILABLE in unique:
        return EXIT_UPSTREAM_UNAVAILABLE
    if EXIT_BLOCKED in unique:
        return EXIT_BLOCKED
    if EXIT_SCHEMA_FAILURE in unique:
        return EXIT_SCHEMA_FAILURE
    return codes[0]


def _reject_nonfinite_json(token: str):
    raise ValueError(f"non-finite JSON constant: {token}")


def loads_strict_json(text: str, error_message: str):
    try:
        return json.loads(text, parse_constant=_reject_nonfinite_json)
    except (json.JSONDecodeError, ValueError) as exc:
        raise SkillError(error_message, code=EXIT_SCHEMA_FAILURE) from exc


def extract_balanced_element(text: str, open_tag_start: int, tag: str = "div") -> tuple[str, int] | None:
    """Return (inner_html, end_pos) for the balanced <tag> element starting at open_tag_start."""
    open_match = re.match(rf"<{re.escape(tag)}\b[^>]*>", text[open_tag_start:], re.I | re.S)
    if not open_match:
        return None
    if open_match.group(0).rstrip().endswith("/>"):
        return "", open_tag_start + open_match.end()
    content_start = open_tag_start + open_match.end()
    token_re = re.compile(rf"<(/?){re.escape(tag)}\b([^>]*)>", re.I | re.S)
    depth = 1
    for tok in token_re.finditer(text, content_start):
        if tok.group(1):
            depth -= 1
            if depth == 0:
                return text[content_start : tok.start()], tok.end()
        elif not tok.group(2).rstrip().endswith("/"):
            depth += 1
    return None


_OPEN_TAG_RE = re.compile(r"""<([a-zA-Z][a-zA-Z0-9]*)((?:[^>"']|"[^"]*"|'[^']*')*)>""", re.S)
_ATTR_RE = re.compile(r"""([^\s=/>"']+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'>]+)))?""", re.S)


def parse_tag_attrs(attr_text: str) -> dict[str, str]:
    """Parse the attribute section of an open tag. First occurrence of a name wins (HTML rule)."""
    attrs: dict[str, str] = {}
    for m in _ATTR_RE.finditer(attr_text):
        name = m.group(1).lower()
        if name in attrs:
            continue
        value = next((g for g in (m.group(2), m.group(3), m.group(4)) if g is not None), "")
        attrs[name] = html_lib.unescape(value)
    return attrs


def attr_tokens(attrs: dict[str, str], name: str) -> set[str]:
    """Whitespace-separated tokens of an attribute value (e.g. the class list)."""
    return set(attrs.get(name, "").split())


def iter_open_tags(text: str, tags: set[str] | None = None, pos: int = 0):
    """Yield (match, tag_name_lower, attrs) for each open tag in text from pos onwards."""
    for m in _OPEN_TAG_RE.finditer(text, pos):
        name = m.group(1).lower()
        if tags is not None and name not in tags:
            continue
        yield m, name, parse_tag_attrs(m.group(2))


def find_tag_with_classes(text: str, tags: set[str] | None, classes: set[str], pos: int = 0):
    """First open tag (from pos) whose class list contains every token in classes, exactly."""
    for m, name, attrs in iter_open_tags(text, tags, pos):
        if classes <= attr_tokens(attrs, "class"):
            return m, name, attrs
    return None


def element_text_after(text: str, open_match: re.Match, tag: str) -> str | None:
    """Raw inner HTML from an open tag up to the next matching close tag (non-nesting tags like h2)."""
    close = re.search(rf"</{re.escape(tag)}\s*>", text[open_match.end() :], re.I)
    if not close:
        return None
    return text[open_match.end() : open_match.end() + close.start()]


def validate_allowed_url(url: str) -> None:
    try:
        parsed = urllib.parse.urlparse(url)
        port = parsed.port
    except ValueError as exc:
        raise SkillError(f"invalid outbound URL: {url!r}", code=EXIT_UPSTREAM_UNAVAILABLE) from exc
    hostname = (parsed.hostname or "").lower().rstrip(".")
    default_port = 443 if parsed.scheme == "https" else 80 if parsed.scheme == "http" else None
    if (
        parsed.scheme not in {"http", "https"}
        or not hostname
        or hostname not in ALLOWED_HOSTS
        or parsed.username is not None
        or parsed.password is not None
        or port not in {None, default_port}
    ):
        raise SkillError(
            f"outbound URL host is not in the declared allowlist: {hostname or url!r}",
            code=EXIT_UPSTREAM_UNAVAILABLE,
        )


class _AllowlistRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        validate_allowed_url(newurl)
        old = urllib.parse.urlparse(req.full_url)
        new = urllib.parse.urlparse(newurl)
        if old.scheme.lower() == "https" and new.scheme.lower() == "http":
            raise SkillError("HTTPS redirect downgrade is not allowed", code=EXIT_UPSTREAM_UNAVAILABLE)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def read_bounded(response, max_bytes: int = MAX_RESPONSE_BYTES) -> bytes:
    chunks = []
    total = 0
    while True:
        chunk = response.read(min(READ_CHUNK_BYTES, max_bytes + 1 - total))
        if not chunk:
            return b"".join(chunks)
        chunks.append(chunk)
        total += len(chunk)
        if total > max_bytes:
            raise SkillError(
                f"response exceeded the {max_bytes}-byte size limit",
                code=EXIT_UPSTREAM_UNAVAILABLE,
            )


def die(message: str, code: int = 1) -> None:
    print(f"error: {message}", file=sys.stderr)
    raise SystemExit(code)


def clean_text(value) -> str:
    if value is None:
        return ""
    text = str(value)
    text = re.sub(r"(?i)<br\s*/?>", "\n", text)
    text = re.sub(r"(?is)<(script|style).*?</\1>", " ", text)
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    text = html_lib.unescape(text)
    text = text.replace("\xa0", " ")
    return re.sub(r"[ \t\r\f\v]+", " ", text).strip()


def clean_address(value) -> str:
    text = re.sub(r"(?i)<br\s*/?>", ", ", str(value or ""))
    text = clean_text(text)
    text = re.sub(r"\s*,\s*", ", ", text)
    text = re.sub(r"(,\s*)+", ", ", text)
    return text.strip(" ,")


def compact(value):
    if isinstance(value, str):
        return clean_text(value)
    if isinstance(value, list):
        return [compact(v) for v in value if compact(v)]
    return value


def request_text(
    url, *, headers=None, data=None, method=None, timeout=35, opener=None
) -> str:
    req_headers = {
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.5",
        "Accept-Language": "en-NZ,en;q=0.9",
    }
    if headers:
        req_headers.update(headers)
    if isinstance(data, (dict, list)):
        data = json.dumps(data, allow_nan=False).encode("utf-8")
        req_headers.setdefault("Content-Type", "application/json")
    if opener is not None:
        # A caller-supplied opener (e.g. the Sirsi cookie-jar processor) needs
        # urllib's request path; enforce host allowlist, bounded reads, and
        # classified HTTP/transport error codes explicitly.
        validate_allowed_url(url)
        req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
        try:
            with opener.open(req, timeout=timeout) as response:
                final_url = response.geturl() if hasattr(response, "geturl") else None
                if final_url:
                    validate_allowed_url(final_url)
                body = read_bounded(response, MAX_RESPONSE_BYTES)
                charset = (
                    response.headers.get_content_charset()
                    if response.headers is not None and hasattr(response.headers, "get_content_charset")
                    else None
                ) or "utf-8"
                return body.decode(charset, "replace")
        except SkillError:
            raise
        except urllib.error.HTTPError as exc:
            try:
                body = exc.read(800).decode("utf-8", "replace")
            except (OSError, http.client.HTTPException):  # the server stopped partway through its error page
                body = "no readable reply"
            code = EXIT_BLOCKED if exc.code in (403, 406, 429, 451) else EXIT_UPSTREAM_UNAVAILABLE
            raise SkillError(
                f"{url} returned HTTP {exc.code}: {clean_text(body)[:240]}",
                code=code,
            ) from exc
        except (urllib.error.URLError, TimeoutError, OSError, http.client.HTTPException) as exc:
            reason = getattr(exc, "reason", exc)
            raise SkillError(f"{url} failed: {reason}", code=EXIT_UPSTREAM_UNAVAILABLE) from exc
    accept = req_headers.pop("Accept")
    # Let nzfetch own the User-Agent (its own browser UA + matching Client-Hints);
    # the opener cookie-jar path above keeps USER_AGENT for its urllib request.
    req_headers.pop("User-Agent", None)
    try:
        return nzfetch.fetch_text(
            url,
            headers=req_headers,
            accept=accept,
            data=data,
            method=method,
            timeout=timeout,
            allowed_hosts=ALLOWED_HOSTS,
            max_bytes=MAX_RESPONSE_BYTES,
        )
    except nzfetch.Blocked as exc:
        raise SkillError(f"{url} failed: network error ({exc})", code=EXIT_BLOCKED) from exc
    except nzfetch.InvalidCompressedBody as exc:  # includes an empty body labelled gzip
        raise SkillError(f"{url} sent an unreadable reply: {exc}", code=EXIT_SCHEMA_FAILURE) from exc
    except nzfetch.FetchError as exc:
        raise SkillError(f"{url} failed: {exc}", code=EXIT_UPSTREAM_UNAVAILABLE) from exc


def request_json(url, *, headers=None, data=None, method=None, timeout=35, opener=None):
    text = request_text(
        url,
        headers=headers,
        data=data,
        method=method,
        timeout=timeout,
        opener=opener,
    )
    try:
        return loads_strict_json(text, f"{url} did not return JSON")
    except SkillError as exc:
        if json_reply.is_wall(text):
            raise SkillError(f"{url} failed: network error (answered with a block or bot-check page)", code=EXIT_BLOCKED) from exc
        raise


def unreadable_page(url: str, text: str, wanted: str) -> SkillError:
    """The error for a page that arrived without what was asked for. An empty or maintenance page must not read as "none"."""
    if json_reply.is_wall(text):
        return SkillError(f"{url} failed: network error (answered with a block or bot-check page)", code=EXIT_BLOCKED)
    return SkillError(f"{url} answered with a page that has no {wanted}; it may be down for maintenance or have changed", code=EXIT_SCHEMA_FAILURE)


def emit(payload, json_flag: bool, printer) -> None:
    if json_flag:
        print(json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False))
    else:
        printer(payload)


def resolve_network(value: str | None) -> str | None:
    if not value:
        return None
    key = value.strip().lower()
    if key in ALIASES:
        return ALIASES[key]
    die(f"unknown network {value!r}; run networks to list supported networks")


def split_scoped_id(value: str, network: str | None):
    if ":" in value:
        first, rest = value.split(":", 1)
        if first.lower() in ALIASES:
            return resolve_network(first), rest
    if network:
        return resolve_network(network), value
    die("book ids are network-scoped; pass --network or use an id returned by search, e.g. auckland:<id>")


def scoped_id(network: str, raw_id: str) -> str:
    return f"{network}:{raw_id}"


def first(value, default=""):
    if isinstance(value, list):
        return value[0] if value else default
    return value if value is not None else default


def print_networks(payload) -> None:
    for item in payload["networks"]:
        print(f"{item['key']:13} {item['name']} ({item['backend']})")
        print(f"  catalogue: {'yes' if item['catalogue_search'] else 'no'} | branches/hours: {'yes' if item['branch_hours'] else 'no'}")
        print(f"  access ({item['access_checked']}): {item['access'].upper()} - {item['access_detail']}")
        print(f"  catalogue URL: {item['catalogue']}")


def cmd_networks(args) -> None:
    payload = {
        "networks": [
            {
                "key": key,
                "name": cfg["name"],
                "backend": cfg["backend"],
                "homepage": cfg["homepage"],
                "catalogue": cfg["catalogue"],
                "catalogue_search": cfg["catalogue_search"],
                "branch_hours": cfg["branch_hours"],
                "availability": cfg["availability"],
                "notes": cfg["notes"],
                "access": ACCESS[key][0],
                "access_detail": ACCESS[key][1],
                "access_checked": ACCESS_CHECKED,
            }
            for key, cfg in NETWORKS.items()
        ]
    }
    emit(payload, args.json, print_networks)


def auckland_customer_domain() -> str:
    global _AUCKLAND_CUSTOMER_DOMAIN
    if _AUCKLAND_CUSTOMER_DOMAIN:
        return _AUCKLAND_CUSTOMER_DOMAIN
    try:
        code = request_text(f"{AUCKLAND_DISCOVER}/lookup", headers={"Accept": "text/plain,*/*"}).strip()
        if re.match(r"^[a-z0-9-]+$", code):
            _AUCKLAND_CUSTOMER_DOMAIN = f"{code}.ap.iiivega.com"
            return _AUCKLAND_CUSTOMER_DOMAIN
    except SkillError:
        pass
    _AUCKLAND_CUSTOMER_DOMAIN = "elgar.ap.iiivega.com"
    return _AUCKLAND_CUSTOMER_DOMAIN


def auckland_headers(version="2", json_content=False):
    headers = {
        "Accept": "application/json, text/plain, */*",
        "api-version": version,
        "Origin": AUCKLAND_DISCOVER,
        "Referer": f"{AUCKLAND_DISCOVER}/",
        "iii-customer-domain": auckland_customer_domain(),
        "iii-host-domain": "discover.aucklandlibraries.govt.nz",
    }
    if json_content:
        headers["Content-Type"] = "application/json"
    return headers


def normalize_auckland_format_group(fg, network="auckland"):
    tabs = []
    for tab in fg.get("materialTabs") or []:
        availability = tab.get("availability") or {}
        status = availability.get("status") or {}
        tabs.append(
            {
                "name": tab.get("name"),
                "type": tab.get("type"),
                "status": status.get("general") or status.get("electronicLocator"),
                "item_count": tab.get("itemCount"),
                "location_count": tab.get("locationsTotalResults"),
                "record_ids": tab.get("recordIds") or [],
            }
        )
    identifiers = fg.get("identifiers") or {}
    isbn = identifiers.get("isbn") or first((fg.get("identifiedBy") or {}).get("isbn") or [])
    return {
        "network": network,
        "network_name": NETWORKS[network]["name"],
        "id": scoped_id(network, fg.get("id", "")),
        "raw_id": fg.get("id"),
        "title": fg.get("title"),
        "author": (fg.get("primaryAgent") or {}).get("label"),
        "year": fg.get("publicationDate"),
        "format": ", ".join([t["name"] for t in tabs if t.get("name")]),
        "isbn": isbn,
        "availability": "; ".join(
            [
                f"{t['name']}: {t.get('status') or 'unknown'}"
                + (f" ({t['item_count']} items)" if t.get("item_count") is not None else "")
                for t in tabs
                if t.get("name")
            ]
        ),
        "tabs": tabs,
        "url": f"{AUCKLAND_DISCOVER}/search?query={urllib.parse.quote(fg.get('title') or '')}",
        "source": "Vega search API",
    }


def auckland_search(query: str, limit: int):
    payload = {
        "searchText": query,
        "searchType": "everything",
        "pageNum": 0,
        "pageSize": limit,
        "resourceType": "FormatGroup",
    }
    data = request_json(
        f"{AUCKLAND_API}/api/search-result/search/format-groups",
        headers=auckland_headers("2", json_content=True),
        data=payload,
        method="POST",
    )
    found, total = (data.get("data"), data.get("totalResults")) if isinstance(data, dict) else (None, None)
    if not isinstance(found, list) or type(total) is not int or bool(total) != bool(found):
        raise SkillError("Auckland Vega search returned unexpected JSON shape", code=EXIT_SCHEMA_FAILURE)
    return {
        "network": "auckland",
        "total_results": total,
        "results": [normalize_auckland_format_group(fg) for fg in found[:limit]],
    }


def auckland_book(raw_id: str):
    fg = request_json(
        f"{AUCKLAND_API}/api/search-result/search/format-groups/{urllib.parse.quote(raw_id)}",
        headers=auckland_headers("2"),
    )
    if not isinstance(fg, dict):
        raise SkillError("Auckland Vega detail returned unexpected JSON shape", code=EXIT_SCHEMA_FAILURE)
    item = normalize_auckland_format_group(fg)
    editions = []
    for tab in fg.get("materialTabs") or []:
        for edition in tab.get("editions") or []:
            editions.append(
                {
                    "tab": tab.get("name"),
                    "edition_id": edition.get("id"),
                    "record_id": edition.get("recordId"),
                    "publisher": edition.get("publisher"),
                    "physical_description": edition.get("physicalDescription"),
                    "call_number": edition.get("callNumber"),
                    "availability_status": edition.get("availabilityStatus"),
                }
            )
    item["editions"] = editions
    return item


def auckland_availability(raw_id: str):
    book = auckland_book(raw_id)
    locations = []
    errors = []
    for tab in book.get("tabs", []):
        if tab.get("type") != "physical":
            continue
        tab_name = tab.get("name")
        if not tab_name:
            continue
        url = (
            f"{AUCKLAND_API}/api/search-result/drawer/format-groups/"
            f"{urllib.parse.quote(raw_id)}/locations?tab={urllib.parse.quote(tab_name)}"
        )
        try:
            data = request_json(url, headers=auckland_headers("1"))
            if not isinstance(data, dict):
                raise SkillError(f"{url} returned unexpected JSON shape", code=EXIT_SCHEMA_FAILURE)
        except SkillError as exc:
            errors.append({"tab": tab_name, "error": str(exc)})
            continue
        for status_key in ("available", "unavailable"):
            for loc in data.get(status_key) or []:
                locations.append(
                    {
                        "tab": tab_name,
                        "status": "available" if status_key == "available" else "unavailable",
                        "branch_code": loc.get("code"),
                        "branch": loc.get("label"),
                        "item_location": loc.get("itemLocationLabel"),
                        "item_location_code": loc.get("itemLocationCode"),
                        "call_number": loc.get("callNumber"),
                    }
                )
    return {
        "network": "auckland",
        "id": scoped_id("auckland", raw_id),
        "title": book.get("title"),
        "author": book.get("author"),
        "summary": book.get("availability"),
        "locations": locations,
        "errors": errors,
        "source": "Vega drawer locations endpoint",
    }


def parse_auckland_branches():
    text = request_text(AUCKLAND_SITE)
    matches = list(re.finditer(r"<h3[^>]*>(.*?)</h3>", text, re.I | re.S))
    branches = []
    seen = set()
    for index, match in enumerate(matches):
        name = clean_text(match.group(1))
        if "library" not in name.lower():
            continue
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        boundary_match = re.search(
            r"<(?:h[12]|footer)\b|</(?:main|article|section)>",
            text[match.end() : end],
            re.I,
        )
        if boundary_match:
            end = match.end() + boundary_match.start()
        block = text[match.end() : end]
        hours = {}
        for item in re.findall(r"<li[^>]*>(.*?)</li>", block, re.I | re.S):
            line = clean_text(item)
            day_match = re.match(r"^(Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)\s+(.+)$", line, re.I)
            if day_match:
                day = day_match.group(1).capitalize()
                hours[day] = day_match.group(2)
        paragraphs = [clean_address(p) for p in re.findall(r"<p[^>]*>(.*?)</p>", block, re.I | re.S)]
        useful = [p for p in paragraphs if p and "more information" not in p.lower() and p != "\xa0"]
        bad_address = re.compile(r"council services available|go to timetable|read more|visits to .*cancelled|^note:", re.I)
        address_candidates = [
            p
            for p in useful
            if not bad_address.search(p)
            and re.search(r"\d| road\b| rd\b| street\b| st\b| avenue\b| ave\b| drive\b| mall\b| square\b| terrace\b| centre\b| reserve\b| civic\b| cnr\b", p, re.I)
        ]
        address = address_candidates[-1] if address_candidates else next((p for p in reversed(useful) if not bad_address.search(p)), "")
        alternate_name = next((p for p in useful if p != address and not bad_address.search(p) and len(p) < 90), "")
        dedupe_key = (name.lower(), address.lower())
        if dedupe_key in seen:
            continue
        seen.add(dedupe_key)
        link_match = re.search(r'<a[^>]+href="([^"]+)"[^>]*>[^<]*More information', block, re.I | re.S)
        branches.append(
            {
                "network": "auckland",
                "name": name,
                "alternate_name": alternate_name,
                "address": address,
                "hours": hours,
                "url": html_lib.unescape(link_match.group(1)) if link_match else AUCKLAND_SITE,
                "source": AUCKLAND_SITE,
            }
        )
    if not branches:
        raise unreadable_page(AUCKLAND_SITE, text, "library branches")
    return branches


def bibliocommons_json(network: str, path: str) -> dict:
    url = f"{BIBLIO_COMMONS_API}{network}/{path}"
    payload = request_json(url, headers={"Accept": "application/json"})
    if not isinstance(payload, dict) or not isinstance(payload.get("entities"), dict):
        raise SkillError(f"{url} returned an unexpected BiblioCommons JSON shape", code=EXIT_SCHEMA_FAILURE)
    return payload


def normalize_bibliocommons_bib(network: str, bib_id: str, bib):
    brief = bib.get("briefInfo") or {}
    availability = bib.get("availability") or {}
    authors = brief.get("authors") or []
    if isinstance(authors, list):
        author = ", ".join([clean_text(a) for a in authors if a])
    else:
        author = clean_text(authors)
    status = availability.get("status")
    copies = []
    if availability.get("availableCopies") is not None:
        copies.append(f"{availability.get('availableCopies')} available")
    if availability.get("totalCopies") is not None:
        copies.append(f"{availability.get('totalCopies')} total")
    return {
        "network": network,
        "network_name": NETWORKS[network]["name"],
        "id": scoped_id(network, bib_id),
        "raw_id": bib_id,
        "title": brief.get("title"),
        "subtitle": brief.get("subtitle"),
        "author": author,
        "year": brief.get("publicationDate"),
        "format": brief.get("format"),
        "isbn": first(brief.get("isbns") or []),
        "publisher": brief.get("publisher"),
        "description": clean_text(brief.get("description")),
        "call_number": brief.get("callNumber"),
        "availability": " - ".join([p for p in [status, ", ".join(copies)] if p]),
        "availability_detail": availability,
        "url": f"https://{BIBLIO_COMMONS[network]}/v2/record/{bib_id}",
        "source": "BiblioCommons public catalogue JSON",
    }


def bibliocommons_search(network: str, query: str, limit: int):
    payload = bibliocommons_json(network, f"bibs/search?query={urllib.parse.quote(query)}&searchType=smart&locale=en-NZ")
    search = payload.get("catalogSearch")
    results = search.get("results") if isinstance(search, dict) else None
    count = (search.get("pagination") or {}).get("count") if isinstance(search, dict) else None
    bibs = payload["entities"].get("bibs")
    if not isinstance(results, list) or not isinstance(count, int) or not isinstance(bibs, dict) or (count and not results):
        raise SkillError(f"{NETWORKS[network]['name']} search returned an unexpected JSON shape", code=EXIT_SCHEMA_FAILURE)
    items = []
    for result in results[:limit]:
        candidate_ids = [result.get("representative")] + (result.get("manifestations") or [])
        bib_id = next((c for c in candidate_ids if c in bibs), None)
        if bib_id is None:
            raise SkillError(f"{NETWORKS[network]['name']} search listed a title without its details", code=EXIT_SCHEMA_FAILURE)
        items.append(normalize_bibliocommons_bib(network, bib_id, bibs[bib_id]))
    return {"network": network, "total_results": count, "results": items}


def bibliocommons_book(network: str, raw_id: str):
    bibs = bibliocommons_json(network, f"bibs?metadataIds={urllib.parse.quote(raw_id)}&locale=en-NZ")["entities"].get("bibs")
    if not isinstance(bibs, dict):
        raise SkillError(f"{NETWORKS[network]['name']} returned an unexpected JSON shape", code=EXIT_SCHEMA_FAILURE)
    if raw_id not in bibs:
        raise SkillError(f"{NETWORKS[network]['name']} has no record {raw_id}", code=EXIT_INVALID_INPUT)
    return normalize_bibliocommons_bib(network, raw_id, bibs[raw_id])


def bibliocommons_availability(network: str, raw_id: str):
    book = bibliocommons_book(network, raw_id)
    entities = bibliocommons_json(network, f"bibs/{urllib.parse.quote(raw_id)}/availability?locale=en-NZ")["entities"]
    availability = (entities.get("availabilities") or {}).get(raw_id)
    items = entities.get("bibItems")
    if not isinstance(availability, dict) or not isinstance(items, dict):
        raise SkillError(f"{NETWORKS[network]['name']} returned an unexpected availability shape", code=EXIT_SCHEMA_FAILURE)
    if not items and (availability.get("totalCopies") or availability.get("availableCopies")):
        raise SkillError(f"{NETWORKS[network]['name']} counted copies but listed none of them", code=EXIT_SCHEMA_FAILURE)
    digital = availability.get("bibType") == "DIGITAL"
    on_loan = digital and availability.get("statusType") != "AVAILABLE"
    locations = [
        {
            "branch": (item.get("branch") or {}).get("name") or item.get("branchName"),
            "collection": item.get("collection"),
            "call_number": item.get("callNumber"),
            "status": (item.get("availability") or {}).get("libraryStatus") or (item.get("availability") or {}).get("status"),
            "available": status_type == "AVAILABLE" if (status_type := (item.get("availability") or {}).get("statusType")) else None,
            "library_use_only": (item.get("availability") or {}).get("libraryUseOnly"),
            "due_date": item.get("dueDate"),
        }
        for item in items.values()
    ]
    note = None
    if on_loan and any(item["available"] for item in locations):
        # The item is only the catalogue's link to the e-book. It says "available" even when every loan is out.
        for item in locations:
            if item["available"]:
                item.update(status=availability.get("status"), available=False)
        note = "This is a digital title. The catalogue lists its link as available, but the loan count says no copy is free now, so it is shown as not available"
    elif any(item["library_use_only"] for item in locations):
        note = "Copies marked library_use_only can be used in the library but not borrowed. available_copies can include them"
    return {
        "network": network,
        "id": scoped_id(network, raw_id),
        "title": book.get("title"),
        "author": book.get("author"),
        "status": availability.get("status"),
        "status_type": availability.get("statusType"),
        "available_copies": availability.get("availableCopies"),
        "total_copies": availability.get("totalCopies"),
        "held_copies": availability.get("heldCopies"),
        "on_order_copies": availability.get("onOrderCopies"),
        "single_branch": availability.get("singleBranch"),
        "locations": sorted(locations, key=lambda item: (not item["available"], item["branch"] or "")),
        "note": note,
        "source": "BiblioCommons public catalogue JSON",
    }


def bibliocommons_clock(value) -> str:
    match = re.fullmatch(r"T(\d{2}):(\d{2})", str(value or ""))
    if not match:
        raise SkillError(f"BiblioCommons opening time has an unexpected format: {value!r}", code=EXIT_SCHEMA_FAILURE)
    hour, minute = int(match.group(1)), match.group(2)
    return f"{(hour + 11) % 12 + 1}:{minute}{'am' if hour < 12 else 'pm'}"


def bibliocommons_hours(location: dict) -> dict[str, str]:
    days = location.get("sortedHours")
    if not isinstance(days, list):
        raise SkillError("BiblioCommons no longer lists opening hours by day", code=EXIT_SCHEMA_FAILURE)
    hours = {}
    for day in days:
        if "hours" not in day:
            raise SkillError("BiblioCommons lists a day without its opening hours", code=EXIT_SCHEMA_FAILURE)
        spans = day["hours"] or []  # the source gives null for a closed day
        text = ", ".join(f"{bibliocommons_clock(span.get('openTime'))} - {bibliocommons_clock(span.get('closeTime'))}" for span in spans)
        hours[str(day.get("day")).capitalize()] = text or "Closed"
    return hours


def parse_christchurch_branches(today: datetime.date | None = None):
    today = (today or datetime.datetime.now(nztime.NZ).date()).isoformat()
    payload = bibliocommons_json("christchurch", "locations?limit=100&locale=en-NZ")
    listing = payload.get("locations") if isinstance(payload.get("locations"), dict) else {}
    entities = payload["entities"]
    locations = entities.get("locations")
    ids = listing.get("results")
    if not isinstance(ids, list) or not ids or not isinstance(locations, dict) or len(ids) != (listing.get("pagination") or {}).get("count"):
        raise SkillError("Christchurch branch list is missing or incomplete", code=EXIT_SCHEMA_FAILURE)
    facility_types = entities.get("facilityTypes") or {}
    special = entities.get("specialHours") or {}
    branches = []
    for location_id in ids:
        location = locations.get(location_id)
        if not isinstance(location, dict) or not location.get("name"):
            raise SkillError(f"Christchurch branch {location_id} has no details", code=EXIT_SCHEMA_FAILURE)
        if location.get("isHidden"):
            continue
        address = location.get("address") or {}
        contacts = {c.get("contactType"): c.get("value") for c in location.get("branchContacts") or []}
        street = " ".join(p for p in (address.get("number"), address.get("street")) if p)
        declared = [special.get(i) or {} for i in location.get("specialHoursIds") or []]
        unread = sum(not (entry.get("startDate") and entry.get("endDate")) for entry in declared)
        exceptions = [
            {
                "name": clean_text(entry.get("name")),
                "from": entry.get("startDate"),
                "to": entry.get("endDate"),
                "opens": entry.get("openTime") and bibliocommons_clock(entry["openTime"]),
                "closes": entry.get("closeTime") and bibliocommons_clock(entry["closeTime"]),
            }
            for entry in declared
            if entry.get("startDate") and str(entry.get("endDate") or "") >= today
        ]
        branches.append(
            {
                "network": "christchurch",
                "name": clean_text(location["name"]),
                "address": ", ".join(p for p in (street, address.get("city"), address.get("zip")) if p),
                "hours": bibliocommons_hours(location),
                "special_hours": sorted(exceptions, key=lambda e: e["from"]),
                "special_hours_complete": not unread,
                **({"hours_warning": f"The library lists {unread} more change(s) to these hours, such as holidays, without saying when. Check its website before going"} if unread else {}),
                "status": clean_text(location.get("hoursNote")),
                "phone": contacts.get("phone") or "",
                "email": contacts.get("email") or "",
                "facilities": [
                    facility_types[f["typeId"]]["label"]
                    for f in location.get("facilities") or []
                    if f.get("typeId") in facility_types and not facility_types[f["typeId"]].get("isHidden")
                ],
                "url": location.get("webUrl") or "",
                "source": "https://christchurch.bibliocommons.com/locations/",
            }
        )
    return branches


def wcl_headers():
    return {
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-NZ,en;q=0.9",
    }


def parse_wellington_hours():
    text = request_text(WCL_HOURS, headers=wcl_headers())
    rows = re.findall(r"<tr[^>]*>(.*?)</tr>", text, re.I | re.S)
    hours_by_name = {}
    for row in rows:
        cells = [clean_text(c) for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row, re.I | re.S)]
        if len(cells) < 8 or cells[0].lower() == "location":
            continue
        hours_by_name[cells[0]] = dict(zip(DAYS, cells[1:8]))
    if not hours_by_name:
        raise unreadable_page(WCL_HOURS, text, "opening-hours table")
    return hours_by_name


def _wellington_tile_title(block: str) -> str | None:
    found = find_tag_with_classes(block, {"h2"}, {"tile__title"})
    if not found:
        return None
    return element_text_after(block, found[0], "h2")


def extract_wellington_tiles(text: str) -> list[tuple[str, str]]:
    tiles: list[tuple[str, str]] = []
    container_tags = {"div", "li", "article", "section"}
    pos = 0
    found_tile_containers = False
    while True:
        found = find_tag_with_classes(text, container_tags, {"tile"}, pos)
        if not found:
            break
        match, tag_name, _ = found
        extracted = extract_balanced_element(text, match.start(), tag_name)
        if extracted is None:
            pos = match.end()
            continue
        block, end_pos = extracted
        pos = end_pos
        link = find_tag_with_classes(block, {"a"}, {"tile__link"})
        title = _wellington_tile_title(block)
        if link or title is not None:
            found_tile_containers = True
        if link and title is not None:
            href = link[2].get("href")
            if href:
                tiles.append((href, title))
    if found_tile_containers:
        return tiles
    pos = 0
    while True:
        found = find_tag_with_classes(text, {"a"}, {"tile__link"}, pos)
        if not found:
            break
        match, _, attrs = found
        extracted = extract_balanced_element(text, match.start(), "a")
        if extracted is None:
            pos = match.end()
            continue
        block, end_pos = extracted
        pos = end_pos
        title = _wellington_tile_title(block)
        if title is not None:
            href = attrs.get("href")
            if href:
                tiles.append((href, title))
    return tiles


def parse_wellington_branches():
    text = request_text(WCL_LOCATIONS, headers=wcl_headers())
    tiles = extract_wellington_tiles(text)
    if not tiles:
        raise unreadable_page(WCL_LOCATIONS, text, "library branches")
    hours_by_name = parse_wellington_hours()
    branches = []
    for href, title in tiles:
        name = clean_text(title)
        url = urllib.parse.urljoin(WCL_BASE, html_lib.unescape(href))
        hours = match_wellington_hours(name, hours_by_name)
        branches.append(
            {
                "network": "wellington",
                "name": name,
                "address": "",
                "hours": hours,
                "url": url,
                "source": WCL_LOCATIONS,
            }
        )
    return [enrich_wellington_branch(branch) for branch in branches]


def wcl_name_key(name: str) -> str:
    key = name.lower()
    key = re.sub(r"\blibrary\b|\bcentral\b", "", key)
    key = re.sub(r"[^a-z0-9]+", " ", key)
    return key.strip()


def wcl_name_keys(name: str):
    keys = [wcl_name_key(name)]
    keys.extend(wcl_name_key(part) for part in name.split("|"))
    return [key for key in keys if key]


def match_wellington_hours(name, hours_by_name):
    keys = wcl_name_keys(name)
    for hours_name, hours in hours_by_name.items():
        hour_keys = wcl_name_keys(hours_name)
        for key in keys:
            for hkey in hour_keys:
                if key == hkey or key in hkey or hkey in key:
                    return hours
    return {}


def enrich_wellington_branch(branch):
    try:
        text = request_text(branch["url"], headers=wcl_headers())
    except SkillError:
        return branch
    heading_end = None
    for span, _, attrs in iter_open_tags(text, {"span"}):
        if "bilingual-h2__text--en" not in attr_tokens(attrs, "class"):
            continue
        label = re.match(r"\s*Address\s*</span\s*>", text[span.end() :], re.I)
        if label:
            heading_end = span.end() + label.end()
            break
    if heading_end is not None:
        after_heading = text[heading_end:]
        section_end_match = re.search(r"<h[12]\b|</(?:section|article|main)>", after_heading, re.I)
        section_slice = after_heading[: section_end_match.start()] if section_end_match else after_heading
        rich = find_tag_with_classes(section_slice, {"div"}, {"rich-text"})
        if rich:
            rich_start = heading_end + rich[0].start()
            extracted = extract_balanced_element(text, rich_start, "div")
            if extracted is not None:
                paragraphs = [p for p in re.findall(r"<p[^>]*>(.*?)</p>", extracted[0], re.I | re.S)]
                addr = next((clean_address(p) for p in paragraphs if "google maps" not in clean_text(p).lower()), "")
                branch["address"] = addr
    phone_match = re.search(r'href=["\']?tel:([^"\'>\s]+)["\']?[^>]*>\s*Phone\s*([^<]+)', text, re.I)
    email_match = re.search(r'href=["\']?mailto:([^"\'>\s]+)["\']?[^>]*>\s*Email\s*([^<]+)', text, re.I)
    if phone_match:
        branch["phone"] = clean_text(phone_match.group(2))
    if email_match:
        branch["email"] = clean_text(email_match.group(2))
    return branch


def wellington_search(query: str, limit: int):
    params = urllib.parse.urlencode(
        {
            "ENTRY": query,
            "ENTRY_NAME": "BS",
            "ENTRY_TYPE": "K",
            "SORTS": "SQL_REL_BIB",
            "GQ": query,
            "NRECS": str(max(limit, 10)),
        }
    )
    url = f"{WCL_CATALOGUE}/cgi-bin/spydus.exe/ENQ/OPAC/BIBENQ?{params}"
    text = request_text(url, headers=wcl_headers())
    blocks = re.findall(r'(<fieldset class="card card-list".*?</fieldset>)', text, re.I | re.S)
    results = []
    for block in blocks:
        link = re.search(r'href="([^"]*/FULL/OPAC/BIBENQ/(\d+)/(\d+),(\d+)[^"]*)"', block, re.I)
        if not link:
            continue
        set_id, record_id = link.group(2), link.group(3)
        title_match = re.search(r'<h3[^>]*>.*?<a[^>]*>.*?<span[^>]*>(.*?)</span>', block, re.I | re.S)
        title = clean_text(title_match.group(1)) if title_match else ""
        summary_match = re.search(r'<div class="card-text summary"[^>]*>(.*?)</div>', block, re.I | re.S)
        recdetails_match = re.search(r'<div class="card-text recdetails"[^>]*>(.*?)</div>', block, re.I | re.S)
        detail_lines = []
        if recdetails_match:
            detail_lines = [
                re.sub(r"\s+([,.;:])", r"\1", clean_text(line))
                for line in re.split(r'<span class="d-block"[^>]*>', recdetails_match.group(1), flags=re.I)[1:]
            ]
        author = detail_lines[0] if detail_lines else ""
        year = next((line for line in reversed(detail_lines) if re.fullmatch(r"(?:19|20)\d{2}", line)), "")
        format_match = re.search(r'class="[^"]*recfrmt-icon[^"]*"[^>]+title="([^"]+)"', block, re.I)
        results.append(
            {
                "network": "wellington",
                "network_name": NETWORKS["wellington"]["name"],
                "id": scoped_id("wellington", f"{set_id}:{record_id}"),
                "raw_id": f"{set_id}:{record_id}",
                "title": title,
                "author": author,
                "year": year,
                "format": clean_text(format_match.group(1)) if format_match else "",
                "isbn": "",
                "availability": "Use availability with this search-scoped id",
                "summary": clean_text(summary_match.group(1)) if summary_match else "",
                "url": urllib.parse.urljoin(WCL_CATALOGUE, html_lib.unescape(link.group(1))),
                "source": "Spydus BIBENQ HTML",
            }
        )
        if len(results) >= limit:
            break
    total = re.search(r'<main\b[^>]*\bdata-settotal="(\d+)"', text)
    if not results:
        if "please enter something in the search form" in text.lower():
            raise SkillError("the Wellington catalogue found nothing to search for in that text", code=EXIT_INVALID_INPUT)
        if (total and int(total.group(1))) or not re.search(r"did not find any records", text, re.I):
            raise unreadable_page(url, text, "search results")
    return {"network": "wellington", "total_results": int(total.group(1)) if total else None if results else 0, "results": results}


def parse_spydus_id(raw_id: str):
    parts = raw_id.split(":")
    if len(parts) != 2 or not all(p.isdigit() for p in parts):
        raise SkillError(
            "Wellington ids are search-scoped as <set-id>:<record-id>; use an id returned by search",
            code=EXIT_INVALID_INPUT,
        )
    return parts[0], parts[1]


def check_wellington_session(text: str) -> None:
    if "session must be logged in" in text.lower():
        raise SkillError("the Wellington catalogue no longer knows this id; run search again for a fresh one", code=EXIT_INVALID_INPUT)


def wellington_record_json(script: str):
    """One JSON-LD block, or None. Many real records have a stray trailing comma, which is safe to drop."""
    for text in (script.strip(), re.sub(r",(\s*[}\]])", r"\1", script.strip())):
        try:
            return json.loads(text, parse_constant=_reject_nonfinite_json)
        except ValueError:
            continue
    return None


class _Links(HTMLParser):
    """The addresses real links on a page point to. Comments and scripts hold no links."""

    def __init__(self, base: str, text: str):
        super().__init__()
        self.base, self.found = base, set()
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        href = dict(attrs).get("href")
        if tag == "a" and href:
            try:
                self.found.add(urllib.parse.urljoin(self.base, href).partition("?")[0])
            except ValueError:  # not an address
                pass


def wellington_book(raw_id: str):
    set_id, record_id = parse_spydus_id(raw_id)
    url = f"{WCL_CATALOGUE}/cgi-bin/spydus.exe/FULL/OPAC/BIBENQ/{set_id}/{record_id},1"
    text = request_text(url, headers=wcl_headers())
    data = {}
    scripts = re.findall(r'<script[^>]+type="application/ld\+json"[^>]*>(.*?)</script>', text, re.I | re.S)
    for script in scripts:
        parsed = wellington_record_json(script)
        # A record can be a Book, a Movie or a list such as ["Product", "MusicAlbum"]; site-wide blocks are not records.
        kinds = parsed.get("@type") if isinstance(parsed, dict) else None
        kinds = {str(kind).lower() for kind in (kinds if isinstance(kinds, list) else [kinds])}
        if isinstance(parsed, dict) and clean_text(parsed.get("name")) and not kinds & {"organization", "library", "website", "webpage", "breadcrumblist"}:
            data = parsed
            break
    # Every real record page links to its own copies. Without that link the page is about something else,
    # even if its details can be read. (The details of many real records are broken JSON.)
    if f"{WCL_CATALOGUE}/cgi-bin/spydus.exe/XHLD/OPAC/BIBENQ/{set_id}/{record_id}" not in _Links(url, text).found:
        check_wellington_session(text)
        raise unreadable_page(url, text, "catalogue record")
    title = clean_text(data.get("name") or data.get("title") or "")
    if not title:
        title_match = re.search(r"<title>(.*?)</title>", text, re.I | re.S)
        title = clean_text(title_match.group(1)).removesuffix("| WCL Catalogue").strip() if title_match else ""
    author = data.get("author")
    if isinstance(author, dict):
        author = author.get("name")
    elif isinstance(author, list):
        author = ", ".join([a.get("name") if isinstance(a, dict) else str(a) for a in author])
    return {
        "network": "wellington",
        "network_name": NETWORKS["wellington"]["name"],
        "id": scoped_id("wellington", raw_id),
        "raw_id": raw_id,
        "title": title,
        "author": clean_text(author),
        "year": clean_text(data.get("datePublished")),
        "publisher": clean_text(data.get("publisher")),
        "isbn": data.get("isbn"),
        "description": clean_text(data.get("description")),
        "url": url,
        "source": "Spydus FULL HTML / JSON-LD",
        **({} if data else {"note": "The catalogue's details for this record could not be read, so only the title is given; see url."}),
    }


def wellington_availability(raw_id: str):
    set_id, record_id = parse_spydus_id(raw_id)
    url = f"{WCL_CATALOGUE}/cgi-bin/spydus.exe/XHLD/OPAC/BIBENQ/{set_id}/{record_id}?RECDISP=REC"
    text = request_text(url, headers=wcl_headers())
    rows, holdings = [], []
    # Only tables with the catalogue's own headings hold copies. Magazines can have a second one for the issues held.
    for table in re.findall(r"<table\b[^>]*>(.*?)</table>", text, re.I | re.S):
        heads = [clean_text(h).casefold() for h in re.findall(r"<th\b[^>]*>(.*?)</th>", table, re.I | re.S)]
        if heads[:3] != ["location", "collection", "call number"] or len(heads) < 4:
            continue
        if heads[3].startswith("status"):
            kept, last = rows, "status"
        elif heads[3].startswith("holdings"):
            kept, last = holdings, "issues_held"
        else:
            continue
        for row in re.findall(r"<tr[^>]*>(.*?)</tr>", table, re.I | re.S):
            cells = [clean_text(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.I | re.S)]
            if len(cells) >= 4:
                kept.append(dict(zip(("branch", "collection", "call_number", last), cells)))
    if not rows and not holdings and not re.search(r">\s*None found\s*<", text, re.I):
        check_wellington_session(text)
        raise unreadable_page(url, text, "copies table")
    book = wellington_book(raw_id)
    return {
        "network": "wellington",
        "id": scoped_id("wellington", raw_id),
        "title": book.get("title"),
        "author": book.get("author"),
        "locations": rows,
        **({"holdings": holdings} if holdings else {}),
        "source": "Spydus XHLD availability table",
    }


def sirsi_profile(network: str) -> str:
    return NETWORKS[network]["profile"]


def sirsi_raw_from_ent(value: str) -> str:
    value = html_lib.unescape(value)
    if value.startswith("ent://"):
        value = value[len("ent://") :]
    if "/0/" in value:
        return value.split("/0/", 1)[1]
    return value.rsplit("/", 1)[-1]


def sirsi_ent_path(raw_id: str) -> str:
    source = raw_id.split(":", 1)[0]
    return f"ent:$002f$002f{source}$002f0$002f{raw_id}"


def sirsi_url(network: str, path: str) -> str:
    return f"https://ent.kotui.org.nz/client/en_AU/{sirsi_profile(network)}{path}"


def sirsi_field(block: str, field: str) -> str:
    for match, _, attrs in iter_open_tags(block, {"div"}):
        if {"displayElementText", field} <= attr_tokens(attrs, "class"):
            extracted = extract_balanced_element(block, match.start(), "div")
            if extracted is not None:
                return clean_text(extracted[0])
    for match, _, attrs in iter_open_tags(block, {"div"}):
        classes = attr_tokens(attrs, "class")
        if field not in classes and field not in attr_tokens(attrs, "id"):
            continue
        if "displayElementLabel" in classes:
            continue
        extracted = extract_balanced_element(block, match.start(), "div")
        if extracted is None:
            continue
        text_div = find_tag_with_classes(extracted[0], {"div"}, {"displayElementText"})
        if text_div:
            val = extract_balanced_element(extracted[0], text_div[0].start(), "div")
            if val is not None:
                return clean_text(val[0])
        return ""
    return ""


def sirsi_search(network: str, query: str, limit: int):
    url = sirsi_url(network, f"/search/results?qu={urllib.parse.quote(query)}")
    text = request_text(url)
    pattern = re.compile(
        r'<div id="results_cell(\d+)" class="results_cell">(.*?)(?=<div id="results_cell\d+" class="results_cell">|<div id="results_wrapper_bottom"|$)',
        re.I | re.S,
    )
    results = []
    for _, block in pattern.findall(text):
        ent_match = re.search(r'value="(ent://[^"]+)"', block, re.I)
        if not ent_match:
            continue
        raw_id = sirsi_raw_from_ent(ent_match.group(1))
        title_match = re.search(r'id="detailLink\d+"[^>]*title="([^"]+)"', block, re.I | re.S)
        title = clean_text(title_match.group(1)) if title_match else ""
        if not title:
            title_match = re.search(r'id="detailLink\d+"[^>]*>(.*?)</a>', block, re.I | re.S)
            title = clean_text(title_match.group(1)) if title_match else ""
        fmt_match = re.search(r'class="formatText"[^>]*>(.*?)</span>', block, re.I | re.S)
        isbn_match = re.search(r'class="isbnValue"[^>]+value="([^"]+)"', block, re.I)
        results.append(
            {
                "network": network,
                "network_name": NETWORKS[network]["name"],
                "id": scoped_id(network, raw_id),
                "raw_id": raw_id,
                "title": title,
                "author": sirsi_field(block, "INITIAL_AUTHOR_SRCH") or sirsi_field(block, "AUTHOR"),
                "year": sirsi_field(block, "PUBDATE_RANGE"),
                "format": clean_text(fmt_match.group(1)) if fmt_match else "",
                "isbn": isbn_match.group(1) if isbn_match else "",
                "availability": "Use availability for detail item fields",
                "summary": sirsi_field(block, "BIBSUMMARY"),
                "url": sirsi_url(network, f"/search/detailnonmodal/{sirsi_ent_path(raw_id)}/one"),
                "source": "SirsiDynix Enterprise search HTML",
            }
        )
        if len(results) >= limit:
            break
    if not results and not re.search(r"\bno results\b", clean_text(text), re.I):
        raise unreadable_page(url, text, "search results")
    # The page lists one screen of titles; its own count says how many there are.
    total = re.search(r"([\d,]+)\s+results?\s+found", clean_text(text), re.I)
    count = int(total.group(1).replace(",", "")) if total else None if results else 0
    return {"network": network, "total_results": count, "results": results}


def sirsi_detail_page(network: str, raw_id: str):
    opener = urllib.request.build_opener(
        _AllowlistRedirectHandler(),
        urllib.request.HTTPCookieProcessor(CookieJar()),
    )
    url = sirsi_url(network, f"/search/detailnonmodal/{sirsi_ent_path(raw_id)}/one")
    return url, request_text(url, opener=opener), opener


def _sirsi_field_value_in_block(block: str, field: str) -> str:
    found = find_tag_with_classes(block, {"div"}, {f"{field}_value"})
    if not found:
        return ""
    extracted = extract_balanced_element(block, found[0].start(), "div")
    if extracted is None:
        return ""
    return clean_text(extracted[0])


def sirsi_detail_field(text: str, field: str) -> str:
    match = re.search(
        rf'<([a-z0-9]+)\b[^>]*\bid=["\']detail\d+_{re.escape(field)}["\'][^>]*>',
        text,
        re.I,
    )
    if not match:
        return ""
    extracted = extract_balanced_element(text, match.start(), match.group(1))
    if extracted is None:
        return ""
    return _sirsi_field_value_in_block(extracted[0], field)


def sirsi_book(network: str, raw_id: str):
    url, text, _ = sirsi_detail_page(network, raw_id)
    if not re.search(r"""\bid=["']detail\d+_""", text):
        raise unreadable_page(url, text, "catalogue record")
    title = sirsi_detail_field(text, "TITLE")
    if not title:
        title_match = re.search(r"<title>(.*?)</title>", text, re.I | re.S)
        title = clean_text(title_match.group(1)) if title_match else ""
    items = sirsi_items_from_detail(text)
    return {
        "network": network,
        "network_name": NETWORKS[network]["name"],
        "id": scoped_id(network, raw_id),
        "raw_id": raw_id,
        "title": title,
        "author": sirsi_detail_field(text, "AUTHOR") or sirsi_detail_field(text, "INITIAL_AUTHOR_SRCH"),
        "year": sirsi_detail_field(text, "PUBDATE_RANGE"),
        "publisher": sirsi_detail_field(text, "PUBINFO"),
        "format": sirsi_detail_field(text, "FORMAT"),
        "isbn": sirsi_detail_field(text, "ISBN"),
        "items": items,
        "url": url,
        "source": "SirsiDynix Enterprise detail HTML",
    }


def sirsi_items_from_detail(text: str):
    rows = {}
    tag_re = re.compile(
        r'<([a-z0-9]+)\b[^>]*\bid=["\']detail\d+_child(\d+)_([A-Z_]+)["\'][^>]*>',
        re.I,
    )
    for match in tag_re.finditer(text):
        tag_name, idx, field = match.group(1), match.group(2), match.group(3)
        extracted = extract_balanced_element(text, match.start(), tag_name)
        if extracted is None:
            continue
        value = _sirsi_field_value_in_block(extracted[0], field)
        if not value:
            continue
        row = rows.setdefault(idx, {})
        row[field.lower()] = value
    return list(rows.values())


def sirsi_availability(network: str, raw_id: str):
    book = sirsi_book(network, raw_id)
    locations = []
    for item in book.get("items") or []:
        locations.append(
            {
                "branch_or_collection": item.get("location"),
                "call_number": item.get("callnum") or item.get("call_number"),
                "barcode": item.get("barcode"),
                "item_type": item.get("itype"),
                "raw": item,
            }
        )
    return {
        "network": network,
        "id": scoped_id(network, raw_id),
        "title": book.get("title"),
        "author": book.get("author"),
        "locations": locations,
        "note": "Kotui/Sirsi exposes item fields in the public detail page; exact branch/status availability can vary by tenant and record.",
        "source": "SirsiDynix Enterprise detail HTML",
    }


def search_network(network: str, query: str, limit: int):
    if network == "auckland":
        return auckland_search(query, limit)
    if network == "wellington":
        return wellington_search(query, limit)
    if network in BIBLIO_COMMONS:
        return bibliocommons_search(network, query, limit)
    if NETWORKS[network]["backend"].startswith("SirsiDynix"):
        return sirsi_search(network, query, limit)
    raise SkillError(f"catalogue search is not wired for {NETWORKS[network]['name']}")


def get_book(network: str, raw_id: str):
    if network == "auckland":
        return auckland_book(raw_id)
    if network == "wellington":
        return wellington_book(raw_id)
    if network in BIBLIO_COMMONS:
        return bibliocommons_book(network, raw_id)
    if NETWORKS[network]["backend"].startswith("SirsiDynix"):
        return sirsi_book(network, raw_id)
    raise SkillError(f"book detail is not wired for {NETWORKS[network]['name']}")


def get_availability(network: str, raw_id: str):
    if network == "auckland":
        return auckland_availability(raw_id)
    if network == "wellington":
        return wellington_availability(raw_id)
    if network in BIBLIO_COMMONS:
        return bibliocommons_availability(network, raw_id)
    if NETWORKS[network]["backend"].startswith("SirsiDynix"):
        return sirsi_availability(network, raw_id)
    raise SkillError(f"availability is not wired for {NETWORKS[network]['name']}")


def all_branches_for(network: str):
    if network == "auckland":
        return parse_auckland_branches()
    if network == "wellington":
        return parse_wellington_branches()
    if network == "christchurch":
        return parse_christchurch_branches()
    raise SkillError(f"branch locations/hours are not wired for {NETWORKS[network]['name']}")


def unsupported_branch_payload(network: str):
    return {
        "network": network,
        "network_name": NETWORKS[network]["name"],
        "supported": False,
        "branches": [],
        "message": f"Branch locations/hours are not wired for {NETWORKS[network]['name']}. See {NETWORKS[network]['homepage']}",
    }


def search_failure(network: str, exc: SkillError, query: str) -> dict:
    return {
        "network": network,
        "network_name": NETWORKS[network]["name"],
        "status": "blocked" if exc.code == EXIT_BLOCKED else "failed",
        "error": str(exc),
        "search_link": CATALOGUE_SEARCH_LINKS[network].format(q=urllib.parse.quote(query)),
    }


def print_search_failures(failures: list[dict], stream) -> None:
    for item in failures:
        print(f"NOT SEARCHED: {item['network_name']} ({item['status']}). Search it yourself: {item['search_link']}", file=stream)


def print_search(payload):
    for result in payload["results"]:
        print(f"{result['id']}  {result.get('title') or '(untitled)'}")
        detail = " | ".join(
            [p for p in [result.get("network_name"), result.get("author"), result.get("year"), result.get("format")] if p]
        )
        if detail:
            print(f"  {detail}")
        if result.get("availability"):
            print(f"  {result['availability']}")
    if not payload["results"]:
        print(f"No match in: {', '.join(payload['networks_searched'])}")
    for item in payload["matches"]:
        name, total = NETWORKS[item["network"]]["name"], item["total_matches"]
        if total is None:
            print(f"{name}: showing {item['shown']}; the catalogue did not say how many match.")
        elif total > item["shown"]:
            print(f"{name}: showing {item['shown']} of {total} matches. "
                  + ("Raise --limit or narrow the search." if item["shown"] >= payload["limit"] else "The catalogue gives no more at once, so narrow the search."))
    print_search_failures(payload["errors"], sys.stdout)


def cmd_search(args):
    network = resolve_network(args.network)
    errors = []
    error_codes = []
    results = []
    matches = []
    networks = [network] if network else [key for key, cfg in NETWORKS.items() if cfg["catalogue_search"]]
    for key in networks:
        try:
            data = search_network(key, args.query, args.limit)
            results.extend(data["results"])
            matches.append({"network": key, "shown": len(data["results"]), "total_matches": data.get("total_results")})
        except SkillError as exc:
            errors.append(search_failure(key, exc, args.query))
            error_codes.append(exc.code)
    failed = {item["network"] for item in errors}
    unknown = bool(errors) or any(item["total_matches"] is None for item in matches)
    cut = any((item["total_matches"] or 0) > item["shown"] for item in matches)
    payload = {
        "query": args.query,
        "network": network,
        "count": len(results),
        # complete: every library answered. all_matches_shown: nothing was left out
        # (null: not known, because a library did not answer or did not say how many titles match).
        "complete": not errors,
        "all_matches_shown": False if cut else None if unknown else True,
        "matches": matches,
        "limit": args.limit,
        "networks_searched": [key for key in networks if key not in failed],
        "networks_not_searched": [key for key in networks if key in failed],
        "retrieved_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "results": results,
        "errors": errors,
    }
    if errors and len(errors) == len(networks):
        code = classify_failure_code(error_codes)
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False))
            raise SystemExit(code)
        print_search_failures(errors, sys.stderr)
        msg = "; ".join(f"{e['network']}: {e['error']}" for e in errors) if len(errors) > 1 else errors[0]["error"]
        die(msg, code)
    emit(payload, args.json, print_search)


def print_book(payload):
    print(f"{payload['id']}  {payload.get('title') or '(untitled)'}")
    for label, key in [
        ("Network", "network_name"),
        ("Author", "author"),
        ("Year", "year"),
        ("Format", "format"),
        ("Publisher", "publisher"),
        ("ISBN", "isbn"),
        ("URL", "url"),
    ]:
        if payload.get(key):
            print(f"{label}: {payload[key]}")
    if payload.get("description"):
        more = "... (cut short; use --json for all of it)" if len(payload["description"]) > 500 else ""
        print(f"Description: {payload['description'][:500]}{more}")


def cmd_book(args):
    network, raw_id = split_scoped_id(args.book_id, args.network)
    try:
        payload = get_book(network, raw_id)
    except SkillError as exc:
        if args.json:
            print(
                json.dumps(
                    {"error": str(exc), "network": network, "id": raw_id},
                    ensure_ascii=False,
                    indent=2,
                    allow_nan=False,
                )
            )
            raise SystemExit(exc.code)
        die(str(exc), exc.code)
    emit(payload, args.json, print_book)


def print_availability(payload):
    print(f"{payload['id']}  {payload.get('title') or '(untitled)'}")
    if payload.get("summary"):
        print(payload["summary"])
    if payload.get("status"):
        counts = [f"{payload[key]} {label}" for key, label in (("available_copies", "available"), ("total_copies", "total"), ("held_copies", "holds")) if payload.get(key) is not None]
        print(f"Status: {payload['status']}" + (f" ({', '.join(counts)})" if counts else ""))
    for loc in payload.get("locations") or []:
        name = loc.get("branch") or loc.get("branch_or_collection") or loc.get("collection") or loc.get("item_location") or "(unknown)"
        status = loc.get("status") or loc.get("item_type") or ""
        call = loc.get("call_number") or ""
        suffix = " | ".join([p for p in [status, call] if p])
        if loc.get("library_use_only"):
            suffix += " | use in the library only"
        print(f"- {name}" + (f" ({suffix})" if suffix else ""))
    for held in payload.get("holdings") or []:
        print(f"- Issues held at {held['branch']}: {held['issues_held']} ({held['call_number']})")
    if payload.get("note"):
        print(f"Note: {payload['note']}")


def cmd_availability(args):
    network, raw_id = split_scoped_id(args.book_id, args.network)
    try:
        payload = get_availability(network, raw_id)
    except SkillError as exc:
        if args.json:
            print(
                json.dumps(
                    {"error": str(exc), "network": network, "id": raw_id},
                    ensure_ascii=False,
                    indent=2,
                    allow_nan=False,
                )
            )
            raise SystemExit(exc.code)
        die(str(exc), exc.code)
    emit(payload, args.json, print_availability)


def special_hours_text(item: dict) -> str:
    dates = item["from"] if item["from"] == item["to"] else f"{item['from']} to {item['to']}"
    times = " ".join(f"{label} {item[key]}" for key, label in (("opens", "opens"), ("closes", "closes")) if item[key])
    return f"{dates}: {item['name']} ({times or 'closed'})"


def print_branches(payload):
    if not payload.get("supported", True):
        print(payload["message"])
        return
    for branch in payload["branches"]:
        print(f"{branch['network']:13} {branch.get('name')}")
        if branch.get("address"):
            print(f"  {branch['address']}")
        if branch.get("status"):
            print(f"  {branch['status']}")
        if branch.get("hours"):
            hours = "; ".join([f"{day[:3]} {branch['hours'].get(day)}" for day in DAYS if branch["hours"].get(day)])
            print(f"  {hours}")
        for item in branch.get("special_hours") or []:  # all of them: a date left out would seem to have its usual hours
            print(f"  {special_hours_text(item)}")
        if branch.get("hours_warning"):
            print(f"  INCOMPLETE: {branch['hours_warning']}")
    for item in payload.get("errors") or []:
        print(f"NOT LISTED: {NETWORKS[item['network']]['name']}: {item['error']}")


def cmd_branches(args):
    network = resolve_network(args.network)
    if network and not NETWORKS[network]["branch_hours"]:
        emit(unsupported_branch_payload(network), args.json, print_branches)
        return
    networks = [network] if network else [key for key, cfg in NETWORKS.items() if cfg["branch_hours"]]
    branches = []
    errors = []
    error_codes = []
    for key in networks:
        try:
            branches.extend(all_branches_for(key))
        except SkillError as exc:
            errors.append({"network": key, "error": str(exc)})
            error_codes.append(exc.code)
    payload = {"supported": True, "network": network, "count": len(branches), "branches": branches, "errors": errors}
    if errors and len(errors) == len(networks):
        code = classify_failure_code(error_codes)
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False))
            raise SystemExit(code)
        msg = "; ".join(f"{e['network']}: {e['error']}" for e in errors) if len(errors) > 1 else errors[0]["error"]
        die(msg, code)
    emit(payload, args.json, print_branches)


def branch_score(name: str, query: str) -> int:
    n, q = (
        "".join(c for c in unicodedata.normalize("NFKD", text.lower()) if not unicodedata.combining(c))
        for text in (name, query)
    )
    if n == q:
        return 100
    if q in n:
        return 80
    words = [w for w in re.split(r"\W+", q) if w]
    return sum(10 for w in words if w in n)


def print_branch(payload):
    if not payload.get("supported", True):
        print(payload["message"])
        return
    branch = payload["branch"]
    print(f"{branch.get('name')} ({NETWORKS[branch['network']]['name']})")
    for key, label in [("alternate_name", "Also"), ("address", "Address"), ("phone", "Phone"), ("email", "Email"), ("status", "Status"), ("url", "URL")]:
        if branch.get(key):
            print(f"{label}: {branch[key]}")
    if branch.get("hours"):
        print("Hours:")
        for day in DAYS:
            if branch["hours"].get(day):
                print(f"  {day}: {branch['hours'][day]}")
    for item in branch.get("special_hours") or []:
        print(f"  {special_hours_text(item)}")
    if branch.get("hours_warning"):
        print(f"  INCOMPLETE: {branch['hours_warning']}")
    if branch.get("facilities"):
        print("Facilities: " + ", ".join(branch["facilities"]))


def cmd_branch(args):
    network = resolve_network(args.network)
    if network and not NETWORKS[network]["branch_hours"]:
        emit(unsupported_branch_payload(network), args.json, print_branch)
        return
    networks = [network] if network else [key for key, cfg in NETWORKS.items() if cfg["branch_hours"]]
    candidates = []
    errors = []
    error_codes = []
    for key in networks:
        try:
            candidates.extend(all_branches_for(key))
        except SkillError as exc:
            errors.append({"network": key, "error": str(exc)})
            error_codes.append(exc.code)
    if errors and len(errors) == len(networks):
        code = classify_failure_code(error_codes)
        msg = "; ".join(f"{e['network']}: {e['error']}" for e in errors) if len(errors) > 1 else errors[0]["error"]
        if args.json:
            print(
                json.dumps(
                    {"error": msg, "query": args.name, "network": network, "errors": errors},
                    ensure_ascii=False,
                    indent=2,
                    allow_nan=False,
                )
            )
            raise SystemExit(code)
        die(msg, code)
    scored = sorted(((branch_score(b.get("name", ""), args.name), b) for b in candidates), key=lambda item: item[0], reverse=True)
    if not scored or scored[0][0] <= 0:
        if args.json:
            print(
                json.dumps(
                    {"error": f"no branch matched {args.name!r}", "query": args.name, "errors": errors},
                    ensure_ascii=False,
                    indent=2,
                    allow_nan=False,
                )
            )
            raise SystemExit(1)
        die(f"no branch matched {args.name!r}")
    branch = scored[0][1]
    if branch["network"] == "wellington":
        branch = enrich_wellington_branch(branch)
    payload = {"supported": True, "query": args.name, "branch": branch}
    if errors:
        payload["errors"] = errors
    emit(payload, args.json, print_branch)


def print_hours(payload):
    print_branches(payload)


def cmd_hours(args):
    cmd_branches(args)


def build_parser():
    parser = argparse.ArgumentParser(description="Read-only NZ public libraries catalogue and branch CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("networks", help="list supported library networks")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_networks)

    p = sub.add_parser("search", help="search catalogues")
    p.add_argument("query")
    p.add_argument("--network", help="network key or alias")
    p.add_argument("--limit", type=int, default=10)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_search)

    p = sub.add_parser("book", help="fetch book/bib detail")
    p.add_argument("book_id")
    p.add_argument("--network", help="network key or alias")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_book)

    p = sub.add_parser("availability", help="fetch availability for a book id")
    p.add_argument("book_id")
    p.add_argument("--network", help="network key or alias")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_availability)

    p = sub.add_parser("branches", help="list branch locations and hours")
    p.add_argument("--network", help="network key or alias")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_branches)

    p = sub.add_parser("branch", help="fetch one branch by name")
    p.add_argument("name")
    p.add_argument("--network", help="network key or alias")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_branch)

    p = sub.add_parser("hours", help="list opening hours")
    p.add_argument("--network", help="network key or alias")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_hours)

    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if hasattr(args, "limit") and args.limit < 1:
        die("--limit must be at least 1")
    if hasattr(args, "limit") and args.limit > 50:
        die("--limit must be 50 or less")
    try:
        args.func(args)
    except SkillError as exc:
        die(str(exc), exc.code)


if __name__ == "__main__":
    main()
