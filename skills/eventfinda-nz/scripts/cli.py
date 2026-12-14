#!/usr/bin/env python3
"""Eventfinda NZ public website lookup CLI.

Self-contained stdlib wrapper around public Eventfinda NZ pages. It does not
use account login, cookies, or the Basic-auth Eventfinda developer API.
"""
from __future__ import annotations

import argparse
import html
import json
import math
import pathlib
import re
import sys
import time
import urllib.parse
from typing import Any

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

BASE = "https://www.eventfinda.co.nz"
ALLOWED_HOSTS = frozenset({"www.eventfinda.co.nz"})
EXIT_INVALID_INPUT = 2
EXIT_BLOCKED = 4
EXIT_UPSTREAM_UNAVAILABLE = 5
EXIT_SCHEMA_FAILURE = 6
EXIT_UNSAFE_OPERATION = 7
EVENT_TYPES = {"Event", "BusinessEvent", "ChildrensEvent", "ComedyEvent", "CourseInstance", "DanceEvent", "DeliveryEvent", "EducationEvent", "ExhibitionEvent", "Festival", "FoodEvent", "LiteraryEvent", "MusicEvent", "PublicationEvent", "SaleEvent", "ScreeningEvent", "SocialEvent", "SportsEvent", "TheaterEvent", "VisualArtsEvent"}
JSON_LD_SCRIPT_RE = re.compile(
    r"""<script\b[^>]*?(?<![\w-])type\s*=\s*(?:["']\s*application/ld\+json(?:\s*;[^"']*)?\s*["']|application/ld\+json(?=\s|>))[^>]*>(.*?)</script\s*>""",
    flags=re.I | re.S,
)
_BLOCKED_TITLE_RE = re.compile(
    r"\b(?:access denied|403 forbidden|just a moment|attention required|request blocked)\b",
    flags=re.I,
)
_ERROR_TITLE_RE = re.compile(
    r"\b(?:404\b|not found|page not found|500\b|internal server error|502\b|bad gateway|503\b|service unavailable|504\b|gateway timeout|error occurred)\b",
    flags=re.I,
)


def die(message: str, code: int = 1) -> None:
    print(f"eventfinda-nz: {message}", file=sys.stderr)
    raise SystemExit(code)


def validate_eventfinda_url(url: str) -> str:
    try:
        parsed = urllib.parse.urlparse(url)
        port = parsed.port
    except ValueError:
        die("event URL must use the declared Eventfinda NZ host", EXIT_UNSAFE_OPERATION)
    if (
        parsed.scheme != "https"
        or (parsed.hostname or "").lower() not in ALLOWED_HOSTS
        or parsed.username is not None
        or parsed.password is not None
        or port not in (None, 443)
    ):
        die("event URL must use the declared Eventfinda NZ host", EXIT_UNSAFE_OPERATION)
    return url


def resolve_eventfinda_url(url_or_path: str) -> str:
    raw = url_or_path.strip()
    if not raw:
        die("event URL or path is required", EXIT_INVALID_INPUT)
    parsed = urllib.parse.urlsplit(raw)
    if parsed.scheme or raw.startswith("//"):
        url = raw
    else:
        url = BASE + (raw if raw.startswith("/") else "/" + raw)
    return validate_eventfinda_url(url)


def get(url_or_path: str, timeout: int = 30) -> tuple[str, str, int]:
    url = resolve_eventfinda_url(url_or_path)
    try:
        body, _ct, final_url = nzfetch.fetch_bytes(
            url,
            timeout=timeout,
            accept="text/html,application/xhtml+xml",
            expect_json=False,
            allowed_hosts=ALLOWED_HOSTS,
        )
    except nzfetch.RateLimited as e:
        die(f"network error: rate_limited: retry_after={e.retry_after}: {e}", EXIT_BLOCKED)
    except nzfetch.Blocked as e:
        die(f"network error: {e}", EXIT_BLOCKED)
    except nzfetch.FetchError as e:
        msg = str(e)
        if "not in the declared allowlist" in msg or "redirect downgrade" in msg:
            die(f"unsafe redirect: {msg}", EXIT_UNSAFE_OPERATION)
        die(msg, EXIT_UPSTREAM_UNAVAILABLE)
    validate_eventfinda_url(final_url)
    return body.decode("utf-8", "replace"), final_url, 200


def check_html_error_page(page_html: str) -> None:
    if not page_html or not page_html.strip():
        die("unexpected empty HTML response", EXIT_SCHEMA_FAILURE)
    title_m = re.search(r"<title\b[^>]*>(.*?)</title>", page_html[:8000], flags=re.I | re.S)
    title = strip_tags(title_m.group(1)) if title_m else ""
    if title and _BLOCKED_TITLE_RE.search(title):
        die(f"network error: blocked HTML page ({title})", EXIT_BLOCKED)
    if title and _ERROR_TITLE_RE.search(title):
        die(f"unexpected HTML error page ({title})", EXIT_SCHEMA_FAILURE)


def strip_tags(value: str) -> str:
    value = re.sub(r"<script\b.*?</script>", " ", value, flags=re.I | re.S)
    value = re.sub(r"<style\b.*?</style>", " ", value, flags=re.I | re.S)
    value = re.sub(r"<br\s*/?>", " | ", value, flags=re.I)
    value = re.sub(r"<[^>]+>", " ", value)
    value = html.unescape(value).replace("\xa0", " ")
    return re.sub(r"\s+", " ", value).strip(" |\t\r\n")


def absolutize(url: str | None) -> str | None:
    if not url:
        return None
    return urllib.parse.urljoin(BASE, html.unescape(url))


def attr(tag: str, name: str) -> str | None:
    m = re.search(rf"\b{name}\s*=\s*['\"]([^'\"]+)['\"]", tag, flags=re.I)
    return html.unescape(m.group(1)) if m else None


def event_cards(page_html: str, limit: int) -> list[dict[str, Any]]:
    starts = [m.start() for m in re.finditer(r'<div\s+class="card\s+h-event\b', page_html, flags=re.I)]
    cards: list[dict[str, Any]] = []
    for idx, start in enumerate(starts):
        end = starts[idx + 1] if idx + 1 < len(starts) else min(len(page_html), start + 9000)
        block = page_html[start:end]
        title_m = re.search(r'<h2[^>]*class="[^"]*p-summary[^"]*"[^>]*>\s*<a\s+([^>]+)>(.*?)</a>', block, flags=re.I | re.S)
        if not title_m:
            continue
        href = attr(title_m.group(1), "href")
        title = strip_tags(title_m.group(2))
        if not href or not title:
            continue
        id_m = re.search(r'_efC\(\s*\d+\s*,\s*(\d+)\s*\)', block)
        loc_m = re.search(r'<p[^>]*class="[^"]*meta-location[^"]*"[^>]*>(.*?)</p>', block, flags=re.I | re.S)
        date_title_m = re.search(r'<span\s+class="value-title"\s+title="([^"]+)"', block, flags=re.I)
        date_display_m = re.search(r'<span\s+class="value-title"\s+title="[^"]+"\s*>\s*(.*?)\s*</span>', block, flags=re.I | re.S)
        category_m = re.search(r'<span\s+class="category"[^>]*>(.*?)</span>', block, flags=re.I | re.S)
        img_m = re.search(r'<img\s+([^>]+)>', block, flags=re.I | re.S)
        badge_texts = [strip_tags(x) for x in re.findall(r'<span[^>]*class="[^"]*badge[^"]*"[^>]*>(.*?)</span>', block, flags=re.I | re.S)]
        item = {
            "id": id_m.group(1) if id_m else None,
            "title": title,
            "url": absolutize(href),
            "path": href,
            "location": strip_tags(loc_m.group(1)) if loc_m else None,
            "start": html.unescape(date_title_m.group(1)) if date_title_m else None,
            "date_text": strip_tags(date_display_m.group(1)) if date_display_m else None,
            "category": strip_tags(category_m.group(1)) if category_m else None,
            "image": absolutize(attr(img_m.group(1), "src") or attr(img_m.group(1), "data-src")) if img_m else None,
            "badges": [b for b in badge_texts if b],
        }
        cards.append(item)
        if len(cards) >= limit:
            break
    return cards


def list_path(location: str | None, category: str | None, page: int) -> str:
    loc = (location or "new-zealand").strip("/")
    if loc in ("", "nz", "all"):
        loc = "new-zealand"
    if category:
        # Eventfinda category pages use /{category}/events/{location}, e.g.
        # /concerts-gig-guide/events/auckland rather than /whatson/{category}/...
        bits = [urllib.parse.quote(category.strip("/")), "events", urllib.parse.quote(loc)]
    else:
        bits = ["whatson", "events", urllib.parse.quote(loc)]
    path = "/" + "/".join(bits)
    if page > 1:
        path += "?page=" + str(page)
    return path


def cmd_upcoming(args: argparse.Namespace) -> None:
    started = time.perf_counter()
    body, final_url, status = get(list_path(args.location, args.category, args.page))
    cards = event_cards(body, args.limit)
    if not cards:
        check_html_error_page(body)
    data = {
        "source_url": final_url,
        "status": status,
        "elapsed_ms": round((time.perf_counter() - started) * 1000),
        "location": args.location or "new-zealand",
        "category": args.category,
        "page": args.page,
        "events": cards,
    }
    emit_events(data, args.json)


def cmd_search(args: argparse.Namespace) -> None:
    if not args.query.strip():
        die("search query is required", EXIT_INVALID_INPUT)
    started = time.perf_counter()
    qs = urllib.parse.urlencode({"q": args.query, **({"page": args.page} if args.page > 1 else {})})
    body, final_url, status = get(f"/search?{qs}")
    cards = event_cards(body, args.limit)
    if not cards:
        check_html_error_page(body)
    data = {
        "source_url": final_url,
        "status": status,
        "elapsed_ms": round((time.perf_counter() - started) * 1000),
        "query": args.query,
        "page": args.page,
        "events": cards,
    }
    emit_events(data, args.json)


def _reject_nonstandard_json_constant(constant: str) -> Any:
    raise ValueError(f"non-standard JSON constant: {constant}")


def _parse_finite_json_float(number: str) -> float:
    value = float(number)
    if not math.isfinite(value):
        raise ValueError(f"non-finite JSON number: {number}")
    return value


def _strict_json_loads(raw: str) -> Any:
    return json.loads(
        raw,
        parse_constant=_reject_nonstandard_json_constant,
        parse_float=_parse_finite_json_float,
    )


def _unescape_text(value: Any) -> Any:
    return html.unescape(value) if isinstance(value, str) else value


def _has_type(obj: dict[str, Any], target: str) -> bool:
    raw_type = obj.get("@type")
    if isinstance(raw_type, list):
        return any(str(item).split("/")[-1] == target for item in raw_type)
    return str(raw_type or "").split("/")[-1] == target


def _is_event_obj(obj: dict[str, Any]) -> bool:
    raw_type = obj.get("@type")
    types = raw_type if isinstance(raw_type, list) else [raw_type]
    for item in types:
        name = str(item or "").split("/")[-1]
        if name in EVENT_TYPES or name.endswith("Event"):
            return True
    return False


def json_ld_objects(page_html: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for m in JSON_LD_SCRIPT_RE.finditer(page_html):
        raw = m.group(1).strip()
        if not raw:
            continue
        try:
            parsed = _strict_json_loads(raw)
        except (json.JSONDecodeError, ValueError):
            continue
        queue: list[Any] = parsed if isinstance(parsed, list) else [parsed]
        for entry in queue:
            if not isinstance(entry, dict):
                continue
            graph = entry.get("@graph")
            if isinstance(graph, list) and "@type" not in entry:
                out.extend(x for x in graph if isinstance(x, dict))
            else:
                out.append(entry)
    return out


def simplify_offer(offer: dict[str, Any]) -> dict[str, Any]:
    return {
        k: _unescape_text(offer.get(k))
        for k in ("@id", "name", "price", "priceCurrency", "availability", "url")
        if offer.get(k) is not None
    }


def _resolve_offers(raw_offers: Any, offers_by_id: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    if isinstance(raw_offers, dict):
        offer_refs: list[Any] = [raw_offers]
    elif isinstance(raw_offers, list):
        offer_refs = raw_offers
    elif isinstance(raw_offers, str):
        offer_refs = [raw_offers]
    else:
        offer_refs = []
    resolved: list[dict[str, Any]] = []
    for ref in offer_refs:
        if isinstance(ref, str):
            if ref in offers_by_id:
                resolved.append(simplify_offer(offers_by_id[ref]))
            continue
        if not isinstance(ref, dict):
            continue
        if ref.get("@id") in offers_by_id:
            resolved.append(simplify_offer(offers_by_id[ref["@id"]]))
        else:
            simplified = simplify_offer(ref)
            if simplified:
                resolved.append(simplified)
    return resolved


def cmd_event(args: argparse.Namespace) -> None:
    started = time.perf_counter()
    body, final_url, status = get(args.url_or_path)
    objs = json_ld_objects(body)
    places = {o.get("@id"): o for o in objs if _has_type(o, "Place") and o.get("@id")}
    offers = {o.get("@id"): o for o in objs if _has_type(o, "Offer") and o.get("@id")}
    events = [o for o in objs if _is_event_obj(o)]
    if not events:
        check_html_error_page(body)
        die("no event JSON-LD found on page", EXIT_SCHEMA_FAILURE)
    first = events[0]
    loc_raw = first.get("location")
    if isinstance(loc_raw, list):
        loc_raw = next((item for item in loc_raw if isinstance(item, (dict, str))), {})
    if isinstance(loc_raw, str):
        place = places.get(loc_raw) or {}
    elif isinstance(loc_raw, dict):
        place = places.get(loc_raw.get("@id")) or loc_raw
    else:
        place = {}
    resolved_offers = _resolve_offers(first.get("offers"), offers)
    sessions = []
    seen = set()
    for e in events:
        key = (e.get("startDate"), e.get("endDate"))
        if key in seen:
            continue
        seen.add(key)
        sessions.append({"start": e.get("startDate"), "end": e.get("endDate")})
    address = place.get("address") if isinstance(place.get("address"), dict) else {}
    image = first.get("image")
    if isinstance(image, str):
        image = _unescape_text(image)
    elif isinstance(image, list):
        image = [_unescape_text(item) for item in image]
    event = {
        "title": _unescape_text(first.get("name")),
        "type": first.get("@type"),
        "url": _unescape_text(first.get("url")) or final_url,
        "description": _unescape_text(first.get("description")),
        "image": image,
        "venue": _unescape_text(place.get("name")),
        "venue_url": _unescape_text(place.get("url") or place.get("@id")),
        "address": {
            "street": _unescape_text(address.get("streetAddress")),
            "locality": _unescape_text(address.get("addressLocality")),
            "country": _unescape_text(address.get("addressCountry")),
        },
        "geo": place.get("geo") if isinstance(place.get("geo"), dict) else None,
        "sessions": sessions,
        "offers": resolved_offers,
    }
    data = {
        "source_url": final_url,
        "status": status,
        "elapsed_ms": round((time.perf_counter() - started) * 1000),
        "event": event,
        "raw_json_ld": objs if args.raw else None,
    }
    emit_detail(data, args.json)


def emit_events(data: dict[str, Any], as_json: bool) -> None:
    if as_json:
        print(json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False))
        return
    print(f"Eventfinda events: showing {len(data['events'])} from {data['source_url']} ({data['elapsed_ms']} ms)")
    print()
    for item in data["events"]:
        print(f"{item.get('title')}")
        bits = [item.get("date_text") or item.get("start"), item.get("location"), item.get("category")]
        print("  " + " | ".join(str(x) for x in bits if x))
        if item.get("badges"):
            print("  " + "; ".join(item["badges"][:3]))
        print(f"  {item.get('url')}")
        print()


def emit_detail(data: dict[str, Any], as_json: bool) -> None:
    if as_json:
        print(json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False))
        return
    e = data["event"]
    print(e.get("title"))
    print(f"  {e.get('type')} | {e.get('venue') or ''}")
    addr = e.get("address") or {}
    addr_text = ", ".join(str(x) for x in [addr.get("street"), addr.get("locality"), addr.get("country")] if x)
    if addr_text:
        print(f"  {addr_text}")
    for s in e.get("sessions")[:8]:
        print(f"  {s.get('start')} – {s.get('end')}")
    if len(e.get("sessions") or []) > 8:
        print(f"  ... {len(e['sessions']) - 8} more sessions")
    if e.get("offers"):
        prices = [
            f"{o.get('name') or 'Offer'}: ${o.get('price')}"
            for o in e["offers"][:5]
            if o.get("price") is not None and o.get("price") != ""
        ]
        if prices:
            print("  offers: " + "; ".join(prices))
    print(f"  {e.get('url') or data.get('source_url')}")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Search and inspect public Eventfinda NZ event listings")
    sub = p.add_subparsers(dest="command", required=True)

    u = sub.add_parser("upcoming", help="list upcoming Eventfinda events by location/category page")
    u.add_argument("--location", default="new-zealand", help="location slug, e.g. new-zealand, auckland, wellington, christchurch")
    u.add_argument("--category", help="optional category path segment, e.g. concerts-gig-guide, festivals-lifestyle")
    u.add_argument("--page", type=int, default=1, help="one-based Eventfinda page number")
    u.add_argument("--limit", type=int, default=10, help="max event cards to emit")
    u.add_argument("--json", action="store_true", help="emit JSON")
    u.set_defaults(func=cmd_upcoming)

    s = sub.add_parser("search", help="search public Eventfinda pages")
    s.add_argument("query", help="search text")
    s.add_argument("--page", type=int, default=1, help="one-based Eventfinda page number")
    s.add_argument("--limit", type=int, default=10, help="max event cards to emit")
    s.add_argument("--json", action="store_true", help="emit JSON")
    s.set_defaults(func=cmd_search)

    e = sub.add_parser("event", help="inspect an event detail page URL/path using JSON-LD")
    e.add_argument("url_or_path", help="Eventfinda event URL or path")
    e.add_argument("--json", action="store_true", help="emit JSON")
    e.add_argument("--raw", action="store_true", help="include raw JSON-LD objects in JSON output")
    e.set_defaults(func=cmd_event)
    return p


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    if hasattr(args, "limit"):
        args.limit = min(max(1, args.limit), 50)
    if hasattr(args, "page"):
        args.page = max(1, args.page)
    args.func(args)


if __name__ == "__main__":
    main()
