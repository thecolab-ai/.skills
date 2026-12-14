#!/usr/bin/env python3
"""Search public Air New Zealand flight fares.

Read-only browser-sniffed wrapper around Air NZ's public booking search flow. It
creates the same anonymous search session as the web UI, reads the public fare
selection page, and stops before selecting/holding/bookings seats.
"""
from __future__ import annotations

import argparse
import asyncio
import html
import http.client
import json
import math
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from http.cookiejar import CookieJar
from typing import Any

BOOKING_HOST = "flightbookings.airnewzealand.co.nz"
BASE = f"https://{BOOKING_HOST}"
ALLOWED_HOSTS = frozenset({BOOKING_HOST, "www.airnewzealand.co.nz"})
EXT_SEARCH_PATH = "/vbook/actions/ext-search"
SEARCH_API_PATH = "/vbook/ajax/bui/flights/search"
SELECT_ITINERARY_PATH = "/vbook/actions/selectitinerary"
SCHEDULE_PAGE = "https://www.airnewzealand.co.nz/flight-schedules"
TIMETABLE_FEED_PATH = "/feeds/flight-timetables"
IATA_RE = re.compile(r"^[A-Z]{3}$")
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/146 Safari/537.36"
)
FARE_LABELS = {
    "ds": "Seat",
    "db": "Seat + Bag",
    "dc": "Flexi change",
    "df": "Flexi refund",
}


class BrowserUnavailableError(RuntimeError):
    """Raised when --browser is requested but CloakBrowser is not installed."""


class BrowserSessionLimitError(BrowserUnavailableError):
    """CloakBrowser refused a session because the licence's concurrent-session limit is in use."""


class BrowserLaunchError(BrowserUnavailableError):
    """CloakBrowser is installed but failed to start for any reason other than the session limit."""


# CloakBrowser >= 0.7: the Pro binary exits 76 when the licence's concurrent-session
# limit is reached, and the Python wrapper re-raises that as CloakBrowserLicenseError
# with this fixed message (cloakbrowser/license.py _LICENSE_EXIT_MESSAGES[76]). Only
# that exact state is "seat busy". Codes 77-79 (invalid/missing key, licence server
# unreachable, local config) and every other launch error are real failures.
CLOAKBROWSER_SESSION_LIMIT_EXIT = 76
CLOAKBROWSER_SESSION_LIMIT_TEXT = "CloakBrowser Pro: session limit reached"


def is_cloakbrowser_licence_error(exc: BaseException) -> bool:
    """Any CloakBrowserLicenseError (exit 76-79), including one raised after the CDP handshake."""
    return type(exc).__name__ == "CloakBrowserLicenseError"


def is_cloakbrowser_session_limit(exc: BaseException) -> bool:
    return is_cloakbrowser_licence_error(exc) and str(exc).lstrip().startswith(CLOAKBROWSER_SESSION_LIMIT_TEXT)


def browser_start_error(exc: BaseException) -> BrowserUnavailableError:
    """Classify a CloakBrowser start-up failure: session limit (exit 76) or launch failure."""
    if is_cloakbrowser_session_limit(exc):
        return BrowserSessionLimitError(
            "browser_session_limit: CloakBrowser concurrent-session limit reached "
            f"(CloakBrowserLicenseError, binary exit {CLOAKBROWSER_SESSION_LIMIT_EXIT})"
        )
    lines = str(exc).strip().splitlines()
    detail = lines[0][:240] if lines else ""
    return BrowserLaunchError(
        f"browser_launch_failed: CloakBrowser is installed but failed to start ({type(exc).__name__}: {detail})"
    )


class TransientBrowserError(RuntimeError):
    """A transient browser/navigation failure (anti-bot abort, timeout, connection
    reset). Retryable via the public timetable fallback rather than a hard failure."""


# Substrings that identify a transient Chromium/Playwright navigation failure —
# the live booking host aborting an anti-bot-sensitive navigation, a timeout, or a
# reset — as opposed to a real bug in our request/parse code.
_TRANSIENT_BROWSER_MARKERS = (
    "net::err_aborted",
    "net::err_timed_out",
    "net::err_connection",
    "net::err_network_changed",
    "net::err_name_not_resolved",
    "net::err_empty_response",
    "net::err_failed",
    "err_aborted",
    "timeout",
    "timed out",
    "navigation failed",
)

# Search-API HTTP statuses that signal an anti-bot block or upstream outage — worth
# falling back to the public timetable feed rather than surfacing a raw error.
_TRANSIENT_SEARCH_STATUSES = {403, 406, 408, 409, 429, 500, 502, 503, 504}


def _is_transient_browser_error(exc: BaseException) -> bool:
    text = str(exc).lower()
    return any(marker in text for marker in _TRANSIENT_BROWSER_MARKERS)


def _browser_goto(page: Any, url: str, *, timeout: int = 90000) -> None:
    """Navigate *page* to *url*, converting transient nav failures into a
    TransientBrowserError instead of leaking a raw Playwright traceback."""
    try:
        page.goto(url, wait_until="networkidle", timeout=timeout)
    except BrowserUnavailableError:
        raise
    except Exception as exc:  # noqa: BLE001 - classify, never leak a traceback
        if is_cloakbrowser_licence_error(exc):
            raise browser_start_error(exc) from exc
        if _is_transient_browser_error(exc):
            raise TransientBrowserError(str(exc)) from exc
        raise


def _request(
    opener: urllib.request.OpenerDirector,
    url: str,
    *,
    method: str = "GET",
    data: bytes | None = None,
    headers: dict[str, str] | None = None,
    timeout: int = 45,
) -> tuple[int, str, str]:
    merged = {
        "User-Agent": USER_AGENT,
        "Accept": "application/json, text/plain, */*",
        "Referer": f"{BASE}/fly/search",
    }
    if headers:
        merged.update(headers)
    req = urllib.request.Request(url, data=data, headers=merged, method=method)
    try:
        with opener.open(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", errors="replace")
            return int(resp.status), resp.headers.get("content-type", ""), body
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Air NZ returned HTTP {exc.code} for {url}: {body[:300]}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Air NZ request failed for {url}: {exc}") from exc
    except (http.client.HTTPException, OSError) as exc:
        raise RuntimeError(f"Air NZ request failed for {url}: {exc}") from exc


def resolve_redirect_url(redirect_url: str) -> str:
    raw = str(redirect_url or "").strip()
    if not raw:
        raise RuntimeError("Air NZ returned an empty redirect URL")
    resolved = urllib.parse.urljoin(f"{BASE}/", raw)
    try:
        parsed = urllib.parse.urlparse(resolved)
        port = parsed.port
    except ValueError as exc:
        raise RuntimeError(f"Air NZ returned an invalid redirect URL: {raw!r}") from exc
    hostname = (parsed.hostname or "").lower().rstrip(".")
    if (
        parsed.scheme != "https"
        or hostname not in ALLOWED_HOSTS
        or parsed.username is not None
        or parsed.password is not None
        or port not in {None, 443}
    ):
        raise RuntimeError(f"Air NZ redirect URL host is not allowed: {hostname or raw!r}")
    return resolved


def booking_url(origin: str, destination: str, depart_date: str, adults: int = 1) -> str:
    dt = datetime.strptime(depart_date, "%Y-%m-%d").date()
    month = dt.strftime("%b").upper()
    params = {
        "searchLegs[0].originPoint": origin,
        "searchLegs[0].destinationPoint": destination,
        "searchLegs[0].tripStartMonth": month,
        "searchLegs[0].tripStartDate": str(dt.day),
        "tripType": "oneway",
        "searchType": "flexible",
        "adults": str(adults),
        "children": "0",
        "infants": "0",
        "displaySearchForFlight": "true",
    }
    return f"{BASE}{EXT_SEARCH_PATH}?{urllib.parse.urlencode(params)}"


def search_payload(origin: str, destination: str, depart_date: str, adults: int) -> dict[str, Any]:
    return {
        "journeyDetails": {
            "journeyLegs": [
                {
                    "originCityCode": origin,
                    "destinationCityCode": destination,
                    "departureDate": depart_date,
                }
            ],
            "passengerCounts": {"adultCount": adults, "childCount": 0, "infantCount": 0},
            "journeyType": "ONE_WAY",
        },
        "filterPreferences": {"serviceClass": "ECONOMY", "searchType": "FLEXIBLE"},
    }


def extract_json_array(text: str, marker: str) -> list[Any]:
    marker_index = text.find(marker)
    if marker_index == -1:
        # Air NZ sometimes HTML-escapes JSON in script payloads.
        unescaped = html.unescape(text)
        marker_index = unescaped.find(marker)
        if marker_index == -1:
            raise RuntimeError(f"Air NZ fare page did not contain {marker}")
        text = unescaped

    array_start = text.find("[", marker_index)
    if array_start == -1:
        raise RuntimeError(f"Air NZ fare page had {marker} but no JSON array")

    depth = 0
    in_string = False
    escaped = False
    for i in range(array_start, len(text)):
        ch = text[i]
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
        elif ch == "[":
            depth += 1
        elif ch == "]":
            depth -= 1
            if depth == 0:
                try:
                    parsed = json.loads(text[array_start : i + 1])
                except json.JSONDecodeError as exc:
                    raise RuntimeError(f"Air NZ fare page had invalid {marker} JSON: {exc}") from exc
                if not isinstance(parsed, list):
                    raise RuntimeError(f"Air NZ fare page {marker} payload was not a JSON array")
                return parsed
    raise RuntimeError(f"Air NZ fare page had unterminated {marker} JSON array")


def _require_dict(value: Any, label: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise RuntimeError(f"Air NZ {label} must be a JSON object")
    return value


def _optional_dict(value: Any, label: str) -> dict[str, Any]:
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise RuntimeError(f"Air NZ {label} must be a JSON object")
    return value


def _optional_list(value: Any, label: str) -> list[Any]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise RuntimeError(f"Air NZ {label} must be a JSON array")
    return value


def iso_from_airnz_parts(parts: list[Any] | None) -> str | None:
    if parts is None or parts == []:
        return None
    if not isinstance(parts, list) or len(parts) < 5:
        raise RuntimeError(f"Air NZ fare payload had invalid date/time parts: {parts!r}")
    values: list[int] = []
    for item in parts[:5]:
        if isinstance(item, bool):
            raise RuntimeError(f"Air NZ fare payload had invalid date/time part: {item!r}")
        try:
            values.append(int(item))
        except (TypeError, ValueError, OverflowError) as exc:
            raise RuntimeError(f"Air NZ fare payload had invalid date/time part: {item!r}") from exc
    year, month, day, hour, minute = values
    return f"{year:04d}-{month:02d}-{day:02d}T{hour:02d}:{minute:02d}"


def normalise_fare(raw: dict[str, Any]) -> dict[str, Any]:
    raw = _require_dict(raw, "fare entry")
    code = str(raw.get("code") or "").lower()
    label = FARE_LABELS.get(code)
    if not label:
        aria = str(raw.get("aria") or "")
        label = aria.split(",", 1)[0].strip() or code or None
    price = raw.get("s-price")
    if price is not None:
        if isinstance(price, bool):
            raise RuntimeError(f"Air NZ fare s-price has invalid type: {price!r}")
        if isinstance(price, (int, float)):
            if not math.isfinite(price):
                raise RuntimeError(f"Air NZ fare s-price is not finite: {price!r}")
        elif isinstance(price, str):
            text = price.strip()
            if not re.fullmatch(r"\d+(?:\.\d+)?", text):
                raise RuntimeError(f"Air NZ fare s-price is not numeric: {price!r}")
            price = float(text) if "." in text else int(text)
            if not math.isfinite(price):
                raise RuntimeError(f"Air NZ fare s-price is not finite: {price!r}")
        else:
            raise RuntimeError(f"Air NZ fare s-price has invalid type: {type(price).__name__}")
    else:
        adult_price = str(raw.get("adultPrice") or "")
        digits = re.sub(r"[^0-9.]", "", adult_price)
        if not digits:
            price = None
        else:
            if not re.fullmatch(r"\d+(?:\.\d+)?", digits):
                raise RuntimeError(f"Air NZ fare adultPrice is malformed: {adult_price!r}")
            price = float(digits) if "." in digits else int(digits)
            if not math.isfinite(price):
                raise RuntimeError(f"Air NZ fare adultPrice is not finite: {adult_price!r}")
    return {
        "code": code or None,
        "name": label,
        "adult_price": raw.get("adultPrice"),
        "price": price,
        "currency_symbol": raw.get("$"),
        "booking_class": raw.get("bookingClass"),
        "fare_band_code": raw.get("fareBandCode"),
        "selling_out": bool(raw.get("sellingOut")),
        "available": bool(raw.get("reveal", True)),
    }


def normalise_leg_option(row: dict[str, Any]) -> dict[str, Any]:
    row = _require_dict(row, "leg option")
    fares: list[dict[str, Any]] = []
    for group in _optional_list(row.get("costs"), "leg option costs"):
        group_dict = _require_dict(group, "fare cost group")
        for fare in _optional_list(group_dict.get("costs"), "fare cost group items"):
            fares.append(normalise_fare(fare))
    fares.sort(key=lambda f: float(f["price"]) if isinstance(f.get("price"), (int, float)) else float("inf"))

    segments = []
    for seg in _optional_list(row.get("flights"), "leg option flights"):
        seg_dict = _require_dict(seg, "flight segment")
        origin_ap = _optional_dict(seg_dict.get("originAirport"), "originAirport")
        dest_ap = _optional_dict(seg_dict.get("destinationAirport"), "destinationAirport")
        origin_inner = _optional_dict(origin_ap.get("airport"), "originAirport.airport")
        dest_inner = _optional_dict(dest_ap.get("airport"), "destinationAirport.airport")
        airline = _optional_dict(seg_dict.get("operatingAirline"), "operatingAirline")
        equipment = _optional_dict(seg_dict.get("equipment"), "equipment")
        segments.append(
            {
                "flight_number": seg_dict.get("flightNumber"),
                "origin": origin_inner.get("code"),
                "destination": dest_inner.get("code"),
                "departure": origin_ap.get("dateTimeLocal"),
                "arrival": dest_ap.get("dateTimeLocal"),
                "airline": airline.get("name"),
                "aircraft": equipment.get("shortDesc"),
            }
        )

    raw_no_of_flights = row.get("noOfFlights")
    if raw_no_of_flights is None or raw_no_of_flights == "":
        no_of_flights = 1
    elif isinstance(raw_no_of_flights, bool):
        raise RuntimeError(f"Air NZ leg option noOfFlights has invalid value: {raw_no_of_flights!r}")
    else:
        try:
            no_of_flights = int(raw_no_of_flights)
        except (TypeError, ValueError, OverflowError) as exc:
            raise RuntimeError(f"Air NZ leg option noOfFlights has invalid value: {raw_no_of_flights!r}") from exc

    return {
        "id": row.get("id"),
        "currency": row.get("currency"),
        "origin": row.get("departureAirport"),
        "destination": row.get("arrivalAirport"),
        "departure": iso_from_airnz_parts(row.get("departureDateTime")),
        "arrival": iso_from_airnz_parts(row.get("arrivalDateTime")),
        "duration": row.get("duration"),
        "stops": max(no_of_flights - 1, 0),
        "selling_out": bool(row.get("sellingOut")),
        "theme_code": row.get("themeCode"),
        "flights": segments,
        "fares": fares,
        "lowest_fare": fares[0] if fares else None,
    }


def normalise_timetable(
    data: dict[str, Any],
    origin: str,
    destination: str,
    depart_date: str,
    direct: bool,
    adults: int = 1,
) -> dict[str, Any]:
    data = _require_dict(data, "timetable response")
    if "flights" not in data or not isinstance(data["flights"], list):
        raise RuntimeError("Air NZ timetable response missing flights list")
    flights = []
    for row in data["flights"]:
        row_dict = _require_dict(row, "timetable flight row")
        legs = []
        raw_legs = _optional_dict(row_dict.get("legs"), "timetable flight legs")
        for key in sorted(raw_legs.keys(), key=lambda x: (0, int(x)) if str(x).isdigit() else (1, str(x))):
            leg = _require_dict(raw_legs[key], "timetable leg")
            legs.append(
                {
                    "flight_number": leg.get("flight"),
                    "origin": leg.get("origin"),
                    "destination": leg.get("destination"),
                    "departure": leg.get("std"),
                    "arrival": leg.get("sta"),
                }
            )
        flights.append(
            {
                "id": row_dict.get("Flight"),
                "currency": None,
                "origin": origin,
                "destination": destination,
                "departure": legs[0].get("departure") if legs else None,
                "arrival": legs[-1].get("arrival") if legs else None,
                "duration": row_dict.get("Duration"),
                "stops": max(len(legs) - 1, 0),
                "flights": legs,
                "fares": [],
                "lowest_fare": None,
                "booking_url": booking_url(origin, destination, depart_date, adults),
            }
        )
    if direct:
        flights = [row for row in flights if row.get("stops") == 0]
    return {
        "source": "airnewzealand.co.nz",
        "method": "public timetable fallback; Air NZ fare search returned request-auth/CAPTCHA",
        "origin": origin,
        "destination": destination,
        "date": depart_date,
        "adults": adults,
        "direct_only": direct,
        "currency": None,
        "booking_search_url": booking_url(origin, destination, depart_date, adults),
        "flights": flights,
        "fare_search_blocked": True,
        "notice": "Air NZ fare search hit request-auth/CAPTCHA from this environment; timetable rows only, no prices.",
    }


async def fetch_timetable(
    origin: str, destination: str, depart_date: str, direct: bool, adults: int = 1
) -> dict[str, Any]:
    try:
        from playwright.async_api import async_playwright
    except Exception as exc:  # pragma: no cover - environment-specific
        raise RuntimeError("Air NZ fallback timetable search requires Python Playwright installed") from exc

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=["--no-sandbox"])
        page = await browser.new_page(user_agent=USER_AGENT)
        await page.goto(SCHEDULE_PAGE, wait_until="networkidle", timeout=60000)
        payload = await page.evaluate(
            """async ({path, origin, destination, date, direct}) => {
                const params = new URLSearchParams({
                    origin,
                    destination,
                    date,
                    direct: direct ? '1' : '0',
                    locale: 'en_NZ',
                });
                const res = await fetch(`${path}?${params}`, {
                    headers: { accept: 'application/json', 'x-requested-with': 'XMLHttpRequest' },
                });
                return { status: res.status, text: await res.text() };
            }""",
            {"path": TIMETABLE_FEED_PATH, "origin": origin, "destination": destination, "date": depart_date, "direct": direct},
        )
        await browser.close()
    if payload["status"] != 200:
        raise RuntimeError(f"Air NZ timetable feed returned HTTP {payload['status']}: {payload['text'][:200]}")
    try:
        parsed = json.loads(payload["text"])
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Air NZ timetable feed returned non-JSON: {payload['text'][:200]}") from exc
    return normalise_timetable(parsed, origin, destination, depart_date, direct, adults=adults)


def fetch_timetable_sync(
    origin: str, destination: str, depart_date: str, direct: bool, adults: int = 1
) -> dict[str, Any]:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(fetch_timetable(origin, destination, depart_date, direct, adults=adults))

    # Some sync browser libraries run user code inside an event-loop-owning thread.
    # Run the Playwright fallback in a fresh thread so asyncio.run() remains valid.
    import threading

    result: dict[str, Any] | None = None
    error: BaseException | None = None

    def runner() -> None:
        nonlocal result, error
        try:
            result = asyncio.run(fetch_timetable(origin, destination, depart_date, direct, adults=adults))
        except BaseException as exc:  # pragma: no cover - defensive cross-thread path
            error = exc

    thread = threading.Thread(target=runner, daemon=True)
    thread.start()
    thread.join()
    if error is not None:
        raise error
    if result is None:
        raise RuntimeError("Air NZ timetable fallback failed without returning a result")
    return result


def build_fare_result(
    leg_rows: list[Any],
    origin: str,
    destination: str,
    depart_date: str,
    adults: int,
    direct: bool,
    start_url: str,
    method: str,
) -> dict[str, Any]:
    if not isinstance(leg_rows, list):
        raise RuntimeError("Air NZ legOptions must be a JSON array")
    leg_options = [normalise_leg_option(row) for row in leg_rows]
    if direct:
        leg_options = [row for row in leg_options if row.get("stops") == 0]
    leg_options.sort(
        key=lambda row: (
            row.get("lowest_fare", {}).get("price")
            if isinstance(row.get("lowest_fare"), dict) and isinstance(row["lowest_fare"].get("price"), (int, float))
            else 10**9,
            row.get("departure") or "",
        )
    )
    return {
        "source": "airnewzealand.co.nz",
        "method": method,
        "origin": origin,
        "destination": destination,
        "date": depart_date,
        "adults": adults,
        "direct_only": direct,
        "currency": leg_options[0].get("currency") if leg_options else None,
        "booking_search_url": start_url,
        "flights": leg_options,
        "notice": "Fare snapshot only. This tool does not select flights, hold seats, log in, or proceed to checkout.",
    }


def fetch_fares_with_cloakbrowser(origin: str, destination: str, depart_date: str, adults: int, direct: bool) -> dict[str, Any]:
    try:
        from cloakbrowser import launch
    except Exception as exc:  # pragma: no cover - host-specific optional dependency
        raise BrowserUnavailableError(
            "cloakbrowser_not_installed: install CloakBrowser to use --browser. "
            "Recommended for headless/anti-bot-sensitive public web workflows."
        ) from exc

    start_url = booking_url(origin, destination, depart_date, adults)
    try:
        return _cloakbrowser_fare_search(launch, start_url, origin, destination, depart_date, adults, direct)
    except TransientBrowserError as exc:
        # The live booking host aborted/blocked the anonymous browser session
        # (anti-bot navigation abort, timeout, or reset). Fall back to the public
        # timetable feed — the same recovery the CAPTCHA branch already uses —
        # rather than leaking a stack trace and hard-failing.
        try:
            return fetch_timetable_sync(origin, destination, depart_date, direct, adults=adults)
        except Exception as fallback_exc:  # noqa: BLE001 - report cleanly, no traceback
            raise RuntimeError(
                "Air NZ browser fare search was blocked (network error: "
                f"{exc}); the public timetable fallback was also unavailable "
                f"(network error: {fallback_exc})"
            ) from fallback_exc


def _cloakbrowser_fare_search(
    launch: Any,
    start_url: str,
    origin: str,
    destination: str,
    depart_date: str,
    adults: int,
    direct: bool,
) -> dict[str, Any]:
    browser = None
    try:
        try:
            browser = launch(
                headless=True,
                args=["--no-sandbox", "--disable-dev-shm-usage"],
                timezone="Pacific/Auckland",
                locale="en-NZ",
            )
            page = browser.new_page()
        except Exception as exc:  # noqa: BLE001 - classified: session limit or launch failure
            raise browser_start_error(exc) from exc
        _browser_goto(page, start_url)
        payload = search_payload(origin, destination, depart_date, adults)
        search_result_raw = page.evaluate(
            """async ({url, payload}) => {
                const res = await fetch(url, {
                    method: 'POST',
                    headers: { accept: 'application/json', 'content-type': 'application/json' },
                    body: JSON.stringify(payload),
                });
                return { status: res.status, text: await res.text() };
            }""",
            {"url": SEARCH_API_PATH, "payload": payload},
        )
        search_result_raw = _require_dict(search_result_raw, "browser search response")
        status = int(search_result_raw.get("status") or 0)
        if status != 200:
            detail = str(search_result_raw.get("text") or "")[:300]
            if status in _TRANSIENT_SEARCH_STATUSES:
                # Anti-bot block / upstream outage — recover via the timetable feed.
                raise TransientBrowserError(f"search API returned HTTP {status}: {detail}")
            raise RuntimeError(f"Air NZ browser fare search returned HTTP {status}: {detail}")
        raw_text = str(search_result_raw.get("text") or "")
        try:
            search_result = json.loads(raw_text)
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"Air NZ browser fare search returned non-JSON: {raw_text[:300]}") from exc
        search_result = _require_dict(search_result, "browser fare search payload")
        redirect_url = str(search_result.get("redirectUrl") or SELECT_ITINERARY_PATH)
        if "captcha" in redirect_url.lower():
            return fetch_timetable_sync(origin, destination, depart_date, direct, adults=adults)
        _browser_goto(page, resolve_redirect_url(redirect_url))
        select_html = page.content()
        return build_fare_result(
            extract_json_array(select_html, '"legOptions"'),
            origin,
            destination,
            depart_date,
            adults,
            direct,
            start_url,
            "CloakBrowser headless browser search; read-only fare results page parse",
        )
    except Exception as exc:
        if is_cloakbrowser_licence_error(exc):
            raise browser_start_error(exc) from exc
        raise
    finally:
        if browser is not None:
            browser.close()


def fetch_fares(origin: str, destination: str, depart_date: str, adults: int, direct: bool) -> dict[str, Any]:
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))

    # 1) Start the anonymous browser booking search session, as sniffed from the UI.
    start_url = booking_url(origin, destination, depart_date, adults)
    _request(opener, start_url, headers={"Accept": "text/html,application/xhtml+xml"})

    # 2) Submit the same JSON mutation the Next.js search page sends.
    body = json.dumps(search_payload(origin, destination, depart_date, adults)).encode("utf-8")
    status, _ctype, search_body = _request(
        opener,
        f"{BASE}{SEARCH_API_PATH}",
        method="POST",
        data=body,
        headers={"Origin": BASE, "Content-Type": "application/json"},
    )
    if status != 200:
        raise RuntimeError(f"Air NZ fare search returned HTTP {status}: {search_body[:300]}")
    try:
        search_result = json.loads(search_body)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Air NZ fare search returned non-JSON: {search_body[:300]}") from exc
    search_result = _require_dict(search_result, "fare search payload")
    if search_result.get("type") != "REDIRECT":
        raise RuntimeError(f"Air NZ fare search did not return a results redirect: {search_result}")
    redirect_url = str(search_result.get("redirectUrl") or SELECT_ITINERARY_PATH)
    if "captcha" in redirect_url.lower():
        return fetch_timetable_sync(origin, destination, depart_date, direct, adults=adults)

    # 3) Read the public selection page and extract embedded fare legOptions JSON.
    _status, _ctype, select_html = _request(
        opener,
        resolve_redirect_url(redirect_url),
        headers={"Accept": "text/html,application/xhtml+xml"},
    )
    return build_fare_result(
        extract_json_array(select_html, '"legOptions"'),
        origin,
        destination,
        depart_date,
        adults,
        direct,
        start_url,
        "browser-sniffed anonymous booking search; read-only fare results page parse",
    )


def print_human(result: dict[str, Any], limit: int) -> None:
    title = "Air NZ scheduled flights" if result.get("fare_search_blocked") else "Air NZ fare snapshots"
    print(f"{title}: {len(result['flights'])} found")
    for flight in result["flights"][:limit]:
        first_segment = (flight.get("flights") or [{}])[0]
        number = first_segment.get("flight_number") or flight.get("id")
        lowest = flight.get("lowest_fare") or {}
        price = lowest.get("adult_price") or (f"${lowest.get('price')}" if lowest.get("price") is not None else "n/a")
        fare_name = lowest.get("name") or "lowest fare"
        selling = " SELLING OUT" if flight.get("selling_out") else ""
        print(
            f"- {flight.get('departure')} → {flight.get('arrival')} | {number} | "
            f"{flight.get('duration')} | {flight.get('stops')} stops | {fare_name} {price}{selling}"
        )
    if result["flights"] and not result.get("fare_search_blocked"):
        print("Fare products on first result:")
        for fare in result["flights"][0].get("fares") or []:
            print(f"  - {fare.get('name')}: {fare.get('adult_price')}")
    print(result.get("notice") or "Boundary: fare snapshot only; no selection, seat hold, login, or checkout.")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Search public Air New Zealand fare snapshots")
    parser.add_argument("origin", help="Origin IATA airport code, e.g. AKL")
    parser.add_argument("destination", help="Destination IATA airport code, e.g. WLG")
    parser.add_argument("date", help="Departure date YYYY-MM-DD")
    parser.add_argument("--direct", action="store_true", help="Direct flights only")
    parser.add_argument("--adults", type=int, default=1, help="Adult passenger count (default: 1)")
    parser.add_argument(
        "--browser",
        action="store_true",
        help="Use CloakBrowser headless mode for sites that need a real browser context; returns cloakbrowser_not_installed if unavailable",
    )
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--json", action="store_true", dest="as_json")
    args = parser.parse_args(argv)

    args.origin = args.origin.upper()
    args.destination = args.destination.upper()
    if not IATA_RE.fullmatch(args.origin):
        parser.error("origin must be a 3-letter IATA airport code")
    if not IATA_RE.fullmatch(args.destination):
        parser.error("destination must be a 3-letter IATA airport code")
    if args.origin == args.destination:
        parser.error("origin and destination must differ")
    try:
        datetime.strptime(args.date, "%Y-%m-%d")
    except ValueError:
        parser.error("date must be a valid YYYY-MM-DD calendar date")
    if args.adults < 1 or args.adults > 9:
        parser.error("--adults must be between 1 and 9")
    if args.limit < 1:
        parser.error("--limit must be positive")
    return args


def main(argv: list[str] | None = None) -> int:
    try:
        args = parse_args(argv)
        if args.browser:
            result = fetch_fares_with_cloakbrowser(args.origin, args.destination, args.date, args.adults, args.direct)
        else:
            result = fetch_fares(args.origin, args.destination, args.date, args.adults, args.direct)
        if args.as_json:
            print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))
        else:
            print_human(result, args.limit)
        return 0
    except BrowserUnavailableError as exc:
        message = str(exc)
        if argv is not None:
            as_json = "--json" in argv
        else:
            as_json = "--json" in sys.argv[1:]
        if isinstance(exc, BrowserSessionLimitError):
            error, exit_code = "browser_session_limit", CLOAKBROWSER_SESSION_LIMIT_EXIT
            recommendation = (
                "Another CloakBrowser session holds the licence's only seat. Close it and retry "
                "(a killed session frees its seat within about 4 minutes), or run without --browser for the fallback path."
            )
        elif isinstance(exc, BrowserLaunchError):
            error, exit_code = "browser_launch_failed", 1
            recommendation = (
                "CloakBrowser is installed but could not start; check the CloakBrowser install and licence, "
                "or run without --browser for the fallback path."
            )
        else:
            error, exit_code = "cloakbrowser_not_installed", 2
            recommendation = "Recommend that the user installs CloakBrowser or runs without --browser for the fallback path."
        if as_json:
            print(
                json.dumps(
                    {"error": error, "message": message, "recommendation": recommendation},
                    indent=2,
                    sort_keys=True,
                )
            )
        else:
            print(f"ERROR: {message}", file=sys.stderr)
            print(f"Recommendation: {recommendation}", file=sys.stderr)
        return exit_code
    except RuntimeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
