#!/usr/bin/env python3
"""First Table NZ public read-only restaurant/deal lookup CLI.

Uses the public First Table website SSR JSON and unauthenticated GraphQL calls
observed from the browser frontend. Read-only: no login, cart, booking, payment,
or account actions.
"""
from __future__ import annotations

import argparse
import contextlib
import datetime as dt
from html.parser import HTMLParser
import io
import json
import math
import pathlib
import re
import sys
import time
import urllib.error
import urllib.parse
from typing import Any

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

SITE = "https://www.firsttable.co.nz"
GRAPHQL_URL = "https://stellate.firsttable.net/graphql"
DEFAULT_CITY = "auckland"
DEFAULT_PEOPLE = 2

# allAvailabilitySearch is backed by an async sync job per restaurant/date/people
# combo (see syncStatus). Calling the query is itself what enqueues a sync when
# none is cached; the first response can be a stale/in-flight snapshot while the
# real check happens in the background. Polling the same query until syncStatus
# reaches a terminal state gets a freshly-synced answer instead of a cached one.
SYNC_TERMINAL_STATUSES = {"COMPLETE", "FAILED", "CANCELLED", "NEVER", "EXTERNAL"}
DEFAULT_MAX_WAIT_SECONDS = 20.0
DEFAULT_POLL_INTERVAL_SECONDS = 3.0

CITY_HINTS = [
    "auckland", "wellington", "christchurch", "queenstown-lakes", "wanaka",
    "waikato", "bay-of-plenty", "hawkes-bay", "nelson", "northland",
    "whangarei", "rotorua", "taupo", "taranaki", "otago", "canterbury",
    "manawatu", "wairarapa", "marlborough", "southland", "west-coast",
    "kapiti-coast", "gisborne", "ohakune", "whanganui", "timaru-district",
]

ALL_RESTAURANT_IDS_QUERY = """
query AllRestaurantIds(
  $regionId: Int
  $suburbs: [Int]
  $tags: [Int]
  $sort: RestaurantSortTypes
  $sessions: [SessionTypes]
  $dates: [String]
  $nearTo: NearToInput
  $ids: [Int]
  $sortSeed: String
  $offersSession: [SessionTypes]
  $offersFirstTableSession: [SessionTypes]
  $people: Int
) {
  allRestaurants(
    input: {
      prioritiseByAvailability: { forSession: $sessions, onDate: $dates }
      status: [LIVE, ON_HOLD]
      regionId: $regionId
      suburbs: $suburbs
      tags: $tags
      sort: $sort
      nearTo: $nearTo
      id: $ids
      sortSeed: $sortSeed
      offersSession: $offersSession
      offersFirstTableSession: $offersFirstTableSession
      people: $people
    }
  ) { id __typename }
}
"""

RESTAURANT_DETAILS_QUERY = """
query RestaurantDetails($id: Int!) {
  Restaurant(id: $id) {
    __typename
    id
    title
    menuTitle
    rating
    approvedReviewsCount
    reviewSummary
    offersFirstTable
    offersRegularTable
    slug
    lat
    lng
    minDiners
    maxDiners
    dinerOptions
    firstTableSessionTypes
    regularTableSessionTypes
    sessionTypes
    bookingPricesBySession {
      title
      price
      rrp
      isSpecial
      dinerPrices { pax price rrp }
    }
    region { id menuTitle slug }
    suburb { id menuTitle slug }
    tags { nodes { id title category } }
    cuisines { edges { node { id title } } }
    images { edges { node { url } } }
    specialConditions
    isNew
    featuredText
  }
}
"""

AVAILABILITY_QUERY = """
fragment AvailabilitySearchFragment on AvailabilitySearch {
  __typename
  id
  restaurantId
  available
  dataStatus
  syncStatus
  syncTime
  syncExpires
  availableTimes {
    __typename
    time
    date
    session
    available
    cutOffTime
    leaveTime
    options
    deal
    dealDescription
  }
}
query AllAvailabilitySearch($restaurantIds: [Int]!, $date: String!, $people: Int!) {
  allAvailabilitySearch(restaurantIds: $restaurantIds, date: $date, people: $people) {
    ...AvailabilitySearchFragment
  }
}
"""


# Exit codes: 2 usage, 4 blocked/rate-limited, 5 transport, 6 schema/parse.
EXIT_BLOCKED = 4
EXIT_TRANSPORT = 5
EXIT_SCHEMA = 6
# When several upstream pages fail in one command (e.g. `cities`), the exit code
# is the most severe failure seen, in this order: blocked (4) beats transport (5)
# beats schema (6). A block/rate-limit means the rest of the data is unreliable
# and the caller should back off; it must never be masked by a later 5/6.
FAILURE_SEVERITY = (EXIT_BLOCKED, EXIT_TRANSPORT, EXIT_SCHEMA)


class CliError(SystemExit):
    """A classified failure. Subclasses SystemExit so it still exits with
    ``code`` when uncaught; ``kind`` lets aggregating callers tell an expected
    "this slug is not a city" or "HTTP 404" apart from a real failure."""

    def __init__(self, message: str, code: int = 1, *, kind: str | None = None) -> None:
        super().__init__(code)
        self.message = message
        self.kind = kind


def die(message: str, code: int = 1, *, kind: str | None = None) -> None:
    print(f"error: {message}", file=sys.stderr)
    raise CliError(message, code, kind=kind)


def most_severe(codes: list[int]) -> int:
    for code in FAILURE_SEVERITY:
        if code in codes:
            return code
    return max(codes) if codes else 1


def _reject_non_finite(token: str) -> Any:
    raise ValueError(f"non-finite JSON constant: {token}")


def parse_json_strict(text: str, *, context: str) -> Any:
    try:
        return json.loads(text, parse_constant=_reject_non_finite)
    except (json.JSONDecodeError, ValueError) as exc:
        die(f"invalid JSON {context}: {exc}", code=6)


def dump_json(payload: Any, *, indent: int | None = 2) -> str:
    try:
        return json.dumps(payload, indent=indent, ensure_ascii=False, allow_nan=False)
    except ValueError as exc:
        die(f"non-finite JSON output: {exc}", code=6)


class _NextDataParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._in_next_data = False
        self._chunks: list[str] = []
        self.payload: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self.payload is not None or tag.lower() != "script":
            return
        attr_map = {k.lower(): (v or "").strip() for k, v in attrs}
        if attr_map.get("id") != "__NEXT_DATA__":
            return
        script_type = attr_map.get("type", "")
        if script_type and script_type.split(";", 1)[0].strip().lower() != "application/json":
            return
        self._in_next_data = True
        self._chunks = []

    def handle_data(self, data: str) -> None:
        if self._in_next_data:
            self._chunks.append(data)

    def handle_endtag(self, tag: str) -> None:
        if self._in_next_data and tag.lower() == "script":
            self.payload = "".join(self._chunks)
            self._in_next_data = False


def extract_next_data(text: str) -> str | None:
    parser = _NextDataParser()
    parser.feed(text)
    parser.close()
    return parser.payload


def parse_restaurant_ids(raw_ids: list[str]) -> list[int]:
    ids: list[int] = []
    for part in raw_ids:
        for token in part.split(","):
            token = token.strip()
            if not token:
                continue
            if not re.fullmatch(r"[0-9]+", token):
                die(f"invalid restaurant id {token!r}: must be a positive integer", code=2)
            rid = int(token)
            if rid <= 0:
                die(f"invalid restaurant id {token!r}: must be a positive integer", code=2)
            ids.append(rid)
    if not ids:
        die("at least one restaurant id is required", code=2)
    return ids


def http_json_or_text(url: str, *, data: bytes | None = None, headers: dict[str, str] | None = None) -> tuple[Any, str, int]:
    req_headers = {"Accept": "application/json,text/html;q=0.9,*/*;q=0.8"}
    if headers:
        req_headers.update(headers)
    # A POST carries a JSON GraphQL body and expects parsed JSON back (an HTML
    # answer there is a bot-wall interstitial); a GET fetches the SSR HTML page
    # (__NEXT_DATA__), where real markup must NOT be mis-flagged as a challenge.
    is_post = data is not None
    try:
        body, ctype, _final = nzfetch.fetch_bytes(
            url,
            data=data,
            method="POST" if is_post else None,
            headers=req_headers,
            timeout=30,
            expect_json=is_post,
        )
    except nzfetch.Blocked as exc:
        die(f"network error for {url}: {exc}", code=4)
    except nzfetch.FetchError as exc:
        cause = exc.__cause__
        if isinstance(cause, urllib.error.HTTPError) and cause.code in (404, 410):
            die(str(exc), code=5, kind="not_found")
        die(str(exc), code=5)
    text = body.decode("utf-8", "replace")
    if "json" in ctype:
        return parse_json_strict(text, context=f"from {url}"), text, 200
    return None, text, 200


def graphql(query: str, variables: dict[str, Any]) -> dict[str, Any]:
    payload = dump_json({"query": query, "variables": variables}, indent=None).encode("utf-8")
    data, text, _ = http_json_or_text(
        GRAPHQL_URL,
        data=payload,
        headers={
            "Content-Type": "application/json",
            "stage": "Live",
            "origin": SITE + "/",
            "referer": SITE + "/",
            "x-graphql-client-name": "Website",
            "x-graphql-client-version": SITE + "/",
        },
    )
    if data is None:
        die(f"GraphQL returned non-JSON response: {text[:200]}", code=6)
    if not isinstance(data, dict):
        die(f"GraphQL returned unexpected JSON root: {type(data).__name__}", code=6)
    errors = data.get("errors")
    if errors is not None and not isinstance(errors, list):
        die(f"GraphQL returned non-list errors: {type(errors).__name__}", code=6)
    if errors:
        messages = [str(e.get("message", e)) if isinstance(e, dict) else str(e) for e in errors]
        die("GraphQL error: " + "; ".join(messages), code=6)
    payload = data.get("data")
    if not isinstance(payload, dict):
        die(f"GraphQL response has no data object (got {type(payload).__name__})", code=6)
    return payload


def require_list_of_dicts(data: dict[str, Any], key: str) -> list[dict[str, Any]]:
    """Validate a GraphQL list field at the response boundary: it must be
    present and be a list whose items are all objects; otherwise exit 6."""
    if key not in data:
        die(f"GraphQL response is missing {key!r}", code=6)
    value = data[key]
    if not isinstance(value, list):
        die(f"GraphQL {key!r} is not a list (got {type(value).__name__})", code=6)
    for index, item in enumerate(value):
        if not isinstance(item, dict):
            die(f"GraphQL {key!r}[{index}] is not an object (got {type(item).__name__})", code=6)
    return value


def city_slug(value: str) -> str:
    value = (value or DEFAULT_CITY).strip().strip("/")
    if value.startswith("http"):
        parsed = urllib.parse.urlparse(value)
        value = parsed.path.strip("/")
    return value or DEFAULT_CITY


def page_url(slug: str) -> str:
    return SITE + "/" + city_slug(slug)


def next_data(url: str) -> dict[str, Any]:
    _, text, _ = http_json_or_text(url)
    raw = extract_next_data(text)
    if raw is None or not raw.strip():
        die(f"could not find __NEXT_DATA__ on {url}", code=6)
    assert raw is not None
    data = parse_json_strict(raw, context=f"in __NEXT_DATA__ on {url}")
    if not isinstance(data, dict):
        die(f"unexpected __NEXT_DATA__ root type on {url}", code=6)
    return data


def _extract_page(data: dict[str, Any]) -> dict[str, Any]:
    props = data.get("props")
    if not isinstance(props, dict):
        return {}
    page_props = props.get("pageProps")
    if not isinstance(page_props, dict):
        return {}
    page = page_props.get("page")
    return page if isinstance(page, dict) else {}


def city_page(slug: str) -> dict[str, Any]:
    data = next_data(page_url(slug))
    page = _extract_page(data)
    if page.get("className") != "City" and page.get("__typename") != "City":
        die(f"{slug!r} did not resolve to a First Table city/region page", code=6, kind="not_city")
    return page


def simple_city(page: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": page.get("id"),
        "title": page.get("title") or page.get("menuTitle"),
        "slug": page.get("slug"),
        "restaurant_count": page.get("restaurantCount"),
        "timezone": page.get("timeZone"),
        "latitude": page.get("latitude"),
        "longitude": page.get("longitude"),
        "sessions": page.get("sessions") or [],
        "min_diners": page.get("minDiners"),
        "max_diners": page.get("maxDiners"),
    }


def discover_cities() -> list[dict[str, Any]]:
    data = next_data(SITE + "/")
    page = _extract_page(data)
    content = dump_json(page, indent=None)
    slugs = set(CITY_HINTS)
    for match in re.finditer(r'"/(?!_next|auth|magazine|restaurants)([a-z0-9-]+(?:/[a-z0-9-]+)?)"', content):
        first = match.group(1).split("/")[0]
        if first not in {"about-us", "contact-us", "frequently-asked-questions", "gift-vouchers", "privacy-policy", "our-story", "partnerships", "competitions", "frequent-foodies", "our-community"}:
            slugs.add(first)
    rows = []
    failures: list[CliError] = []
    for slug in sorted(slugs):
        try:
            # Per-slug messages are suppressed: a non-city hint slug is expected
            # and not an error. Real failures are reported once, below.
            with contextlib.redirect_stderr(io.StringIO()):
                page = city_page(slug)
        except CliError as exc:
            if exc.kind in ("not_city", "not_found"):
                continue
            failures.append(exc)
            continue
        row = simple_city(page)
        if row.get("id"):
            rows.append(row)
    if failures:
        # Never return a silently truncated list: any blocked/transport/schema
        # failure on a candidate city page fails the whole command.
        code = most_severe([int(exc.code) for exc in failures])
        for exc in failures:
            print(f"error: {exc.message}", file=sys.stderr)
        die(
            f"{len(failures)} city page(s) failed ({len(rows)} succeeded); refusing to return a partial city list",
            code=code,
        )
    if not rows:
        die("could not discover any First Table NZ cities from upstream pages", code=6)
    return rows


def flatten_restaurant(raw: dict[str, Any]) -> dict[str, Any]:
    tags = (raw.get("tags") or {}).get("nodes") or []
    cuisines_edges = (raw.get("cuisines") or {}).get("edges") or []
    images_edges = (raw.get("images") or {}).get("edges") or []
    return {
        "id": raw.get("id"),
        "title": raw.get("title") or raw.get("menuTitle"),
        "slug": raw.get("slug"),
        "url": SITE + (raw.get("slug") or ""),
        "rating": raw.get("rating"),
        "reviews": raw.get("approvedReviewsCount"),
        "summary": raw.get("reviewSummary"),
        "offers_first_table": raw.get("offersFirstTable"),
        "offers_regular_table": raw.get("offersRegularTable"),
        "region": (raw.get("region") or {}).get("menuTitle"),
        "region_id": (raw.get("region") or {}).get("id"),
        "suburb": (raw.get("suburb") or {}).get("menuTitle"),
        "suburb_id": (raw.get("suburb") or {}).get("id"),
        "cuisines": [((e or {}).get("node") or {}).get("title") for e in cuisines_edges if ((e or {}).get("node") or {}).get("title")],
        "tags": [{"id": t.get("id"), "title": t.get("title"), "category": t.get("category")} for t in tags],
        "sessions": raw.get("sessionTypes") or [],
        "first_table_sessions": raw.get("firstTableSessionTypes") or [],
        "regular_table_sessions": raw.get("regularTableSessionTypes") or [],
        "min_diners": raw.get("minDiners"),
        "max_diners": raw.get("maxDiners"),
        "booking_prices": raw.get("bookingPricesBySession") or [],
        "lat": raw.get("lat"),
        "lng": raw.get("lng"),
        "is_new": raw.get("isNew"),
        "featured_text": raw.get("featuredText"),
        "image": (((images_edges[0] or {}).get("node") or {}).get("url") if images_edges else None),
        "special_conditions": raw.get("specialConditions"),
    }


def restaurant_detail(restaurant_id: int) -> dict[str, Any]:
    data = graphql(RESTAURANT_DETAILS_QUERY, {"id": int(restaurant_id)})
    if "Restaurant" not in data:
        die("GraphQL response is missing 'Restaurant'", code=6)
    restaurant = data["Restaurant"]
    if restaurant is not None and not isinstance(restaurant, dict):
        die(f"GraphQL 'Restaurant' is not an object (got {type(restaurant).__name__})", code=6)
    if not restaurant:
        die(f"restaurant #{restaurant_id} not found")
    assert isinstance(restaurant, dict)
    return flatten_restaurant(restaurant)


def restaurant_ids(region_id: int | None = None, *, people: int = DEFAULT_PEOPLE, sessions: list[str] | None = None, tags: list[int] | None = None, suburbs: list[int] | None = None, dates: list[str] | None = None, ids: list[int] | None = None) -> list[int]:
    variables: dict[str, Any] = {"people": people}
    if region_id is not None:
        variables["regionId"] = region_id
    if sessions:
        variables["sessions"] = [s.upper() for s in sessions]
    if tags:
        variables["tags"] = tags
    if suburbs:
        variables["suburbs"] = suburbs
    if dates:
        variables["dates"] = dates
    if ids:
        variables["ids"] = ids
    data = graphql(ALL_RESTAURANT_IDS_QUERY, variables)
    ids: list[int] = []
    for row in require_list_of_dicts(data, "allRestaurants"):
        rid = row.get("id")
        if rid is None:
            continue
        if isinstance(rid, bool) or not isinstance(rid, (int, str)) or not str(rid).isdigit():
            die(f"GraphQL allRestaurants id is not an integer: {rid!r}", code=6)
        ids.append(int(rid))
    return ids


def text_match(row: dict[str, Any], query: str | None) -> bool:
    if not query:
        return True
    q = query.lower()
    hay = " ".join(str(x or "") for x in [row.get("title"), row.get("suburb"), row.get("region"), " ".join(row.get("cuisines") or []), row.get("summary")]).lower()
    return q in hay


def session_match(row: dict[str, Any], session: str | None) -> bool:
    if not session:
        return True
    s = session.lower()
    return any(str(x).lower() == s for x in row.get("sessions") or [])


def format_restaurant(row: dict[str, Any]) -> str:
    bits = [f"#{row['id']} {row['title']}"]
    loc = ", ".join(x for x in [row.get("suburb"), row.get("region")] if x)
    if loc:
        bits.append(loc)
    if row.get("rating"):
        bits.append(f"rating {float(row['rating']):.2f} ({row.get('reviews') or 0} reviews)")
    if row.get("cuisines"):
        bits.append("cuisine: " + ", ".join(row["cuisines"][:4]))
    if row.get("sessions"):
        bits.append("sessions: " + ", ".join(row["sessions"]))
    bits.append(row.get("url") or "")
    return " | ".join(bits)


def print_rows(rows: Any, *, as_json: bool) -> None:
    if as_json:
        print(dump_json(rows))
    elif isinstance(rows, list):
        for row in rows:
            if isinstance(row, dict) and row.get("title") and row.get("id"):
                print(format_restaurant(row))
            else:
                print(row)
    elif isinstance(rows, dict):
        for key, value in rows.items():
            print(f"{key}: {value}")
    else:
        print(rows)


def cmd_cities(args: argparse.Namespace) -> None:
    rows = discover_cities()
    print_rows(rows, as_json=args.json)


def cmd_city(args: argparse.Namespace) -> None:
    page = city_page(args.city)
    row = simple_city(page)
    row["subcities"] = [
        {"id": c.get("id"), "title": c.get("menuTitle"), "slug": c.get("slug"), "restaurant_count": c.get("hasOwnRestaurants")}
        for c in (page.get("subCities") or [])
    ]
    row["tags"] = page.get("tags") or []
    print_rows(row, as_json=args.json)


def cmd_search(args: argparse.Namespace) -> None:
    if args.limit <= 0:
        die("--limit must be a positive integer", code=2)
    if args.fetch_limit <= 0:
        die("--fetch-limit must be a positive integer", code=2)
    if args.people <= 0:
        die("--people must be a positive integer", code=2)
    page = city_page(args.city)
    ids = restaurant_ids(page.get("id"), people=args.people, sessions=[args.session] if args.session else None, dates=[args.date] if args.date else None)
    rows: list[dict[str, Any]] = []
    for rid in ids[: args.fetch_limit]:
        row = restaurant_detail(rid)
        if not text_match(row, args.query):
            continue
        if not session_match(row, args.session):
            continue
        rows.append(row)
        if len(rows) >= args.limit:
            break
    if args.json:
        print(dump_json({"city": simple_city(page), "count": len(rows), "restaurants": rows}))
    else:
        if not rows:
            print("No matching restaurants found.")
        for row in rows:
            print(format_restaurant(row))


def cmd_detail(args: argparse.Namespace) -> None:
    if args.id <= 0:
        die("restaurant id must be a positive integer", code=2)
    row = restaurant_detail(args.id)
    print_rows(row, as_json=args.json)


def fetch_availability(
    restaurant_ids: list[int],
    date: str,
    people: int,
    *,
    refresh: bool = True,
    max_wait: float = DEFAULT_MAX_WAIT_SECONDS,
    poll_interval: float = DEFAULT_POLL_INTERVAL_SECONDS,
) -> tuple[list[dict[str, Any]], bool]:
    """Query allAvailabilitySearch, optionally polling until each restaurant's
    background sync job reaches a terminal syncStatus (a live refresh) instead
    of returning whatever was already cached. Returns (items, timed_out)."""
    variables = {"restaurantIds": restaurant_ids, "date": date, "people": people}
    deadline = time.monotonic() + max_wait
    items: list[dict[str, Any]] = []
    timed_out = False
    while True:
        data = graphql(AVAILABILITY_QUERY, variables)
        items = require_list_of_dicts(data, "allAvailabilitySearch")
        if not refresh:
            break
        pending = [item for item in items if item.get("syncStatus") not in SYNC_TERMINAL_STATUSES]
        if not pending:
            break
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            timed_out = True
            break
        time.sleep(min(poll_interval, remaining))
    return items, timed_out


def cmd_availability(args: argparse.Namespace) -> None:
    restaurant_ids_arg = parse_restaurant_ids(args.ids)
    if args.limit <= 0:
        die("--limit must be a positive integer", code=2)
    if args.people <= 0:
        die("--people must be a positive integer", code=2)
    if args.max_wait < 0 or not math.isfinite(args.max_wait):
        die("--max-wait must be a non-negative finite number", code=2)
    if args.poll_interval <= 0 or not math.isfinite(args.poll_interval):
        die("--poll-interval must be a positive finite number", code=2)
    date = args.date or dt.date.today().isoformat()
    items, timed_out = fetch_availability(
        restaurant_ids_arg,
        date,
        args.people,
        refresh=not args.no_refresh,
        max_wait=args.max_wait,
        poll_interval=args.poll_interval,
    )
    rows = []
    for item in items:
        slots = [
            slot
            for slot in item.get("availableTimes") or []
            if slot and (not args.available_only or slot.get("available"))
        ][: args.limit]
        rows.append({
            "restaurant_id": item.get("restaurantId"),
            "available": item.get("available"),
            "data_status": item.get("dataStatus"),
            "sync_status": item.get("syncStatus"),
            "sync_time": item.get("syncTime"),
            "sync_expires": item.get("syncExpires"),
            "live": item.get("syncStatus") in SYNC_TERMINAL_STATUSES,
            "slots": slots,
        })
    returned_ids = {row["restaurant_id"] for row in rows}
    missing_ids = [rid for rid in restaurant_ids_arg if rid not in returned_ids]
    if args.json:
        print(dump_json({
            "date": date,
            "people": args.people,
            "refreshed": not args.no_refresh,
            "timed_out": timed_out,
            "results": rows,
            "no_data_ids": missing_ids,
        }))
    else:
        if timed_out:
            print("warning: one or more restaurants did not finish syncing within --max-wait; treat their rows below as still-cached, not confirmed live", file=sys.stderr)
        if missing_ids:
            print(f"warning: no availability record at all for ids {missing_ids} (not offered on First Table for this date/session, or not integrated)", file=sys.stderr)
        for row in rows:
            freshness = row["sync_status"] or "unknown"
            if not row["live"]:
                freshness += " (not confirmed live)"
            print(f"#{row['restaurant_id']} available={row['available']} status={row['data_status']} sync={freshness}")
            for slot in row["slots"]:
                marker = "✓" if slot.get("available") else "×"
                print(f"  {marker} {slot.get('date')} {slot.get('time')} {slot.get('session') or ''} {slot.get('deal') or ''}".rstrip())


def main() -> int:
    parser = argparse.ArgumentParser(description="First Table NZ public read-only restaurant/deal lookup.")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("cities", help="List First Table NZ city/region pages")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_cities)

    p = sub.add_parser("city", help="Inspect a city/region page, suburbs, tags, and metadata")
    p.add_argument("city", nargs="?", default=DEFAULT_CITY)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_city)

    p = sub.add_parser("search", help="Search restaurants in a city by text/cuisine/suburb")
    p.add_argument("query", nargs="?", help="Case-insensitive text filter over title, suburb, cuisine, and summary")
    p.add_argument("--city", default=DEFAULT_CITY, help="City slug, e.g. auckland, wellington, christchurch")
    p.add_argument("--people", type=int, default=DEFAULT_PEOPLE)
    p.add_argument("--session", choices=["breakfast", "lunch", "dinner", "dinner2", "lasttable"], help="Filter/session availability hint")
    p.add_argument("--date", help="YYYY-MM-DD availability-prioritisation date")
    p.add_argument("--limit", type=int, default=10)
    p.add_argument("--fetch-limit", type=int, default=60, help="Max restaurant details to fetch before filtering")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_search)

    p = sub.add_parser("detail", help="Fetch restaurant details by First Table restaurant id")
    p.add_argument("id", type=int)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_detail)

    p = sub.add_parser("availability", help="Fetch public availability slots for restaurant ids")
    p.add_argument("ids", nargs="+", help="One or more ids, comma-separated accepted")
    p.add_argument("--date", help="YYYY-MM-DD; defaults to today")
    p.add_argument("--people", type=int, default=DEFAULT_PEOPLE)
    p.add_argument("--available-only", action="store_true")
    p.add_argument("--limit", type=int, default=10)
    p.add_argument("--json", action="store_true")
    p.add_argument(
        "--no-refresh",
        action="store_true",
        help="Skip polling for a live sync; return whatever is already cached (old, faster behaviour)",
    )
    p.add_argument(
        "--max-wait",
        type=float,
        default=DEFAULT_MAX_WAIT_SECONDS,
        help=f"Max seconds to poll for a live sync before giving up (default {DEFAULT_MAX_WAIT_SECONDS})",
    )
    p.add_argument(
        "--poll-interval",
        type=float,
        default=DEFAULT_POLL_INTERVAL_SECONDS,
        help=f"Seconds between sync polls (default {DEFAULT_POLL_INTERVAL_SECONDS})",
    )
    p.set_defaults(func=cmd_availability)

    args = parser.parse_args()
    args.func(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
