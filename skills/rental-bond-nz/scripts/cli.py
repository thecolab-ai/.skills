#!/usr/bin/env python3
"""Read-only CLI for MBIE / Tenancy Services rental-bond and market-rent data."""
from __future__ import annotations

import argparse
import csv
import html
import http.client
import io
import json
import pathlib
import re
import sys
import unicodedata
import urllib.error
import urllib.parse
from datetime import datetime, timezone
from typing import Any

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

SOURCE_NAME = "MBIE / Tenancy Services"
UA = "rental-bond-nz-skill/1.0 (+https://github.com/thecolab-ai/.skills)"
DEFAULT_TIMEOUT = 30
MAX_TIMEOUT = 120

TENANCY_DATA_PAGE = "https://www.tenancy.govt.nz/about-tenancy-services/data-and-statistics/rental-bond-data/"
# File names and their ?m= cache tokens change with each release, so the current
# file for each scope is read from the links on TENANCY_DATA_PAGE.
TENANCY_BOND_DATASETS = {
    "tla": {
        "file_pattern": r"detailed-monthly-tla-[^/]*\.csv$",
        "label": "Rental bond data by Territorial Authority (monthly)",
        "period_unit": "month",
    },
    "region": {
        "file_pattern": r"detailed-monthly-region-[^/]*\.csv$",
        "label": "Rental bond data by Region (monthly)",
        "period_unit": "month",
    },
    "quarter": {
        "file_pattern": r"detailed-quarterly-[^/]*\.csv$",
        "label": "Rental bond data by quarter (detailed)",
        "period_unit": "quarter (labelled by its first month)",
    },
}
MONTHLY_COLUMNS = {
    "Time Frame", "Location Id", "Location", "Lodged Bonds", "Active Bonds", "Closed Bonds",
    "Median Rent", "Geometric Mean Rent", "Upper Quartile Rent", "Lower Quartile Rent",
}
QUARTER_COLUMNS = {
    "TimeFrame", "Location Id", "Dwelling Type", "Number Of Beds", "Total Bonds", "Active Bonds",
    "Closed Bonds", "Median Rent", "Geometric Mean Rent", "Upper Quartile Rent", "Lower Quartile Rent",
}
SA2_NAMES_FILE = pathlib.Path(__file__).resolve().parents[1] / "references" / "sa2-2018-names.csv"
LICENCE = "CC BY 3.0 NZ (credit the Ministry of Business, Innovation and Employment)"
# The quarterly file is labelled by first month and runs about five months behind.
STALE_AFTER_MONTHS = 8
RENT_UNIT = "NZD per week"
ONE_BEDROOM_WARNING = (
    "Tenancy Services warns that figures for one-bedroom properties may be wrong: many bonds appear to be "
    "recorded with the wrong number of bedrooms. Interpret one-bedroom data with caution."
)
SUPPRESSION_NOTE = "Counts are randomly rounded to base 3; results from fewer than 5 bonds are suppressed (null)."

CKAN_BASE = "https://catalogue.data.govt.nz"
CKAN_ACTION = CKAN_BASE + "/api/3/action/"
# CKAN's own names for a failure on its side. Any other rejection means the API or the request has changed.
CKAN_TEMPORARY = {"Search Error", "Internal Server Error"}
MARKET_RENT_PAGE = "https://www.tenancy.govt.nz/rent-bond-and-bills/market-rent/"
KNOWN_PROPERTY_TYPES = ("Apartment", "Boarding House", "Flat", "House", "Room")
MONTH_INDEX = {
    "jan": 1,
    "feb": 2,
    "mar": 3,
    "apr": 4,
    "may": 5,
    "jun": 6,
    "jul": 7,
    "aug": 8,
    "sep": 9,
    "oct": 10,
    "nov": 11,
    "dec": 12,
}


class UpstreamUnavailable(RuntimeError):
    error = "upstream_unavailable"
    exit_code = 5


class UpstreamBlocked(UpstreamUnavailable):
    error = "blocked"
    exit_code = 4


class SourceChanged(UpstreamUnavailable):
    """The source answered, but not in the form expected, or rejected the request. Not an outage."""

    error = "schema_failure"
    exit_code = 6
    reply = b""  # the body, when the answer was an HTTP error


def die(message: str, code: int = 1) -> None:
    print(f"rental-bond-nz: {message}", file=sys.stderr)
    raise SystemExit(code)


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def norm(value: Any) -> str:
    # Fold macrons: the bond files write "Taupo", people write "Taupō".
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = "".join(char for char in text if not unicodedata.combining(char))
    return re.sub(r"\s+", " ", text.strip()).lower()


def as_int(value: Any) -> int | None:
    text = str(value or "").replace(",", "").strip()
    if not text or text.lower() in {"n/a", "na", "-", "..", "c"}:
        return None
    try:
        return int(round(float(text)))
    except ValueError:
        return None


def as_money(value: Any) -> int | None:
    text = str(value or "").replace("$", "").replace(",", "").strip()
    if not text or text.lower() in {"n/a", "na", "-", "..", "c", "suppressed"}:
        return None
    try:
        return int(round(float(text)))
    except ValueError:
        return None


def clean_html(value: Any) -> str:
    text = re.sub(r"<[^>]+>", " ", str(value))
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def parse_year_month(value: str | None) -> str | None:
    if not value:
        return None
    value = value.strip()
    match = re.fullmatch(r"(19|20)\d{2}-(0[1-9]|1[0-2])", value)
    return value if match else None


def fetch_bytes(
    url: str, timeout: int, headers: dict[str, str] | None = None, accept: str = "text/html,text/csv,*/*;q=0.8"
) -> tuple[bytes, str]:
    merged_headers = {"Accept-Language": "en-NZ,en;q=0.9"}
    if headers:
        merged_headers.update(headers)
    try:
        body, _ct, final_url = nzfetch.fetch_bytes(
            url,
            timeout=timeout,
            headers=merged_headers,
            accept=accept,
        )
        return body, final_url
    except nzfetch.Blocked as exc:
        raise UpstreamBlocked(f"network error calling {url}: {exc}") from exc
    except nzfetch.UnexpectedReply as exc:
        changed = SourceChanged(f"{url}: {exc}")
        if isinstance(exc.__cause__, urllib.error.HTTPError):
            try:
                changed.reply = exc.__cause__.read(100_000)
            except (OSError, http.client.HTTPException) as stopped:
                raise UpstreamUnavailable(f"{url}: the server stopped answering partway through its reply") from stopped
        raise changed from exc
    except nzfetch.FetchError as exc:
        raise UpstreamUnavailable(f"{url}: {exc}") from exc


def fetch_text(url: str, timeout: int, headers: dict[str, str] | None = None) -> tuple[str, str]:
    data, final_url = fetch_bytes(url, timeout=timeout, headers=headers)
    return data.decode("utf-8", "replace"), final_url


def fetch_json(url: str, timeout: int, headers: dict[str, str] | None = None) -> tuple[dict[str, Any], str]:
    data, final_url = fetch_bytes(url, timeout=timeout, headers=headers, accept="application/json")
    try:
        return json.loads(data.decode("utf-8", "replace")), final_url
    except json.JSONDecodeError as exc:
        raise SourceChanged(f"invalid JSON from {url}: {exc}") from exc


def fetch_csv_rows(url: str, timeout: int, required: set[str]) -> tuple[list[dict[str, str]], str]:
    raw, final_url = fetch_bytes(url, timeout=timeout)
    with io.TextIOWrapper(io.BytesIO(raw), encoding="utf-8-sig", errors="replace", newline="") as text:
        try:
            reader = csv.DictReader(text, strict=True)
            missing = sorted(required - set(reader.fieldnames or []))
            if missing:
                raise SourceChanged(f"source schema changed: {final_url} has no column(s) {', '.join(missing)}")
            rows = list(reader)
        except csv.Error as exc:
            raise SourceChanged(f"source schema changed: {final_url} is not a readable CSV: {exc}") from exc
    if not rows:
        raise SourceChanged(f"source schema changed: {final_url} has no data rows")
    if any(None in row or None in row.values() for row in rows):
        raise SourceChanged(f"source schema changed: {final_url} has a broken row, so part of it may be missing")
    return rows, final_url


def load_sa2_names() -> dict[str, str]:
    with SA2_NAMES_FILE.open(encoding="utf-8", newline="") as handle:
        return {row["sa2_code"]: row["sa2_name"] for row in csv.DictReader(handle)}


def ckan_request(action: str, params: dict[str, Any], timeout: int) -> tuple[dict[str, Any], str]:
    query = urllib.parse.urlencode(params)
    url = CKAN_ACTION + action + ("?" + query if query else "")
    try:
        payload, final_url = fetch_json(url, timeout=timeout)
    except SourceChanged as exc:
        try:  # CKAN sends its reason with a 4xx status
            payload, final_url = json.loads(exc.reply), url
        except ValueError:
            raise exc from None
        if not isinstance(payload, dict) or payload.get("success") is not False:
            raise
    if not isinstance(payload, dict) or not isinstance(payload.get("success"), bool):
        raise SourceChanged(f"source schema changed: CKAN {action} did not say whether it succeeded")
    if not payload["success"]:
        error = payload.get("error")
        kind = error.get("__type") if isinstance(error, dict) else None
        failure = UpstreamUnavailable if kind in CKAN_TEMPORARY else SourceChanged
        raise failure(f"CKAN {action} returned success=false: {error}")
    return payload, final_url


def discover_tenancy_links(timeout: int, query_filter: str) -> list[dict[str, str]]:
    html, _ = fetch_text(TENANCY_DATA_PAGE, timeout=timeout)
    rows: list[dict[str, str]] = []
    seen: set[str] = set()

    for href, text in re.findall(r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', html, re.S | re.I):
        if "assets/Uploads/Tenancy/Rental-bond-data/" not in href:
            continue
        if not re.search(r"\.(csv|zip)(\?|$)", href, re.I):
            continue
        link_text = clean_html(text) or "Untitled"
        if query_filter:
            haystack = norm(" ".join([link_text, href]))
            if query_filter not in haystack:
                continue

        final = href
        if final.startswith("/"):
            final = "https://www.tenancy.govt.nz" + final

        if final in seen:
            continue
        seen.add(final)
        rows.append(
            {
                "name": link_text,
                "url": final,
                "source": "tenancy.govt.nz",
                "category": "direct",
            }
        )

    if not seen and not query_filter:
        raise SourceChanged(f"source schema changed: no rental bond files are linked from {TENANCY_DATA_PAGE}")
    rows.sort(key=lambda row: norm(row["name"]))
    return rows


def link_end_month(name: str) -> str | None:
    """'By region, February 1993 to October 2026' -> '2026-10'."""
    match = re.search(r"\bto\s+([A-Za-z]{3})[a-z]*\s+((?:19|20)\d{2})", name)
    month = MONTH_INDEX.get(match.group(1).lower()) if match else None
    return f"{match.group(2)}-{month:02d}" if match and month else None


def find_current_file(scope: str, timeout: int) -> dict[str, str]:
    """Return the newest file for a scope from the links on the source's index page."""
    pattern = re.compile(TENANCY_BOND_DATASETS[scope]["file_pattern"], re.I)
    links = discover_tenancy_links(timeout=timeout, query_filter="")
    matches = [row for row in links if pattern.search(urllib.parse.urlsplit(row["url"]).path)]
    if not matches:
        raise SourceChanged(f"source schema changed: {TENANCY_DATA_PAGE} no longer links a '{scope}' CSV file")
    if len(matches) > 1:
        dated = [row for row in matches if link_end_month(row["name"])]
        newest = max((link_end_month(row["name"]) for row in dated), default=None)
        matches = [row for row in dated if link_end_month(row["name"]) == newest]
        if len(matches) != 1:
            raise SourceChanged(f"source schema changed: cannot tell which '{scope}' CSV on {TENANCY_DATA_PAGE} is current")
    return matches[0]


def discover_ckan_packages(timeout: int, query: str, limit: int) -> list[dict[str, Any]]:
    payload, _ = ckan_request("package_search", {"q": query, "rows": min(limit, 50)}, timeout=timeout)
    result = payload.get("result")
    if not isinstance(result, dict) or not isinstance(result.get("results"), list):
        raise SourceChanged("source schema changed: CKAN package_search returned no list of results")
    for package in result["results"]:
        resources = package.get("resources") if isinstance(package, dict) else None
        if not isinstance(resources, list) or not all(isinstance(resource, dict) for resource in resources):
            raise SourceChanged("source schema changed: CKAN package_search returned a dataset without a list of resources")
    packages = []

    for package in result["results"]:
        csv_resources = []
        for resource in package.get("resources", []):
            url = (resource.get("url") or "").strip()
            fmt = (resource.get("format") or "").lower()
            if not url:
                continue
            if fmt == "csv" or url.lower().endswith(".csv"):
                csv_resources.append(
                    {
                        "id": resource.get("id"),
                        "name": resource.get("name"),
                        "format": resource.get("format"),
                        "url": url,
                        "last_modified": resource.get("last_modified") or resource.get("created"),
                    }
                )

        packages.append(
            {
                "name": package.get("name"),
                "title": package.get("title"),
                "notes": package.get("notes"),
                "organization": (package.get("organization") or {}).get("title"),
                "package_url": CKAN_BASE + f"/dataset/{package.get('id')}",
                "metadata_modified": package.get("metadata_modified"),
                "source": "data.govt.nz (CKAN)",
                "resource_count": len(package.get("resources", []) or []),
                "csv_resources": csv_resources,
            }
        )

    packages.sort(key=lambda row: norm(row["name"]))
    return packages


def market_rent_url(location: str) -> str:
    return MARKET_RENT_PAGE + "?" + urllib.parse.urlencode({"location": location, "action_doSearchValues": "Find Rent"})


def fetch_market_page(location: str, timeout: int) -> dict[str, Any]:
    """Fetch the public results page and classify it: found, suggestions or none."""
    url = market_rent_url(location)
    page, final_url = fetch_text(url, timeout=timeout)
    if re.search(r"Sorry,\s+no\s+results\s+for", page, re.I):
        return {"state": "none", "source_url": final_url, "suggestions": []}
    start = re.search(r"<div[^>]*\bdata-market-rent-table\b[^>]*>", page, re.I)
    if not start:
        raise SourceChanged(f"source schema changed: no market-rent table in {final_url}")
    table = page[start.end():].split('role="contentinfo"', 1)[0]

    if re.search(r"multiple\s+results\s+for", table, re.I):
        values = [
            clean_html(text)
            for text in re.findall(r'<a[^>]+href="[^"]*[?&]location=[^"]*"[^>]*>(.*?)</a>', table, re.I | re.S)
        ]
        suggestions = [
            {"value": value, "city": value.split(" - ", 1)[0]} for value in dict.fromkeys(values) if " - " in value
        ]
        if not suggestions:
            raise SourceChanged(f"source schema changed: no suggestions could be read from {final_url}")
        return {"state": "suggestions", "source_url": final_url, "suggestions": suggestions}

    rows, meta, period_start = parse_market_rent_table(table)
    if not rows or not meta["area"] or " - " not in meta["area"] or not period_start:
        raise SourceChanged(f"source schema changed: market-rent figures could not be read from {final_url}")
    return {
        "state": "found",
        "source_url": final_url,
        "rows": rows,
        "area": meta["area"],
        "period_label": meta["period_label"],
        "period_start": period_start,
        "summary": parse_market_summary(page),
    }


def parse_market_summary(page: str) -> dict[str, int | None] | None:
    """All-dwellings figures shown above the table."""
    values = {
        label.lower(): as_int(value)
        for label, value in re.findall(
            r'<li[^>]*class="value[^"]*"[^>]*>\s*(Bonds|Lower|Median|Upper)\b.*?<span class="price">([^<]*)</span>',
            page, re.I | re.S,
        )
    }
    if set(values) != {"bonds", "lower", "median", "upper"}:
        return None
    return {
        "bonds": values["bonds"],
        "lower_quartile_rent": values["lower"],
        "median_rent": values["median"],
        "upper_quartile_rent": values["upper"],
    }


def requested_location(area: str | None, city: str | None, suburb: str | None) -> tuple[str | None, str]:
    """Return (city or None, suburb) from the flags."""
    if city or suburb:
        if not city or not suburb:
            raise ValueError("use both --city and --suburb, or provide --area 'City - Suburb'")
        return city.strip(), suburb.strip()
    if not area or not area.strip():
        raise ValueError("provide --area 'City - Suburb' or both --city and --suburb")
    if " - " in area:
        left, right = area.split(" - ", 1)
        return left.strip(), right.strip()
    return None, area.strip()


def fetch_market_rent(city: str | None, suburb: str, timeout: int) -> dict[str, Any]:
    wanted = f"{city} - {suburb}" if city else suburb
    page = fetch_market_page(wanted, timeout)
    if page["state"] == "suggestions":
        exact = [item["value"] for item in page["suggestions"] if norm(item["value"].split(" - ", 1)[1]) == norm(suburb)]
        if city:
            exact = [value for value in exact if norm(value.split(" - ", 1)[0]) == norm(city)]
        if len(exact) != 1:
            sample = "; ".join(item["value"] for item in page["suggestions"][:8])
            raise ValueError(
                f"area '{wanted}' is not one market-rent area ({len(page['suggestions'])} candidates). "
                f"Use --area 'City - Suburb'. Candidates: {sample}"
            )
        city, suburb = exact[0].split(" - ", 1)
        page = fetch_market_page(exact[0], timeout)
    if page["state"] != "found":
        raise ValueError(f"no market-rent results for '{wanted}': unknown area, or the source publishes nothing for it. Try the areas command.")
    # The source ignores the city when it does not match: "Auckland - Karori"
    # returns Karori in Wellington. Never pass that off as the requested place.
    found_city, found_suburb = page["area"].split(" - ", 1)
    if norm(found_suburb) != norm(suburb) or (city and norm(found_city) != norm(city)):
        raise ValueError(f"no market-rent area '{wanted}'; the source answered with '{page['area']}' instead")
    return page


def parse_market_frame(period_text: str | None) -> tuple[str | None, str | None]:
    if not period_text:
        return None, None
    match = re.search(
        r"(\d{2})\s+([A-Za-z]{3})\s+(20\d{2})\s+-\s+(\d{2})\s+([A-Za-z]{3})\s+(20\d{2})",
        period_text,
    )
    if not match:
        return None, None
    start_month = MONTH_INDEX.get(match.group(2).lower()[:3], 0)
    end_month = MONTH_INDEX.get(match.group(5).lower()[:3], 0)
    start = f"{match.group(3)}-{start_month:02d}" if start_month else None
    end = f"{match.group(6)}-{end_month:02d}" if end_month else None
    return start, end


def parse_market_rent_table(table_html: str) -> tuple[list[dict[str, Any]], dict[str, str | None], str | None]:
    heading = re.search(r"<h5>(.*?)<span class=\"search_details\">([^<]+)</span></h5>", table_html, re.I | re.S)
    area = clean_html(heading.group(1)) if heading else None
    period_label = clean_html(heading.group(2)) if heading else None
    period_start, period_end = parse_market_frame(period_label)

    rows: list[dict[str, Any]] = []
    section_headers = list(
        re.finditer(
            r'<td[^>]*class="head_type"[^>]*>\s*<h5>(.*?)</h5>\s*</td>',
            table_html,
            re.I | re.S,
        )
    )

    if not section_headers:
        return rows, {"area": area, "period_label": period_label}, period_start

    for i, header in enumerate(section_headers):
        property_type = clean_html(header.group(1))
        section_start = header.end()
        section_end = section_headers[i + 1].start() if i + 1 < len(section_headers) else len(table_html)
        section = table_html[section_start:section_end]

        for row_html in re.finditer(r"<tr[^>]*>(.*?)</tr>", section, re.I | re.S):
            columns = [
                clean_html(cell)
                for cell in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row_html.group(1), re.I | re.S)
            ]
            if len(columns) != 5:
                continue
            size, active, lower, median, upper = columns
            if not re.search(r"\d", size):
                continue
            if norm(size) in {"size", "active bonds"}:
                continue
            rows.append(
                {
                    "area": area,
                    "property_type": property_type,
                    "size": size,
                    "active_bonds": as_int(active),
                    "lower_quartile_rent": as_money(lower),
                    "median_rent": as_money(median),
                    "upper_quartile_rent": as_money(upper),
                    "period_start": period_start,
                    "period_end": period_end,
                }
            )

    return rows, {"area": area, "period_label": period_label}, period_start


def parse_bedrooms(value: str | None) -> tuple[int, bool] | None:
    if not value:
        return None
    match = re.fullmatch(r"(\d+)\s*(\+)?(?:\s*bedrooms?)?", norm(value))
    if not match:
        return None
    return int(match.group(1)), bool(match.group(2))


def parse_bedrooms_arg(value: str) -> tuple[int, bool]:
    parsed = parse_bedrooms(value)
    if not parsed:
        raise ValueError("--bedrooms must be N or N+ (for example: 2 or 3+)")
    return parsed


def match_bedrooms(size: str, target: tuple[int, bool]) -> bool:
    parsed = parse_bedrooms(size)
    if not parsed:
        return False
    row_n, row_plus = parsed
    target_n, target_plus = target
    if target_plus:
        return row_n >= target_n
    return row_n == target_n and not row_plus


def pools_bedrooms(size: str, target: tuple[int, bool]) -> bool:
    """Whether a row such as "5+ bedrooms" covers the size asked for, but mixes it with other sizes."""
    parsed = parse_bedrooms(size)
    return bool(parsed and parsed[1] and parsed[0] <= target[0] and not match_bedrooms(size, target))


def match_property_type(value: str) -> str:
    """Exact type first, so 'house' does not also return 'Boarding House'."""
    exact = [name for name in KNOWN_PROPERTY_TYPES if norm(name) == norm(value)]
    partial = [name for name in KNOWN_PROPERTY_TYPES if norm(value) and norm(value) in norm(name)]
    if len(exact or partial) != 1:
        raise ValueError(f"unknown property type '{value}'. Use one of: {', '.join(KNOWN_PROPERTY_TYPES)}")
    return (exact or partial)[0]


def emit(payload: dict[str, Any], as_json: bool, render) -> None:
    if as_json:
        print(json.dumps(payload, sort_keys=True, indent=2))
    else:
        render(payload)


def cmd_datasets(args: argparse.Namespace) -> dict[str, Any]:
    filter_value = norm(args.query)
    direct = discover_tenancy_links(timeout=args.timeout, query_filter=filter_value)
    ckan_error = None
    try:
        ckan = discover_ckan_packages(timeout=args.timeout, query="rental bond data", limit=args.limit)
    except UpstreamUnavailable as exc:
        ckan, ckan_error = [], {"error": exc.error, "message": str(exc)}

    return {
        "kind": "tenancy_bond_datasets",
        "source": {
            "name": SOURCE_NAME,
            "tenancy_data_page": TENANCY_DATA_PAGE,
            "ckan_search": CKAN_BASE + "/api/3/action/package_search",
        },
        "generated_at": now_iso(),
        "query": args.query,
        "tenancy_asset_datasets": direct,
        "ckan_packages": ckan,
        "tenancy_asset_count": len(direct),
        "ckan_count": None if ckan_error else len(ckan),
        "ckan_error": ckan_error,
        "complete": ckan_error is None,
    }


def cmd_areas(args: argparse.Namespace) -> dict[str, Any]:
    query = args.query.strip()
    if len(query) < 2:
        raise ValueError("--query needs at least 2 characters")
    page = fetch_market_page(query, args.timeout)
    if page["state"] == "found":
        suggestions = [{"value": page["area"], "city": page["area"].split(" - ", 1)[0]}]
    else:
        suggestions = page["suggestions"]
    suggestions = sorted(suggestions, key=lambda item: norm(item["value"]))
    if args.city:
        suggestions = [item for item in suggestions if norm(item["city"]) == norm(args.city)]
    matched = len(suggestions)
    if args.limit and args.limit > 0:
        suggestions = suggestions[:args.limit]

    return {
        "kind": "tenancy_market_rent_areas",
        "source": "tenancy.govt.nz",
        "source_url": page["source_url"],
        "generated_at": now_iso(),
        "query": args.query,
        "matched": matched,
        "truncated": len(suggestions) < matched,
        "count": len(suggestions),
        "areas": suggestions,
    }


def parse_dataset_time_frame(value: Any) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    ym = parse_year_month(text[:7])
    if ym:
        return ym
    match = re.fullmatch(r"(\d{1,2})/(\d{1,2})/((?:19|20)\d{2})", text)
    if match:
        _day, month, year = match.groups()
        return f"{year}-{int(month):02d}"
    return text[:7]


def bond_row_location(row: dict[str, Any], scope: str, sa2_names: dict[str, str]) -> str:
    if scope != "quarter":
        return (row.get("Location") or "").strip()
    loc_id = (row.get("Location Id") or "").strip()
    if loc_id == "-99":
        return "All"
    if loc_id.upper() == "NULL":
        return "Unknown"
    return sa2_names.get(loc_id, loc_id)


def match_bond_area(wanted: str, location: str, row: dict[str, Any]) -> bool:
    if re.fullmatch(r"-?\d+", wanted):
        return (row.get("Location Id") or "").strip() == wanted
    if norm(wanted) == "all":  # the national rows, not every place with "all" in its name
        return norm(location) == "all"
    return norm(wanted) in norm(location)


def is_default_bond_row(row: dict[str, Any], scope: str) -> bool:
    if scope == "quarter":
        return (row.get("Location Id") or "").strip() == "-99" and norm(row.get("Dwelling Type")) == "all"
    return norm(row.get("Location")) == "all"

def month_ranges(months: list[int], step: int = 1, most: int | None = 12) -> str:
    """Months counted from year 0, as "2020-03, 2020-05 to 2020-08", with at most this many ranges."""
    runs: list[list[int]] = []
    for value in months:
        if runs and value == runs[-1][1] + step:
            runs[-1][1] = value
        else:
            runs.append([value, value])
    text = [" to ".join(f"{m // 12}-{m % 12 + 1:02d}" for m in dict.fromkeys(run)) for run in runs]
    return ", ".join(text[:most]) + (f" and {len(text) - most} more gaps" if most and len(text) > most else "")


def cmd_bonds(args: argparse.Namespace) -> dict[str, Any]:
    from_ = parse_year_month(args.from_)
    to_ = parse_year_month(args.to)
    if args.from_ and not from_:
        raise ValueError("--from must be YYYY-MM")
    if args.to and not to_:
        raise ValueError("--to must be YYYY-MM")

    if from_ and to_ and from_ > to_:
        raise ValueError("--from must not be after --to")
    if args.area is not None and not args.area.strip():
        raise ValueError("--area must not be empty")

    quarter = args.scope == "quarter"
    dataset = TENANCY_BOND_DATASETS[args.scope]
    current = find_current_file(args.scope, args.timeout)
    rows, source_url = fetch_csv_rows(current["url"], args.timeout, QUARTER_COLUMNS if quarter else MONTHLY_COLUMNS)
    sa2_names = load_sa2_names() if quarter else {}

    periods = [parse_dataset_time_frame(row.get("Time Frame") or row.get("TimeFrame")) for row in rows]
    bad = next((value for value in periods if not parse_year_month(value)), None)
    if bad is not None:
        raise SourceChanged(f"source schema changed: unreadable period '{bad}' in {source_url}")
    first_period, last_period = min(periods), max(periods)
    warnings = [SUPPRESSION_NOTE]
    promised = link_end_month(current["name"])
    if promised and promised != last_period:
        warnings.append(f"The source page says this file runs to {promised}, but its latest rows are for {last_period}.")
    today = datetime.now(timezone.utc)
    age = today.year * 12 + today.month - int(last_period[:4]) * 12 - int(last_period[5:])
    if age > STALE_AFTER_MONTHS:
        warnings.append(f"Stale: the newest rows are for {last_period}, {age} months ago. The source normally updates monthly or quarterly.")
    def number(label: str) -> int:
        return int(label[:4]) * 12 + int(label[5:]) - 1

    # A quarterly row is labelled with its first month but covers three.
    def covers_to(label: str) -> str:
        month = int(label[:4]) * 12 + int(label[5:]) - 1 + (2 if quarter else 0)
        return f"{month // 12}-{month % 12 + 1:02d}"

    last_month = covers_to(last_period)
    if (from_ and from_ > last_month) or (to_ and to_ < first_period):
        raise ValueError(f"invalid period: the current '{args.scope}' file covers {first_period} to {last_month} only")
    if from_ and from_ < first_period:
        warnings.append(f"Partial: this file starts at {first_period}, so nothing earlier than that is included."
                        + (" The source page links the 1993 to 2019 quarterly file as a ZIP." if quarter else ""))
    if to_ and to_ > last_month:
        warnings.append(f"Partial: this file ends at {last_month}, so nothing later than that is included.")

    held: dict[str, set[int]] = {}  # every matching area, with the periods it has, so one with none is still named
    filtered: list[dict[str, Any]] = []
    for row, time_frame in zip(rows, periods):
        location = bond_row_location(row, args.scope, sa2_names)
        if args.area:
            if not match_bond_area(args.area.strip(), location, row):
                continue
        elif not is_default_bond_row(row, args.scope):
            # default to all-row trend for manageable output
            continue
        found = held.setdefault(location, set())
        if from_ and covers_to(time_frame) < from_:
            continue
        if to_ and time_frame > to_:
            continue

        found.add(number(time_frame))
        location_id = (row.get("Location Id") or "").strip()
        filtered.append(
            {
                "time_frame": time_frame,
                "location_id": location_id,
                "location": location,
                "location_named": not quarter or location_id in sa2_names or location_id in {"-99", "NULL"},
                "dwelling_type": (row.get("Dwelling Type") or "").strip() or None,
                "number_of_beds": as_int(row.get("Number Of Beds")),
                "bedrooms": (row.get("Number Of Beds") or "").strip() or None,
                "lodged_bonds": as_int(row.get("Lodged Bonds") or row.get("Total Bonds")),
                "total_bonds": as_int(row.get("Total Bonds") or row.get("Lodged Bonds")),
                "active_bonds": as_int(row.get("Active Bonds")),
                "closed_bonds": as_int(row.get("Closed Bonds")),
                "median_rent": as_money(row.get("Median Rent")),
                "geometric_mean_rent": as_money(row.get("Geometric Mean Rent")),
                "upper_quartile_rent": as_money(row.get("Upper Quartile Rent")),
                "lower_quartile_rent": as_money(row.get("Lower Quartile Rent")),
            }
        )

    if args.area and not held:
        hint = "SA2 names such as 'Avondale Central (Auckland)', or a six-digit SA2 code" if quarter else "council or region names"
        raise ValueError(f"unknown area '{args.area}': nothing in the '{args.scope}' file matches it. It uses {hint}.")
    if quarter and any((from_ and row["time_frame"] < from_) or (to_ and covers_to(row["time_frame"]) > to_) for row in filtered):
        warnings.append("Each quarterly row covers three months from its time_frame, so the first or last row here includes months outside the range asked for. There are no monthly figures in this file.")
    if not filtered:
        warnings.append("The area exists in this file but has no rows for the requested period; the source suppresses small counts.")
    step = 3 if quarter else 1
    wanted = [m for m in range(number(first_period), number(last_period) + 1, step)
              if not (from_ and m + step - 1 < number(from_)) and not (to_ and m > number(to_))]
    empty = sorted(place for place, found in held.items() if not found)
    if empty:
        # Every name, however many: a place left out here would look as if it had been answered.
        warnings.append(f"INCOMPLETE: the source has no row in the period asked for, for {len(empty)} of the {len(held)} matching areas: {'; '.join(empty)}. That does not mean no bonds.")
    missing_by_area = {place: missing for place, found in held.items() if (missing := [m for m in wanted if m not in found])}
    gaps = {place: missing for place, missing in missing_by_area.items() if held[place]}
    for place, missing in list(gaps.items())[:10]:
        warnings.append(f"INCOMPLETE: the source has no row for {place} for {len(missing)} of the {len(wanted)} periods asked for: {month_ranges(missing, step)}. That does not mean no bonds.")
    if len(gaps) > 10:
        warnings.append(f"INCOMPLETE: {len(gaps) - 10} more areas also have periods with no row; areas_with_missing_periods in the JSON lists them all.")
    if any(row["bedrooms"] == "1" for row in filtered):
        warnings.append(ONE_BEDROOM_WARNING)
    if any(not row["location_named"] for row in filtered):
        warnings.append("Some area codes are not in the 2018 SA2 name list, so the code is shown instead of a name.")

    filtered.sort(key=lambda row: row["time_frame"])
    matched = len(filtered)

    if args.limit and args.limit > 0:
        filtered = filtered[: args.limit]

    return {
        "kind": "tenancy_bond_series",
        "source": SOURCE_NAME,
        "source_url": source_url,
        "scope": args.scope,
        "source_page": TENANCY_DATA_PAGE,
        "label": dataset["label"],
        "period_unit": dataset["period_unit"],
        "rent_unit": RENT_UNIT,
        "licence": LICENCE,
        "file_covers": {"from": first_period, "to": last_month},
        "latest_data": last_period,
        "generated_at": now_iso(),
        "from": from_,
        "to": to_,
        "requested_area": args.area,
        "matched": matched,
        "truncated": len(filtered) < matched,
        "areas_with_missing_periods": {place: month_ranges(missing, step, None) for place, missing in sorted(missing_by_area.items())},
        "warnings": warnings,
        "returned": len(filtered),
        "records": filtered,
    }


def cmd_market_rent(args: argparse.Namespace) -> dict[str, Any]:
    city, suburb = requested_location(args.area, args.city, args.suburb)
    bedrooms = parse_bedrooms_arg(args.bedrooms) if args.bedrooms else None
    period = parse_year_month(args.period) if args.period else None
    property_type = match_property_type(args.property_type) if args.property_type else None

    page = fetch_market_rent(city, suburb, args.timeout)
    found_city, found_suburb = page["area"].split(" - ", 1)
    if period and period != page["period_start"]:
        raise ValueError(
            f"invalid period {period}: the source only publishes its current six-month window, {page['period_label']}. "
            "Use the bonds command for history."
        )

    of_type = [row for row in page["rows"] if not property_type or norm(row["property_type"]) == norm(property_type)]
    filtered = [row for row in of_type if not bedrooms or match_bedrooms(row["size"], bedrooms)]
    warnings = []
    if not filtered:
        offered = "; ".join(f"{row['property_type']} {row['size']}" for row in page["rows"])
        warnings.append(f"The source publishes no figure for that combination here. It has: {offered}.")
    pooled = [row for row in of_type if bedrooms and pools_bedrooms(row["size"], bedrooms)]
    if pooled:
        sizes = "; ".join(f"{row['property_type']} {row['size']}" for row in pooled)
        ask = " or ".join(sorted({f"--bedrooms {parse_bedrooms(row['size'])[0]}+" for row in pooled}))
        warnings.append(f"The source has no separate figure for {args.bedrooms.strip()} bedrooms in: {sizes}. That row pools several sizes and is left out here. Use {ask} to see it.")
    if any((parse_bedrooms(row["size"]) or (0,))[0] == 1 for row in filtered):
        warnings.append(ONE_BEDROOM_WARNING)

    return {
        "kind": "tenancy_market_rent",
        "source": SOURCE_NAME,
        "source_url": page["source_url"],
        "generated_at": now_iso(),
        "latest_data": page["period_label"],
        "rent_unit": RENT_UNIT,
        "warnings": warnings,
        "area": {
            "city": found_city,
            "suburb": found_suburb,
            "label": page["area"],
        },
        "requested": {
            "area": args.area,
            "property_type": args.property_type,
            "bedrooms": args.bedrooms,
            "period": args.period,
        },
        "finder": {
            "raw": page["period_label"],
            "period": page["period_start"],
        },
        "all_dwellings": page["summary"],
        "returned": len(filtered),
        "records": filtered,
    }


def print_warnings(payload: dict[str, Any]) -> None:
    for warning in payload.get("warnings", []):
        print(f"note: {warning}")


def render_human(payload: dict[str, Any]) -> None:
    kind = payload.get("kind")

    if kind == "tenancy_bond_datasets":
        print(f"Source: {payload['source']['name']}")
        print(f"Direct assets: {payload['tenancy_asset_count']}")
        for row in payload.get("tenancy_asset_datasets", []):
            print(f"- {row['name']}: {row['url']}")
        if payload["ckan_error"]:
            print(f"CKAN packages: unknown ({payload['ckan_error']['message']})")
        else:
            print(f"CKAN packages: {payload['ckan_count']}")
        return

    if kind == "tenancy_market_rent_areas":
        print(f"Areas matching '{payload['query']}': {payload['count']}")
        for row in payload.get("areas", []):
            print(f"- {row['value']}")
        return

    if kind == "tenancy_bond_series":
        print(f"source_url: {payload['source_url']}")
        print(f"retrieved: {payload['generated_at']}  data to: {payload['file_covers']['to']}  rents: {payload['rent_unit']}")
        if payload["scope"] == "quarter":
            print("each row is a quarter, shown by its first month")
        print(f"returned: {payload['returned']} of {payload['matched']}")
        for row in payload.get("records", []):
            kind_text = f" {row['dwelling_type']}, bedrooms {row['bedrooms']}" if row["dwelling_type"] else ""
            print(
                f"{row['time_frame']} {row['location']}{kind_text}: median rent={row['median_rent']} "
                f"active={row['active_bonds']} lodged={row['lodged_bonds']} closed={row['closed_bonds']}"
            )
        print_warnings(payload)
        return

    if kind == "tenancy_market_rent":
        print(f"area: {payload['area']['city']} - {payload['area']['suburb']}")
        print(f"source_url: {payload['source_url']}")
        print(f"retrieved: {payload['generated_at']}  period: {payload['latest_data']}  rents: {payload['rent_unit']}")
        print(f"returned: {payload['returned']}")
        for row in payload.get("records", []):
            print(
                f"{row['property_type']} | {row['size']} | "
                f"active={row['active_bonds']} median={row['median_rent']} "
                f"lower={row['lower_quartile_rent']} upper={row['upper_quartile_rent']}"
            )
        print_warnings(payload)
        return

    print(json.dumps(payload, indent=2, sort_keys=True))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Query MBIE / Tenancy Services rental bond and market rent data")
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT, help="network timeout seconds")

    sub = parser.add_subparsers(dest="command", required=True)

    datasets = sub.add_parser("datasets", help="discover Tenancy bond release URLs and CKAN resources")
    datasets.add_argument("--query", default="", help="optional query filter")
    datasets.add_argument("--limit", type=int, default=20, help="max CKAN package rows")
    datasets.add_argument("--json", action="store_true", help="emit JSON")
    datasets.set_defaults(func=cmd_datasets)

    areas = sub.add_parser("areas", help="discover city and suburb values for market-rent")
    areas.add_argument("--query", default="au", help="place name to search for")
    areas.add_argument("--city", help="optional city filter")
    areas.add_argument("--limit", type=int, default=60, help="max suggestions")
    areas.add_argument("--json", action="store_true", help="emit JSON")
    areas.set_defaults(func=cmd_areas)

    bonds = sub.add_parser("bonds", help="query monthly/quarterly tenancy bond series")
    bonds.add_argument("--from", dest="from_", help="start month YYYY-MM")
    bonds.add_argument("--to", help="end month YYYY-MM")
    bonds.add_argument("--area", help="area name to match (council, region or SA2 suburb), or an exact area code; 'All' is the national figure")
    bonds.add_argument("--scope", choices=["tla", "region", "quarter"], default="tla", help="dataset scope")
    bonds.add_argument("--limit", type=int, default=0, help="max rows (0 = all)")
    bonds.add_argument("--json", action="store_true", help="emit JSON")
    bonds.set_defaults(func=cmd_bonds)

    market = sub.add_parser("market-rent", help="query market-rent rows by suburb")
    market.add_argument("--area", help="area (preferred: 'City - Suburb'); alternatively use --city and --suburb")
    market.add_argument("--city", help="optional city override")
    market.add_argument("--suburb", help="optional suburb override")
    market.add_argument("--property-type", dest="property_type", help="filter property type")
    market.add_argument("--bedrooms", help="filter bedroom size, e.g. 1 or 3+")
    market.add_argument("--period", help="check the published window starts in YYYY-MM")
    market.add_argument("--json", action="store_true", help="emit JSON")
    market.set_defaults(func=cmd_market_rent)

    args = parser.parse_args(argv)

    if args.timeout <= 0:
        die("--timeout must be > 0")
    if args.timeout > MAX_TIMEOUT:
        args.timeout = MAX_TIMEOUT

    try:
        if args.command == "market-rent" and args.period and not parse_year_month(args.period):
            raise ValueError("--period must be YYYY-MM")
        payload = args.func(args)
    except (UpstreamUnavailable, ValueError) as exc:
        upstream = isinstance(exc, UpstreamUnavailable)
        error, code = (exc.error, exc.exit_code) if upstream else ("invalid_input", 2)
        if args.json:
            print(json.dumps({"error": error, "message": str(exc)}, indent=2, sort_keys=True))
        else:
            print(f"rental-bond-nz: {error}: {exc}", file=sys.stderr)
        return code
    emit(payload, args.json, render_human)
    return 0


if __name__ == "__main__":
    sys.exit(main())
