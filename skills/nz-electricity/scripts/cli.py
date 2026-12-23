#!/usr/bin/env python3
"""NZ electricity public-data CLI.

Read-only stdlib wrapper around public electricity JSON feeds and EMI CSV datasets.
No login, private API key, browser automation, cache, or data mutation.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import functools
import http.client
import io
import json
import math
import re
import statistics
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from typing import Any, Callable, Iterable

import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from provenance import error_envelope, provenance, result_envelope  # noqa: E402

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "lib"))
import json_reply  # noqa: E402
import nzfetch  # noqa: E402
import nztime  # noqa: E402
import retail  # noqa: E402

EM6_BASE = "https://api.em6.co.nz/ords/em6/data_api"
EM6_STALE_HOURS = 2
EMI_DATASETS = "https://www.emi.ea.govt.nz/Wholesale/Datasets"
EMI_FINAL_PRICES = EMI_DATASETS + "/DispatchAndPricing/FinalEnergyPrices"
EMI_GENERATION_MD = EMI_DATASETS + "/Generation/Generation_MD"
EMI_DEMAND_REPORT = "https://www.emi.ea.govt.nz/Wholesale/Download/DataReport/CSV/W_GD_C"
EMI_DG_REPORT = "https://www.emi.ea.govt.nz/Retail/Download/DataReport/CSV/GUEHMT"
EMI_DG_REPORT_PAGE = "https://www.emi.ea.govt.nz/retail/Reports/guehmt"
EA_ENERGY_MARGIN_DASHBOARD = "https://www.ea.govt.nz/data-and-insights/charts-and-dashboards/energy-margin/"
EA_ENERGY_MARGIN_ARTICLE = "https://www.ea.govt.nz/news/eye-on-electricity/gentailer-energy-margins-in-2024/"
TABLEAU_ENERGY_MARGIN_VIEW = "https://public.tableau.com/views/Energymargin/Energymargin?:showVizHome=no&:embed=y&:display_count=n&:origin=viz_share_link"
TABLEAU_ENERGY_MARGIN_PROFILE_API = "https://public.tableau.com/profile/api/single_workbook/Energymargin"
TABLEAU_ENERGY_MARGIN_VIZQL = (
    "https://public.tableau.com/vizql/w/Energymargin/v/Energymargin/startSession/viewing"
    "?%3AshowVizHome=no&%3Aembed=y&%3Adisplay_count=n&%3Aorigin=viz_share_link&%3Aredirect=auth"
)
EA_ENERGY_MARGIN_PROJECT = "https://www.ea.govt.nz/projects/all/energy-margin-information/"

# When the exact per-company split cannot be fetched, point the caller at the
# official surfaces that DO carry per-company or aggregate data. These were
# confirmed reachable on 2026-07-09; see issue #172 for the full source hunt.
ENERGY_MARGIN_GUIDANCE = (
    "The exact official per-company energy-margin dollars for July-December 2024 are not "
    "machine-retrievable: they existed only in an interactive Tableau dashboard that the "
    "Electricity Authority has since removed (it was never archived), and the ongoing collection "
    "from 5 July 2026 (clause 2.16 of the Code) publishes AGGREGATED, averaged monthly data only, "
    "never a per-company split. Do not reconstruct the split from prices and volumes and present it "
    "as the EA figure, and do not treat third-party preserved chart copies as an official source. "
    "For per-company detail, use the official alternatives below (different but related metrics)."
)

# Official EA aggregate the Authority published in durable form (article text).
ENERGY_MARGIN_AGGREGATE = {
    "metric": "energy margin, all gentailers combined",
    "period": "2024-07 to 2024-12",
    "scope": "Contact, Genesis, Mercury, Meridian, Manawa, Nova (combined; not split by company)",
    "weekly_range_million_nzd": [60, 95],
    "weekly_average_million_nzd": 76,
    "source": "Electricity Authority, 'Gentailer energy margins in 2024'",
    "source_url": EA_ENERGY_MARGIN_ARTICLE,
}

# Reference values and pointers that ARE official and per-company. Figures are the
# EA's own published values (article text) — included to point callers at the right
# metric/source, not as a substitute for the removed per-company energy-margin split.
ENERGY_MARGIN_ALTERNATIVES = [
    {
        "what": "EA per-company net profit (weekly average, Jul-Dec 2024)",
        "metric": "net profit (not energy margin)",
        "reference_values_million_nzd": {
            "Meridian": -4.65,
            "Genesis": 3.6,
            "Mercury": -2.58,
            "Contact": 5.46,
        },
        "note": (
            "Official EA-published per-company figures. Net profit, not energy margin, and covers "
            "only the four listed gentailers (not Manawa/Nova). Closest official per-company number."
        ),
        "source_url": EA_ENERGY_MARGIN_ARTICLE,
    },
    {
        "what": "Gentailer interim/annual reports (segment financials)",
        "metric": "segment EBITDAF, generation volumes, wholesale/retail revenue",
        "note": (
            "Auditable per-company financials the EA links to directly. Different framing from the "
            "EA energy margin, but the underlying official source of company profitability."
        ),
        "source_urls": {
            "Genesis": "https://media.genesisenergy.co.nz/genesis/investor/2025/fy25_genesis_interim_report.pdf",
            "Mercury": "https://www.mercury.co.nz/-/media/project/mercury/mercury/pdfs-other/investor-relations/2025/mercury_interim_report_2025.pdf",
            "Meridian": "https://www.meridianenergy.co.nz/public/Investors/Reports-and-presentations/Interim-results-and-reports/2025/Media-Announcement.pdf",
            "Contact": "https://contact.co.nz/aboutus/investor-centre/reports-and-presentations",
        },
    },
    {
        "what": "EA retail gross margin dashboard + NZIER retail-margin disclosure",
        "metric": "retail gross margin (retail side, not generation-side energy margin)",
        "note": "Per-company retail margins; complements the generation-side energy margin.",
        "source_urls": {
            "EA retail gross margin": "https://www.ea.govt.nz/data-and-insights/charts-and-dashboards/retail-gross-margin/",
            "NZIER report (June 2024)": "https://www.nzier.org.nz/hubfs/Public%20Publications/Client%20reports/Gentailer%20retail%20margin%20disclosure%20report%20June%202024.pdf",
        },
    },
    {
        "what": "Future EA aggregate energy-margin release (from 5 July 2026)",
        "metric": "aggregated, averaged energy margin, monthly",
        "note": (
            "New clause 2.16 collection. Machine-readable once published, but aggregate-only — it will "
            "not restore the per-company split. Wire it in here when it goes live."
        ),
        "source_url": EA_ENERGY_MARGIN_PROJECT,
    },
    {
        "what": "EA datasets & tools/APIs hubs (raw wholesale data)",
        "metric": "generation output, dispatch/final energy prices (inputs, not margins)",
        "note": (
            "Use the skill's own 'generation' and 'prices' commands, or these hubs, only if you must "
            "derive an estimate — label any derivation clearly as unofficial."
        ),
        "source_urls": {
            "Datasets": "https://www.ea.govt.nz/data-and-insights/datasets/",
            "Tools & APIs": "https://www.ea.govt.nz/data-and-insights/tools-and-apis/",
        },
    },
]
UA = "nz-electricity-skill/1.0 (+https://github.com/thecolab-ai/.skills)"

# EMI public solar-installation snapshots. These are not the GUEHMT dg-* series.
SOLAR_BLOB_HOST = "emidatasets.blob.core.windows.net"
SOLAR_REGION_URL = (
    "https://emidatasets.blob.core.windows.net/publicdata/Datasets/Retail/"
    "SolarInstallations/SolarInstallationsByRegion.csv"
)
SOLAR_STREET_URL = (
    "https://emidatasets.blob.core.windows.net/publicdata/Datasets/Retail/"
    "SolarInstallations/SolarInstallationsByStreet.csv"
)
SOLAR_PUBLISHER = "Electricity Authority"
SOLAR_LICENCE = "CC-BY-4.0"
SOLAR_SUPPRESSED = "3 or less"
SOLAR_HOSTS = (SOLAR_BLOB_HOST,)
SOLAR_REGION_MAX_BYTES = 262_144
SOLAR_STREET_MAX_BYTES = 6_000_000
SOLAR_REGION_MAX_ROWS = 5_000
SOLAR_STREET_MAX_ROWS = 100_000
SOLAR_STREET_DEFAULT_LIMIT = 20
SOLAR_STREET_MAX_LIMIT = 100
SOLAR_REGION_TIMEOUT = 20
SOLAR_STREET_TIMEOUT = 45
SOLAR_SEGMENTS = ("Res", "Bus", "All")
SOLAR_SEGMENT_ALIASES = {
    "res": "Res",
    "residential": "Res",
    "bus": "Bus",
    "business": "Bus",
    "all": "All",
}
SOLAR_REGION_COLUMNS = (
    "RegionType",
    "RegionCode",
    "Region",
    "MarketSegment",
    "ICPs",
    "GenerationCapacityKilowattsAvg",
    "GenerationCapacityKilowattsSum",
)
SOLAR_STREET_COLUMNS = (
    "StatisticalArea2Code",
    "StatisticalArea2Name",
    "PhysicalAddressStreet",
    "MarketSegment",
    "ICPs",
    "GenerationCapacityKilowattsAvg",
    "GenerationCapacityKilowattsSum",
)
SOLAR_UNITS = (
    "ICP counts are installation counts. Generation capacity is kilowatts, not megawatts."
)
SOLAR_SUPPRESSION_NOTE = (
    'Values published as "3 or less" are left as that literal text and are not converted to the number 3.'
)

REGION_ALIASES = {
    "northland": 1,
    "auckland": 2,
    "hamilton": 3,
    "edgecumbe": 4,
    "hawkes bay": 5,
    "hawkesbay": 5,
    "taranaki": 6,
    "bunnythorpe": 7,
    "wellington": 8,
    "nelson": 9,
    "christchurch": 10,
    "canterbury": 11,
    "west coast": 12,
    "westcoast": 12,
    "otago": 13,
    "southland": 14,
}

FUEL_ALIASES = {
    "hydro": "Hydro",
    "wind": "Wind",
    "geothermal": "Geothermal",
    "gas": "Gas",
    "coal": "Coal",
    "diesel": "Diesel",
    "biogas": "Biogas",
    "solar": "Solar",
    "wood": "Wood",
    "battery": "Battery",
    "cogen": "Cogen",
    "co-generation": "Cogen",
}

# EMI's generation files name the same fuel or technology differently from one plant to the next.
GENERATION_CODES = {
    "geo": "Geothermal",
    "hyd": "Hydro",
    "win": "Wind",
    "onw": "Wind",
    "sol": "Solar",
    "pv": "Solar",
    "ele": "Battery",
    "bat": "Battery",
    "thrml": "Thermal",
}

DEMAND_REGION_ALIASES = {
    "nz": ("NZ", "NZ"),
    "new zealand": ("NZ", "NZ"),
    "uni": ("ZONE", "UNI"),
    "upper north island": ("ZONE", "UNI"),
    "cni": ("ZONE", "CNI"),
    "central north island": ("ZONE", "CNI"),
    "lni": ("ZONE", "LNI"),
    "lower north island": ("ZONE", "LNI"),
    "usi": ("ZONE", "USI"),
    "upper south island": ("ZONE", "USI"),
    "lsi": ("ZONE", "LSI"),
    "lower south island": ("ZONE", "LSI"),
}

DG_CAVEATS = [
    "Market segment breakdowns are not mutually exclusive; do not sum segments as unique ICP counts.",
    "Solar+Batteries and Wind+Batteries registry categories were added in November 2023; Solar and Other series can show category-change spikes around that period.",
    "Values are derived from registry Fuel Type and Generation Capacity fields populated by distributors.",
]

DG_FUEL_ALIASES = {
    "all": "All_Total",
    "all-total": "All_Total",
    "all_total": "All_Total",
    "all combined": "All_Total",
    "battery-standalone": "standalone batt",
    "standalone-battery": "standalone batt",
    "standalone batt": "standalone batt",
    "battery-ev": "electric vehicl",
    "ev-battery": "electric vehicl",
    "electric vehicl": "electric vehicl",
    "bio-mass": "bio-mass",
    "biomass": "bio-mass",
    "fresh-water": "fresh water",
    "fresh water": "fresh water",
    "geothermal": "geothermal",
    "industrial-processes": "industrial proc",
    "industrial proc": "industrial proc",
    "liquid-fuel": "liquid fuel",
    "liquid fuel": "liquid fuel",
    "natural-gas": "natural gas",
    "natural gas": "natural gas",
    "solar": "solar",
    "solar-without-battery": "solar",
    "solarplusbattery": "solarplusbattery",
    "solar-with-battery": "solarplusbattery",
    "solar_all": "solar_all",
    "solar-all": "solar_all",
    "tidal": "tidal",
    "wind": "wind",
    "other": "other",
    "undefined": "undefined",
}

DG_MARKET_SEGMENT_ALIASES = {
    "all": "All",
    "all-icps": "All",
    "all icps": "All",
    "res": "Res",
    "residential": "Res",
    "sme": "SME",
    "small-medium-enterprises": "SME",
    "small medium enterprises": "SME",
    "com": "Com",
    "commercial": "Com",
    "ind": "Ind",
    "industrial": "Ind",
}

DG_CAPACITY_ALIASES = {
    "all": "All_Total",
    "all-total": "All_Total",
    "all_total": "All_Total",
    "all-combined": "All_Total",
    "all combined": "All_Total",
    "small": "Small",
    "less-than-10kw": "Small",
    "less-than-or-equal-10kw": "Small",
    "<=10kw": "Small",
    "large": "Large",
    "more-than-10kw": "Large",
    ">10kw": "Large",
}

DG_REGION_TYPE_ALIASES = {
    "nz": "NZ",
    "new-zealand": "NZ",
    "new zealand": "NZ",
    "island": "ISLAND_1",
    "zone": "ZONE",
    "main-centre": "MAIN_CENTRE",
    "main-centres": "MAIN_CENTRE",
    "main centre": "MAIN_CENTRE",
    "main centres": "MAIN_CENTRE",
    "regional-council": "REG_COUNCIL",
    "regional council": "REG_COUNCIL",
    "network-reporting-region": "NWK_REPORTING_REGION_DIST",
    "network reporting region": "NWK_REPORTING_REGION_DIST",
    "network-participant": "NWKP",
    "network participant": "NWKP",
    "root-nsp": "NSP_ROOT",
    "root nsp": "NSP_ROOT",
    "nsp-root": "NSP_ROOT",
    "nsp root": "NSP_ROOT",
}

ENERGY_MARGIN_COMPANIES = {
    "contact": "Contact",
    "genesis": "Genesis",
    "manawa": "Manawa",
    "mercury": "Mercury",
    "meridian": "Meridian",
    "nova": "Nova",
}


def die(message: str, code: int = 1) -> None:
    print(f"nz-electricity: {message}", file=sys.stderr)
    raise SystemExit(code)


def request(
    url: str,
    timeout: int = 30,
    *,
    accept: str = "*/*",
    headers: dict[str, str] | None = None,
    data: bytes | None = None,
    method: str | None = None,
) -> tuple[bytes, str]:
    """Fetch *url* via the shared nzfetch helper (browser UA + proxy retry on a
    bot-block). Returns (body_bytes, final_url); raises nzfetch.Blocked /
    nzfetch.FetchError, which callers map to their own die/error contract."""
    body, _ct, final_url = nzfetch.fetch_bytes(
        url, timeout=timeout, accept=accept, headers=headers, data=data, method=method
    )
    return body, final_url


def _reject_non_finite(token: str) -> Any:
    raise ValueError(f"non-finite JSON constant: {token}")


def _finite_json_float(token: str) -> float:
    # Overflowing literals such as 1e999 bypass parse_constant and decode to inf.
    value = float(token)
    if not math.isfinite(value):
        raise ValueError(f"non-finite JSON number: {token}")
    return value


def loads_finite_json(raw: str) -> Any:
    """json.loads that rejects NaN/Infinity constants and overflowing numbers."""
    return json.loads(raw, parse_constant=_reject_non_finite, parse_float=_finite_json_float)


def nz_today() -> dt.date:
    return dt.datetime.now(nztime.NZ).date()


def request_json(path: str, params: dict[str, Any] | None = None, timeout: int = 20) -> Any:
    url = EM6_BASE + path
    if params:
        clean = {k: str(v) for k, v in params.items() if v is not None}
        url += "?" + urllib.parse.urlencode(clean)
    try:
        return json_reply.fetch_json(url, loads=loads_finite_json, timeout=timeout)
    except nzfetch.Blocked as e:
        die(f"network error calling {url}: {e}", code=4)
    except json_reply.UnreadableReply as e:
        die(str(e), code=6)
    except nzfetch.FetchError as e:
        die(str(e), code=5)


def em6_items(path: str) -> list[dict[str, Any]]:
    """The readings EM6 publishes for now. There is always one, so none means a failure, not a quiet grid."""
    payload = request_json(path)
    items = payload.get("items") if isinstance(payload, dict) else None
    if not isinstance(items, list) or not all(isinstance(item, dict) and item for item in items):
        die(f"unexpected JSON from {EM6_BASE + path}: no list of readings", code=6)
    if not items:
        die(f"{EM6_BASE + path} returned no readings", code=5)
    return items


def em6_time(raw: Any) -> tuple[dt.datetime | None, str]:
    """When a reading was taken, or None and what is wrong with the time EM6 gives."""
    if not raw:
        return None, "no time"
    try:
        when = dt.datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    except ValueError:
        return None, "a time that can't be read"
    if not re.search(r"\d[T ]\d{2}:?\d{2}", str(raw)):
        return None, "a date but no time of day"
    return when, ""


def em6_age_warning(newest: Any) -> str | None:
    """EM6 publishes every half hour, so a newest reading hours old means its feed has stopped. Times are UTC."""
    if not newest:
        return None  # the caller names readings without a time
    when, problem = em6_time(newest)
    if when is None:
        return f"EM6 gives {problem}, so the reading may be old: {newest}"
    if when.tzinfo is None:
        when = when.replace(tzinfo=dt.timezone.utc)
    hours = (dt.datetime.now(dt.timezone.utc) - when).total_seconds() / 3600
    if hours <= EM6_STALE_HOURS:
        return None
    age = f"{hours:.0f} hours" if hours < 48 else f"{hours / 24:.0f} days"
    return f"STALE: EM6's newest reading is {age} old ({newest}), so this is not the current figure"


def need_reading(items: list[dict[str, Any]], field: str, path: str) -> None:
    """Zero and negative values are real. No number at all is a failed read, not a price or a reading."""
    if not any(isinstance(item.get(field), (int, float)) and not isinstance(item.get(field), bool) for item in items):
        die(f"unexpected JSON from {EM6_BASE + path}: no {field} value", code=6)


def request_url_json(
    url: str,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    method: str = "GET",
    body: dict[str, Any] | None = None,
    timeout: int = 20,
) -> Any:
    if params:
        clean = {k: str(v) for k, v in params.items() if v is not None}
        url += "?" + urllib.parse.urlencode(clean)
    req_headers: dict[str, str] = {}
    if headers:
        req_headers.update(headers)
    data = None
    if body is not None:
        data = json.dumps(body, allow_nan=False).encode("utf-8")
        req_headers.setdefault("Content-Type", "application/json")
    method_arg = method if method and method.upper() != "GET" else None
    # An empty reply raises too: it must not read as "no outages".
    return json_reply.fetch_json(
        url,
        loads=loads_finite_json,
        timeout=timeout,
        accept="application/json, */*",
        headers=req_headers or None,
        data=data,
        method=method_arg,
    )


def read_url_text(url: str, timeout: int = 30) -> str:
    try:
        body, _final = request(url, timeout=timeout)
    except nzfetch.Blocked as e:
        die(f"network error calling {url}: {e}")
    except nzfetch.FetchError as e:
        die(str(e))
    return body.decode("utf-8", "replace")


class DamagedFile(nzfetch.FetchError):
    """A data file that arrived, but is cut short or not laid out as expected."""


def fetch_csv_rows(
    url: str,
    keep: Callable[[dict[str, str]], bool],
    columns: set[str],
    timeout: int = 60,
) -> tuple[list[dict[str, str]], str]:
    # nzfetch errors (Blocked/FetchError) propagate so callers such as
    # try_csv_rows can fall through to the next candidate URL, mirroring the
    # original HTTPError re-raise behaviour.
    body, final_url = request(url, timeout=timeout)
    text = body.decode("utf-8-sig", "replace")
    if text.lstrip()[:1] in ("", "<"):
        raise nzfetch.FetchError(f"an empty reply or a web page instead of a data file from {url}")
    try:
        reader = csv.DictReader(io.StringIO(text), strict=True)
        absent = sorted(columns - set(reader.fieldnames or []))
        if absent:
            raise DamagedFile(f"schema failure: CSV from {url} has no column(s) {', '.join(absent)}")
        if not text.endswith("\n"):  # EMI ends every line, so the last value may be cut short
            raise DamagedFile(f"CSV from {url} stops partway through a line, so part of it is missing")
        rows, empty = [], True
        for row in reader:
            empty = False
            if None in row or None in row.values():
                raise DamagedFile(f"CSV from {url} has a broken row, so part of it may be missing")
            if keep(row):
                rows.append(row)
    except csv.Error as e:
        raise DamagedFile(f"invalid CSV from {url}: {e}") from e
    if empty:  # not the same as a file that lacks the node asked for
        raise DamagedFile(f"a data file with headings but no rows from {url}")
    return rows, final_url


def try_csv_rows(urls: Iterable[str], keep: Callable[[dict[str, str]], bool], columns: set[str], damaged: list[str], dates: str) -> tuple[list[dict[str, str]], str | None, bool]:
    """The first file that can be read, its address, and whether an earlier or only failure was more than "no such file".

    `dates` is the day (2026-11-03) or month (2026-11) the file is for: one with no row for it is the wrong file.
    What is wrong with each damaged file is added to `damaged`.
    """
    unsure = False
    for url in urls:
        in_dates = False

        def keep_and_check(row: dict[str, str]) -> bool:
            nonlocal in_dates
            in_dates = in_dates or price_date(row["TradingDate"]).isoformat().startswith(dates)
            return keep(row)

        try:
            rows, source = fetch_csv_rows(url, keep_and_check, columns)
            if not in_dates:
                raise DamagedFile(f"EMI's file for {dates} has only other dates in it: {url}")
            check_price_rows(rows, url)
            return rows, source, unsure
        except DamagedFile as exc:
            damaged.append(str(exc))
            unsure = True
        except nzfetch.FetchError as exc:
            unsure = unsure or exc.status != 404 or exc.limited
        except nzfetch.Blocked:
            unsure = True
    return [], None, unsure


def fetch_report_csv_rows(url: str, timeout: int = 60) -> tuple[list[dict[str, str]], str]:
    try:
        body, final_url = request(url, timeout=timeout)
    except nzfetch.Blocked as e:
        die(f"network error calling {url}: {e}")
    except nzfetch.FetchError as e:
        die(str(e))
    text = body.decode("utf-8-sig", "replace")

    lines = text.splitlines()
    for idx, line in enumerate(lines):
        if line.startswith("Period start,"):
            try:
                rows = list(csv.DictReader(lines[idx:], strict=True))
                # On purpose for any row, whichever day it is for: a report with a broken row did not arrive as it was written.
                if any(None in row or None in row.values() for row in rows):
                    die(f"report CSV from {url} has a broken row, so part of it may be missing", 6)
                return rows, final_url
            except csv.Error as e:
                die(f"invalid report CSV from {url}: {e}", 6)
    die(f"could not find report CSV header in response from {url}")


def parse_date(raw: str) -> dt.date:
    try:
        return dt.date.fromisoformat(raw)
    except ValueError:
        die(f"expected DATE as YYYY-MM-DD, received: {raw}")


def parse_month(raw: str) -> str:
    if not re.fullmatch(r"\d{4}-\d{2}", raw):
        die(f"expected month as YYYY-MM, received: {raw}")
    year, month = raw.split("-")
    try:
        dt.date(int(year), int(month), 1)
    except ValueError:
        die(f"expected valid month as YYYY-MM, received: {raw}")
    return year + month


def dates_between(start: dt.date, end: dt.date) -> Iterable[dt.date]:
    step = dt.timedelta(days=1)
    cur = start
    while cur <= end:
        yield cur
        cur += step


def months_between(start: dt.date, end: dt.date) -> Iterable[str]:
    year, month = start.year, start.month
    while (year, month) <= (end.year, end.month):
        yield f"{year:04d}{month:02d}"
        month += 1
        if month == 13:
            month = 1
            year += 1


def latest_daily_price_date() -> dt.date:
    html = read_url_text(EMI_FINAL_PRICES)
    match = re.search(r"(\d{8})_FinalEnergyPrices(?:_I)?\.csv", html)
    if not match:
        die("could not find latest EMI final energy price CSV in dataset listing")
    return dt.date.fromisoformat(f"{match.group(1)[:4]}-{match.group(1)[4:6]}-{match.group(1)[6:]}")


def latest_generation_month() -> str:
    html = read_url_text(EMI_GENERATION_MD)
    match = re.search(r"(\d{6})_Generation_MD\.csv", html)
    if not match:
        die("could not find latest EMI generation CSV in dataset listing")
    return match.group(1)


def month_label(yyyymm: str) -> str:
    return f"{yyyymm[:4]}-{yyyymm[4:]}"


def iso_date_from_emi(raw: str) -> str:
    raw = raw.strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw):
        return raw
    if re.fullmatch(r"\d{1,2}/\d{1,2}/\d{4}", raw):
        d, m, y = raw.split("/")
        return f"{int(y):04d}-{int(m):02d}-{int(d):02d}"
    return raw


def emi_date(raw: str | None, what: str) -> dt.date:
    """A date in an EMI file. One that cannot be read means the file has changed, not that the input was bad."""
    try:
        return dt.date.fromisoformat(iso_date_from_emi(raw or ""))
    except ValueError:
        die(f"schema failure: EMI's {what} is not a date: {raw!r}", 6)


def as_float(raw: Any) -> float | None:
    """Parse an upstream numeric cell. Blank or non-numeric text gives None;
    a non-finite value (NaN, inf, or an overflowing literal such as 1e999) is
    upstream schema drift and exits 6 rather than leaking into the output."""
    if raw is None or isinstance(raw, bool):  # float(False) is 0.0, but false is not a figure
        return None
    if isinstance(raw, str):
        raw = raw.replace(",", "").strip()
    if raw == "":
        return None
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(value):
        die(f"schema failure: upstream data contained a non-finite number ({raw!r})", code=6)
    return value


def as_int(raw: Any) -> int | None:
    value = as_float(raw)
    if value is None:
        return None
    return int(value)


def round2(value: float | None) -> float | None:
    return None if value is None else round(value, 2)


def resolve_region(raw: str | None, items: list[dict[str, Any]]) -> int | None:
    if not raw:
        return None
    needle = raw.strip().lower()
    if needle.isdigit():
        return int(needle)
    if needle in REGION_ALIASES:
        return REGION_ALIASES[needle]
    matches = [
        int(item["grid_zone_id"])
        for item in items
        if needle in str(item.get("grid_zone_name", "")).lower()
    ]
    if len(matches) == 1:
        return matches[0]
    valid = ", ".join(str(item.get("grid_zone_name")) for item in items)
    die(f"unknown or ambiguous region '{raw}'. Valid regions: {valid}")


def cmd_spot(args: argparse.Namespace) -> None:
    started = time.perf_counter()
    items = em6_items("/region/price/")
    if not all(type(item.get("grid_zone_id")) is int for item in items):
        die(f"unexpected JSON from {EM6_BASE}/region/price/: a price has no region", code=6)
    region_id = resolve_region(args.region, items)
    newest = max(str(item.get("timestamp") or "") for item in items)
    missing = sorted(set(REGION_ALIASES.values()) - {item["grid_zone_id"] for item in items}) if region_id is None else []
    if region_id is not None:
        items = [item for item in items if int(item.get("grid_zone_id", -1)) == region_id]
    if region_id is not None and not items:
        die(f"no EM6 spot price returned for region {args.region}")
    need_reading(items, "price", "/region/price/")
    items = sorted(items, key=lambda x: int(x.get("grid_zone_id", 0)))
    stale = em6_age_warning(newest)
    warnings = [stale] if stale else []
    names = {number: name.title() for name, number in reversed(REGION_ALIASES.items())}
    if missing:
        warnings.append("EM6 left out: " + ", ".join(names[number] for number in missing))
    unpriced = [str(item.get("grid_zone_name")) for item in items if as_float(item.get("price")) is None]
    if unpriced:
        warnings.append("EM6 gives no price for: " + ", ".join(unpriced))
    untimed = [str(item.get("grid_zone_name")) for item in items if not item.get("timestamp")]
    if untimed:
        warnings.append("EM6 gives no time, so the price may be old, for: " + ", ".join(untimed))
    older = [f"{item.get('grid_zone_name')} ({item['timestamp']})" for item in items if item.get("timestamp") and str(item["timestamp"]) != newest]
    if older:
        warnings.append(f"Not as recent as the newest price, {newest}: " + ", ".join(older))
    data = {
        "source": "EM6 Current Regional Price API",
        "source_url": EM6_BASE + "/region/price/",
        "count": len(items),
        "elapsed_ms": round((time.perf_counter() - started) * 1000),
        "prices": [
            {
                "timestamp": item.get("timestamp"),
                "trading_period": item.get("trading_period"),
                "grid_zone_id": item.get("grid_zone_id"),
                "grid_zone_name": item.get("grid_zone_name"),
                "dollars_per_mwh": item.get("price"),
            }
            for item in items
        ],
        "latest_timestamp": newest or None,
        "complete": not warnings,
        "warnings": warnings,
    }
    emit(data, args.json, render_spot)


def cmd_carbon(args: argparse.Namespace) -> None:
    started = time.perf_counter()
    items = em6_items("/current_carbon_intensity/")
    need_reading(items[:1], "nz_carbon_gkwh", "/current_carbon_intensity/")  # newest first
    newest = items[0].get("timestamp")
    stale = em6_age_warning(newest) if newest else "EM6 gives no time for this reading, so it may be old"
    warnings = [stale] if stale else []
    # Every figure passed on in a reading, including any EM6 adds later.
    wanted = {"nz_renewable": "renewable percentage", "min_24hrs_gkwh": "24-hour low", "max_24hrs_gkwh": "24-hour high",
              "trading_period": "trading period", "nz_carbon_t": "tonnes of carbon", "nz_carbon_gkwh_prev": "previous intensity",
              "nz_carbon_change_gkwh": "change in intensity", "current_month_avg_gkwh": "average this month",
              "current_year_avg_gkwh": "average this year", "pct_current_year_gkwh": "comparison with this year"}
    added = {key for item in items for key in item} - {*wanted, "nz_carbon_gkwh", "timestamp", "trading_date"}
    wanted.update({key: key for key in sorted(added)})
    # A new field may hold text. It is a figure if any reading has a number there.
    texts = {key for key in added if not any(as_float(item.get(key)) is not None for item in items)}

    def lacks(item: dict[str, Any], key: str) -> bool:
        return item.get(key) in (None, "") if key in texts else as_float(item.get(key)) is None

    absent = [label for key, label in wanted.items() if lacks(items[0], key)]
    if absent:
        warnings.append("EM6 gives no figure in the newest reading for: " + ", ".join(absent))
    wanted = {"nz_carbon_gkwh": "carbon intensity", **wanted}
    for item in items[1:]:
        absent = [label for key, label in wanted.items() if lacks(item, key)]
        if absent:
            warnings.append(f"EM6 gives no figure in the earlier reading at {item.get('timestamp') or 'no time'} for: " + ", ".join(absent))
    for place, item in enumerate(items[1:], 2):
        when, problem = em6_time(item.get("timestamp"))
        if when is None:
            stated = f" ({item['timestamp']})" if item.get("timestamp") else ""
            warnings.append(f"EM6 gives {problem} for reading {place} of {len(items)}{stated}, so when it was taken is not known")
    data = {
        "source": "EM6 Current Carbon Intensity API",
        "source_url": EM6_BASE + "/current_carbon_intensity/",
        "count": len(items),
        "elapsed_ms": round((time.perf_counter() - started) * 1000),
        "readings": items,
        "latest_timestamp": newest or None,
        "complete": not warnings,
        "warnings": warnings,
    }
    emit(data, args.json, render_carbon)


def nz_datetime(raw: str | None, what: str) -> str:
    text = (raw or "").strip()
    try:
        return dt.datetime.strptime(text, "%d/%m/%Y %H:%M:%S").isoformat()
    except ValueError:
        die(f"schema failure: EMI's {what} is not a time: {text!r}", 6)


def resolve_demand_region(raw: str | None) -> tuple[str, str | None, str]:
    value = (raw or "nz").strip().lower().replace("-", " ")
    if value in DEMAND_REGION_ALIASES:
        region_type, region_id = DEMAND_REGION_ALIASES[value]
        label = region_id if region_id else "NZ"
        return region_type, region_id, label
    valid = "NZ, UNI, CNI, LNI, USI, LSI"
    die(f"unknown demand region '{raw}'. Valid regions: {valid}")


def demand_report_url(start: dt.date, end: dt.date, region_type: str) -> str:
    params = {
        "DateFrom": start.strftime("%Y%m%d"),
        "DateTo": end.strftime("%Y%m%d"),
        "RegionType": region_type,
        "TimeScale": "TP",
        "Show": "Gwh",
        "_si": "v|4",
    }
    return EMI_DEMAND_REPORT + "?" + urllib.parse.urlencode(params)


def trading_periods(day: dt.date) -> int:
    """Half hours in a New Zealand day: 48, but 46 or 50 when the clocks change."""
    first, last = (dt.datetime.combine(d, dt.time(), nztime.NZ).timestamp() for d in (day, day + dt.timedelta(days=1)))
    return round((last - first) / 1800)


def end_is_label(start: str, end: str) -> bool:
    """On a clock-change day, whether EMI's period end is not the time a clock would show half an hour after the start."""
    begin = dt.datetime.fromisoformat(start)
    if trading_periods(begin.date()) == 48:
        return False
    later = dt.datetime.fromtimestamp(begin.replace(tzinfo=nztime.NZ).timestamp() + 1800, nztime.NZ)
    return begin.minute % 30 != 0 or later.strftime("%Y-%m-%dT%H:%M:%S") != end


def cmd_demand(args: argparse.Namespace) -> None:
    today = nz_today()
    start = parse_date(args.from_date) if args.from_date else today
    end = parse_date(args.to_date) if args.to_date else start
    if end < start:
        die("--to must be on or after --from")
    region_type, region_id, region_label = resolve_demand_region(args.region)

    started = time.perf_counter()
    url = demand_report_url(start, end, region_type)
    rows, source_url = fetch_report_csv_rows(url)
    demand, blank = [], []
    listed: dict[str, int] = {}
    seen: dict[tuple[str | None, str], dict[str, str]] = {}
    repeated = 0
    outside: set[str] = set()
    for row in rows:
        if region_id and row.get("Region ID") != region_id:
            continue
        # EMI gives every period its own start, also in the hour repeated when the clocks go back.
        period = (row.get("Region ID"), nz_datetime(row.get("Period start"), "period start"))
        # Before anything else is read: a mistake in a row for another day says nothing about the days asked for.
        day = period[1][:10]
        if not start.isoformat() <= day <= end.isoformat():
            outside.add(day)
            continue
        until = nz_datetime(row.get("Period end"), "period end")
        if period in seen:
            if seen[period] != row:
                die(f"schema failure: EMI gives two different figures for {period[0]} at {period[1]}", 6)
            repeated += 1
            continue
        seen[period] = row
        listed[day] = listed.get(day, 0) + 1
        value = as_float(row.get("Demand (GWh)"))
        cost = as_float(row.get("Demand ($)"))
        if value is None:
            blank.append(period[1])
            continue
        demand.append(
            {
                "period_start": period[1],
                "period_end": until,
                "region_id": row.get("Region ID"),
                "region": row.get("Region"),
                "demand_gwh": value,
                "average_mw": round(value * 2000, 1),
                "demand_dollars": cost,
                **({} if period[1][14:19] in ("00:00", "30:00") else {"time_is_label": True}),
                **({"end_is_label": True} if end_is_label(period[1], until) else {}),
            }
        )

    if outside and not listed:
        die(f"schema failure: EMI's report for {start} to {end} has only other dates in it: {', '.join(sorted(outside)[:5])}", 6)
    warnings = []
    if repeated:
        warnings.append(f"EMI's report repeats {repeated} trading period(s); each is counted once")
    if blank:
        warnings.append(f"EMI gives no demand for {len(blank)} trading period(s), left out of the total and peak: "
                        + ", ".join(blank[:5]) + (f" and {len(blank) - 5} more" if len(blank) > 5 else ""))
    short = []
    for offset in range((min(end, today) - start).days + 1):
        day = start + dt.timedelta(days=offset)
        found, whole = listed.get(day.isoformat(), 0), trading_periods(day)
        if found < whole:
            short.append(f"{day} has {found} of {whole}" + (" so far" if day == today else ""))
    if short:
        warnings.append("The total and peak cover only the trading periods published: " + "; ".join(short[:5])
                        + (f"; and {len(short) - 5} more days" if len(short) > 5 else ""))
    if end > today:
        warnings.append(f"The dates asked for run past today, {today}")
    complete = not warnings
    if outside:
        warnings.append(f"EMI's report also has rows for dates outside those asked for, left out here: {', '.join(sorted(outside)[:5])}"
                        + (f" and {len(outside) - 5} more" if len(outside) > 5 else ""))
    # On the day the clocks go back, EMI names the repeated half hours 02:40 and 02:50.
    labels = sorted({row["period_start"] for row in demand if "time_is_label" in row})
    ends = sorted({f"{row['period_end']} (for the period from {row['period_start'][11:16]})" for row in demand if "end_is_label" in row})
    if ends:
        warnings.append("The clocks change in these dates, and these period ends are EMI's labels, not the clock time when the period ended: " + ", ".join(ends[:6])
                        + (f" and {len(ends) - 6} more" if len(ends) > 6 else "") + ". Every period is half an hour long")
    if labels:
        warnings.append("These period starts are EMI's labels, not clock times: " + ", ".join(labels[:6]) + (f" and {len(labels) - 6} more" if len(labels) > 6 else "")
                        + ". Trading periods start on the hour or half hour, and EMI uses such labels when the clocks go back and 2 am to 3 am happens twice. Match them to prices by their order in the day, not by time")
    values = [row["demand_gwh"] for row in demand]
    peak = max(demand, key=lambda row: row["demand_gwh"]) if demand else None
    data = {
        "source": "EMI Demand Trends CSV report",
        "source_url": source_url,
        "region_type": region_type,
        "region_filter": region_label,
        "from": start.isoformat(),
        "to": end.isoformat(),
        "timezone": "Pacific/Auckland local time as reported by EMI",
        "count": len(demand),
        "summary": {
            "total_gwh": round(sum(values), 3) if values else None,
            "average_gwh_per_period": round(statistics.fmean(values), 3) if values else None,
            "peak_gwh": round(peak["demand_gwh"], 3) if peak else None,
            "peak_average_mw": peak["average_mw"] if peak else None,
            "peak_period_start": peak["period_start"] if peak else None,
        },
        "elapsed_ms": round((time.perf_counter() - started) * 1000),
        "complete": complete,
        "warnings": warnings,
        "demand": demand,
    }
    emit(data, args.json, render_demand)


def normalise_dg_option(raw: str, aliases: dict[str, str]) -> str:
    value = raw.strip()
    key = re.sub(r"\s+", " ", value.lower())
    for candidate in (key, key.replace("_", "-"), key.replace(" ", "-")):
        if candidate in aliases:
            return aliases[candidate]
    return value


def parse_emi_run_at(raw: str | None) -> str | None:
    if not raw:
        return None
    try:
        return dt.datetime.strptime(raw, "%Y%m%d%H%M%S").isoformat()
    except ValueError:
        return None


def parse_dg_report_csv(text: str, source_url: str) -> dict[str, Any]:
    lines = text.splitlines()
    header_idx = None
    metadata: dict[str, Any] = {
        "title": None,
        "source_statement": None,
        "run_at": None,
        "run_at_iso": None,
        "parameters": {},
        "source_url": source_url,
    }
    in_parameters = False

    for idx, line in enumerate(lines):
        stripped = line.strip()
        if stripped.lstrip("\ufeff").startswith("Month end,"):
            header_idx = idx
            break
        if not stripped:
            continue
        if stripped == "Parameters":
            in_parameters = True
            continue
        if stripped.startswith("Run at:"):
            run_at = stripped.split(":", 1)[1].strip()
            metadata["run_at"] = run_at
            metadata["run_at_iso"] = parse_emi_run_at(run_at)
            continue
        if stripped.startswith("From "):
            metadata["source_statement"] = stripped
            continue
        if in_parameters:
            try:
                parts = next(csv.reader([line], strict=True))
            except csv.Error as e:
                die(f"invalid GUEHMT metadata CSV from {source_url}: {e}")
            if len(parts) >= 2:
                metadata["parameters"][parts[0].strip()] = parts[1].strip()
            continue
        if metadata["title"] is None:
            metadata["title"] = stripped

    if header_idx is None:
        die(f"could not find GUEHMT CSV header in response from {source_url}")

    try:
        reader = csv.DictReader(lines[header_idx:], strict=True)
        rows = []
        for row in reader:
            if None in row or None in row.values() or not row.get("Month end"):
                die(f"GUEHMT CSV from {source_url} has a broken row, so part of it may be missing", 6)
            month_end = emi_date(row.get("Month end"), "month end").isoformat()
            rows.append(
                {
                    "month_end": month_end,
                    "region_id": row.get("Region ID"),
                    "region_name": row.get("Region name"),
                    "capacity_band": row.get("Capacity"),
                    "fuel_type": row.get("Fuel type"),
                    "icp_count": as_int(row.get("ICP count")),
                    "icp_uptake_rate_percent": as_float(row.get("ICP uptake rate (%)")),
                    "total_capacity_mw": as_float(row.get("Total capacity installed (MW)")),
                    "avg_capacity_kw": as_float(row.get("Avg. capacity installed (kW)")),
                    "new_installation_count": as_int(row.get("ICP count - new installations")),
                    "avg_new_installation_capacity_kw": as_float(row.get("Avg. capacity - new installations (kW)")),
                }
            )
    except csv.Error as e:
        die(f"invalid GUEHMT CSV from {source_url}: {e}", 6)

    return {"metadata": metadata, "rows": rows}


def dg_report_url(
    fuel: str,
    market_segment: str,
    capacity: str,
    region_type: str,
    start: dt.date | None,
    end: dt.date | None,
) -> str:
    params: dict[str, str] = {
        "RegionType": region_type,
        "MarketSegment": market_segment,
        "Capacity": capacity,
        "FuelType": fuel,
        "Show": "Capacity",
        "_rsdr": "ALL",
        "_si": "v|4",
    }
    if start:
        params["DateFrom"] = start.strftime("%Y%m%d")
    if end:
        params["DateTo"] = end.strftime("%Y%m%d")
    return EMI_DG_REPORT + "?" + urllib.parse.urlencode(params)


def fetch_dg_report(url: str, timeout: int = 10) -> dict[str, Any]:
    try:
        body, final_url = request(url, timeout=timeout)
    except nzfetch.Blocked as e:
        die(f"network error calling {url}: {e}")
    except nzfetch.FetchError as e:
        die(str(e))
    text = body.decode("utf-8-sig", "replace")
    return parse_dg_report_csv(text, final_url)


def resolve_dg_filters(args: argparse.Namespace) -> tuple[str, str, str, str, dt.date | None, dt.date | None]:
    fuel = normalise_dg_option(args.fuel, DG_FUEL_ALIASES)
    market_segment = normalise_dg_option(args.market_segment, DG_MARKET_SEGMENT_ALIASES)
    capacity = normalise_dg_option(args.capacity, DG_CAPACITY_ALIASES)
    region_type = normalise_dg_option(args.region_type, DG_REGION_TYPE_ALIASES)
    start = parse_date(args.from_date) if getattr(args, "from_date", None) else None
    end = parse_date(args.to_date) if getattr(args, "to_date", None) else None
    if start and end and end < start:
        die("--to must be on or after --from")
    return fuel, market_segment, capacity, region_type, start, end


def filter_dg_rows(rows: list[dict[str, Any]], start: dt.date | None, end: dt.date | None) -> list[dict[str, Any]]:
    if not start and not end:
        return rows
    filtered = []
    for row in rows:
        month_end = parse_date(row["month_end"])
        if start and month_end < start:
            continue
        if end and month_end > end:
            continue
        filtered.append(row)
    return filtered


def sum_number(rows: list[dict[str, Any]], key: str) -> float | int | None:
    values = [row.get(key) for row in rows if row.get(key) is not None]
    if not values:
        return None
    total = sum(values)
    return int(total) if all(isinstance(value, int) for value in values) else round(float(total), 3)


def summarise_dg_rows(rows: list[dict[str, Any]]) -> dict[str, Any]:
    if not rows:
        return {
            "first_month_end": None,
            "latest_month_end": None,
            "region_count": 0,
            "latest_icp_count": None,
            "latest_total_capacity_mw": None,
            "icp_count_change": None,
            "capacity_change_mw": None,
            "total_new_installation_count": None,
        }
    ordered = sorted(rows, key=lambda row: (row["month_end"], row.get("region_id") or ""))
    first_month = ordered[0]["month_end"]
    latest_month = ordered[-1]["month_end"]
    first_rows = [row for row in ordered if row["month_end"] == first_month]
    latest_rows = [row for row in ordered if row["month_end"] == latest_month]
    first_icp = sum_number(first_rows, "icp_count")
    latest_icp = sum_number(latest_rows, "icp_count")
    first_capacity = sum_number(first_rows, "total_capacity_mw")
    latest_capacity = sum_number(latest_rows, "total_capacity_mw")
    return {
        "first_month_end": first_month,
        "latest_month_end": latest_month,
        "region_count": len({row.get("region_id") for row in rows if row.get("region_id")}),
        "latest_icp_count": latest_icp,
        "latest_total_capacity_mw": latest_capacity,
        "icp_count_change": latest_icp - first_icp if isinstance(first_icp, int) and isinstance(latest_icp, int) else None,
        "capacity_change_mw": round(latest_capacity - first_capacity, 3)
        if isinstance(first_capacity, (int, float)) and isinstance(latest_capacity, (int, float))
        else None,
        "total_new_installation_count": sum_number(rows, "new_installation_count"),
    }


def yearly_dg_summary(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[tuple[str, str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        key = (
            row["month_end"][:4],
            row.get("region_id") or "",
            row.get("capacity_band") or "",
            row.get("fuel_type") or "",
        )
        grouped[key].append(row)

    summaries = []
    for key, group_rows in sorted(grouped.items()):
        ordered = sorted(group_rows, key=lambda row: row["month_end"])
        first = ordered[0]
        latest = ordered[-1]
        summaries.append(
            {
                "year": int(key[0]),
                "region_id": latest.get("region_id"),
                "region_name": latest.get("region_name"),
                "capacity_band": latest.get("capacity_band"),
                "fuel_type": latest.get("fuel_type"),
                "months": len(ordered),
                "first_month_end": first.get("month_end"),
                "last_month_end": latest.get("month_end"),
                "start_icp_count": first.get("icp_count"),
                "end_icp_count": latest.get("icp_count"),
                "icp_count_change": latest.get("icp_count") - first.get("icp_count")
                if first.get("icp_count") is not None and latest.get("icp_count") is not None
                else None,
                "end_total_capacity_mw": latest.get("total_capacity_mw"),
                "capacity_change_mw": round(latest.get("total_capacity_mw") - first.get("total_capacity_mw"), 3)
                if first.get("total_capacity_mw") is not None and latest.get("total_capacity_mw") is not None
                else None,
                "new_installation_count": sum_number(ordered, "new_installation_count"),
            }
        )
    return summaries


def dg_response_base(args: argparse.Namespace) -> tuple[dict[str, Any], list[dict[str, Any]], float]:
    fuel, market_segment, capacity, region_type, start, end = resolve_dg_filters(args)
    started = time.perf_counter()
    url = dg_report_url(fuel, market_segment, capacity, region_type, start, end)
    parsed = fetch_dg_report(url)
    rows = filter_dg_rows(parsed["rows"], start, end)
    metadata = parsed["metadata"]
    base = {
        "source": "EMI Installed distributed generation trends CSV report",
        "report_code": "GUEHMT",
        "report_url": EMI_DG_REPORT_PAGE,
        "source_url": metadata.get("source_url"),
        "emi_run_at": metadata.get("run_at"),
        "emi_run_at_iso": metadata.get("run_at_iso"),
        "emi_metadata": metadata,
        "filters": {
            "fuel": fuel,
            "market_segment": market_segment,
            "capacity": capacity,
            "region_type": region_type,
            "from": start.isoformat() if start else None,
            "to": end.isoformat() if end else None,
        },
        "caveats": DG_CAVEATS,
    }
    return base, rows, started


def cmd_dg_trends(args: argparse.Namespace) -> None:
    base, rows, started = dg_response_base(args)
    data = {
        **base,
        "count": len(rows),
        "summary": summarise_dg_rows(rows),
        "elapsed_ms": round((time.perf_counter() - started) * 1000),
        "trends": rows,
    }
    emit(data, args.json, render_dg_trends)


def cmd_dg_latest(args: argparse.Namespace) -> None:
    base, rows, started = dg_response_base(args)
    latest_month = max((row["month_end"] for row in rows), default=None)
    latest = [row for row in rows if row["month_end"] == latest_month] if latest_month else []
    data = {
        **base,
        "latest_month_end": latest_month,
        "count": len(latest),
        "summary": summarise_dg_rows(latest),
        "elapsed_ms": round((time.perf_counter() - started) * 1000),
        "latest": latest,
    }
    emit(data, args.json, render_dg_latest)


def cmd_dg_summary(args: argparse.Namespace) -> None:
    base, rows, started = dg_response_base(args)
    data = {
        **base,
        "count": len(rows),
        "summary": summarise_dg_rows(rows),
        "yearly": yearly_dg_summary(rows) if args.yearly else [],
        "elapsed_ms": round((time.perf_counter() - started) * 1000),
    }
    emit(data, args.json, render_dg_summary)


@functools.lru_cache(maxsize=None)
def price_date(raw: str | None) -> dt.date:
    """The day of a price row. A month file has over 300,000 rows, so each day is worked out once."""
    try:
        return dt.date.fromisoformat(iso_date_from_emi(raw or ""))
    except ValueError:
        raise DamagedFile(f"schema failure: EMI's trading date is not a date: {raw!r}") from None


def check_price_rows(rows: list[dict[str, str]], url: str) -> None:
    """Refuse a file whose rows for the node have a period or price that cannot be right, so that another file is tried."""
    seen: dict[tuple[dt.date, float], float] = {}
    for row in rows:
        day, raw = price_date(row["TradingDate"]), row["DollarsPerMegawattHour"]
        try:
            period = float(row["TradingPeriod"])
        except ValueError:
            period = 0
        if period not in range(1, trading_periods(day) + 1):
            raise DamagedFile(f"schema failure: {day} has no trading period {row['TradingPeriod']!r} in {url}")
        try:
            price = float(raw.replace(",", "")) if raw.strip() else None
        except ValueError:
            price = math.nan
        if price is not None and not math.isfinite(price):
            raise DamagedFile(f"schema failure: the price on {day}, trading period {period:.0f}, is not a number: {raw!r} in {url}")
        # A row repeated without its price says nothing against the other.
        if price is not None and seen.setdefault((day, period), price) != price:
            raise DamagedFile(f"schema failure: EMI gives two different prices on {day}, trading period {period:.0f}, in {url}")


def price_source_urls(day: dt.date) -> list[str]:
    ymd = day.strftime("%Y%m%d")
    return [
        f"{EMI_FINAL_PRICES}/{ymd}_FinalEnergyPrices.csv",
        f"{EMI_FINAL_PRICES}/{ymd}_FinalEnergyPrices_I.csv",
    ]


def monthly_price_source_urls(yyyymm: str) -> list[str]:
    return [
        f"{EMI_FINAL_PRICES}/ByMonth/{yyyymm}_FinalEnergyPrices.csv",
        f"{EMI_FINAL_PRICES}/ByMonth/{yyyymm}_FinalEnergyPrices_incomplete.csv",
    ]


PRICE_COLUMNS = {"TradingDate", "TradingPeriod", "PointOfConnection", "DollarsPerMegawattHour"}


def price_rows_from_month(node: str, start: dt.date, end: dt.date, yyyymm: str, damaged: list[str]) -> tuple[list[dict[str, str]], str | None, dict[dt.date, bool], bool]:
    """The node's rows, their source, each day the file has for any node (True if in full), and whether a month file could not be read."""
    held: dict[dt.date, set[str]] = defaultdict(set)

    def keep(row: dict[str, str]) -> bool:
        day = price_date(row["TradingDate"])
        held[day].add(row["TradingPeriod"])
        return row["PointOfConnection"].upper() == node

    # Every row for the node is checked before the dates are picked: a mistake on another day means the file is damaged.
    rows, source, unsure = try_csv_rows(monthly_price_source_urls(yyyymm), keep, PRICE_COLUMNS, damaged, f"{yyyymm[:4]}-{yyyymm[4:]}")
    rows = [row for row in rows if start <= price_date(row["TradingDate"]) <= end]
    return rows, source, {day: len(periods) >= trading_periods(day) for day, periods in held.items()}, unsure


def period_of(row: dict[str, str]) -> float | None:
    return as_float(row.get("TradingPeriod"))


def priced_periods(rows: list[dict[str, str]]) -> set[float | None]:
    return {period_of(row) for row in rows if as_float(row.get("DollarsPerMegawattHour")) is not None}


def all_priced(rows: list[dict[str, str]], day: dt.date) -> bool:
    return priced_periods(rows).issuperset(range(1, trading_periods(day) + 1))


def combine_prices(better: list[dict[str, str]], other: list[dict[str, str]]) -> list[dict[str, str]]:
    """One day's rows from two files. A price in the better file wins, but its blank never replaces a price in the other."""
    ours, theirs = priced_periods(better), priced_periods(other)
    listed = {period_of(row) for row in better}
    return ([row for row in better if period_of(row) in ours or period_of(row) not in theirs]
            + [row for row in other if period_of(row) not in ours and (period_of(row) in theirs or period_of(row) not in listed)])


def price_rows_from_day(node: str, day: dt.date, month_rows: list[dict[str, str]], damaged: list[str]) -> tuple[list[dict[str, str]], list[str], bool, bool]:
    """The day's rows with the month file's, the day files read, whether another that may have better or missing prices could not be read, and whether an interim price was used.

    The day files only fill gaps in the month file, which EMI publishes after them. The final one is read first, and
    the interim one only while a trading period still lacks a price.
    """
    def keep(row: dict[str, str]) -> bool:
        return row["PointOfConnection"].upper() == node

    rows, sources, unsure, interim = month_rows, [], False, False
    final_url, interim_url = price_source_urls(day)
    for url in (final_url, interim_url):
        found, source, doubt = try_csv_rows([url], keep, PRICE_COLUMNS, damaged, day.isoformat())
        found = [row for row in found if price_date(row["TradingDate"]) == day]
        unsure = unsure or doubt
        if source:
            interim = url == interim_url and bool(priced_periods(found) - priced_periods(rows))
            rows = combine_prices(rows, found)
            sources.append(source)
        if all_priced(rows, day):
            break
    return rows, sources, unsure, interim


def cmd_prices(args: argparse.Namespace) -> None:
    node = args.node.upper()
    if args.from_date:
        start = parse_date(args.from_date)
    elif args.to_date:
        start = parse_date(args.to_date)
    else:
        start = latest_daily_price_date()
    end = parse_date(args.to_date) if args.to_date else start
    if end < start:
        die("--to must be on or after --from")

    started = time.perf_counter()
    rows: list[dict[str, str]] = []
    sources: list[str] = []
    missing_sources: list[str] = []
    unchecked: list[str] = []  # days with a gap that an unread file may fill
    unconfirmed: list[str] = []  # days with every price, but not from the file that EMI publishes last
    part_days: list[str] = []
    interim_dates: list[str] = []
    damaged: list[str] = []  # what is wrong with each file that arrived but could not be used

    for yyyymm in months_between(start, end):
        month_rows, source_url, month_days, month_unsure = price_rows_from_month(node, start, end, yyyymm, damaged)
        by_day: dict[dt.date, list[dict[str, str]]] = defaultdict(list)
        for row in month_rows:
            by_day[price_date(row["TradingDate"])].append(row)
        if source_url:
            sources.append(source_url)

        year = int(yyyymm[:4])
        month = int(yyyymm[4:])
        for day in dates_between(max(start, dt.date(year, month, 1)), end):
            if day.year != year or day.month != month:
                continue
            month_day_rows = by_day[day]
            if all_priced(month_day_rows, day):
                rows.extend(month_day_rows)
                if month_unsure:
                    unconfirmed.append(day.isoformat())
                continue
            # The daily file can have this node even when the month file covers other nodes.
            day_rows, day_sources, unsure, interim = price_rows_from_day(node, day, month_day_rows, damaged)
            sources.extend(day_sources)
            if unsure or month_unsure:
                (unconfirmed if all_priced(day_rows, day) else unchecked).append(day.isoformat())
            elif not day_sources and not month_day_rows and day not in month_days:
                missing_sources.append(day.isoformat())
            elif not day_sources and not month_day_rows and not month_days[day]:
                part_days.append(day.isoformat())
            if interim:
                interim_dates.append(day.isoformat())
            rows.extend(day_rows)

    if not sources:
        dates = f"{start.isoformat()} to {end.isoformat()}"
        if damaged:
            die(f"no EMI energy price file could be read for {dates}: {damaged[0]}", 6)
        if unchecked:
            die(f"no EMI energy price file could be read for {dates}; the source did not answer properly for {len(unchecked)} of the days, so try again later", code=5)
        die(f"EMI has no energy price file yet for {dates}", code=5)

    prices = []
    found: dict[tuple[str, int], float | None] = {}
    for row in rows:
        value = as_float(row.get("DollarsPerMegawattHour"))
        period = int(float(row["TradingPeriod"]))
        key = (price_date(row["TradingDate"]).isoformat(), period)
        if found.get(key) is not None:  # the same row twice: check_price_rows refuses a file with two different prices
            continue
        found[key] = value
        if value is None:
            continue
        prices.append(
            {
                "trading_date": key[0],
                "trading_period": period,
                "point_of_connection": row.get("PointOfConnection"),
                "dollars_per_mwh": value,
            }
        )
    prices.sort(key=lambda x: (x["trading_date"], x["trading_period"]))
    values = [row["dollars_per_mwh"] for row in prices]
    summary = {
        "min": round2(min(values) if values else None),
        "max": round2(max(values) if values else None),
        "average": round2(statistics.fmean(values) if values else None),
    }
    warnings = []
    if missing_sources:
        warnings.append("EMI has no price file for: " + ", ".join(missing_sources[:10])
                        + (f" and {len(missing_sources) - 10} more days" if len(missing_sources) > 10 else ""))
    if unchecked:
        warnings.append(f"Some or all prices for {node} are missing on these days, and a file that may have them could not be read. Try again later: "
                        + ", ".join(unchecked[:10]) + (f" and {len(unchecked) - 10} more days" if len(unchecked) > 10 else ""))
    if unconfirmed:
        warnings.append("Every trading period has a price on these days, but a file that takes priority could not be read, so some prices may differ from EMI's latest. Try again later: "
                        + ", ".join(unconfirmed[:10]) + (f" and {len(unconfirmed) - 10} more days" if len(unconfirmed) > 10 else ""))
    if part_days:
        warnings.append(f"EMI's file covers only part of these days so far, with no prices for {node}: "
                        + ", ".join(part_days[:10]) + (f" and {len(part_days) - 10} more days" if len(part_days) > 10 else ""))
    if not found and len(missing_sources) + len(unchecked) + len(part_days) < (end - start).days + 1:
        warnings.append(f"The files that were read have no prices for {node}. Check the point of connection code")
    elif found:
        priced = Counter(row["trading_date"] for row in prices)
        short = [f"{day} has {priced[day.isoformat()]} of {trading_periods(day)}" for day in dates_between(start, end)
                 if day.isoformat() not in missing_sources and priced[day.isoformat()] < trading_periods(day)]
        if short:
            warnings.append("The average, minimum and maximum cover only the trading periods with a price: " + "; ".join(short[:5])
                            + (f"; and {len(short) - 5} more days" if len(short) > 5 else ""))
    data = {
        "source": "EMI Final and Interim Energy Prices CSV datasets",
        "source_url": EMI_FINAL_PRICES,
        "node": node,
        "from": start.isoformat(),
        "to": end.isoformat(),
        "count": len(prices),
        "summary": summary,
        "elapsed_ms": round((time.perf_counter() - started) * 1000),
        "sources": sorted(set(sources)),
        "missing_dates": sorted(set(missing_sources)),
        "unchecked_dates": sorted(unchecked + unconfirmed),
        "interim_dates": interim_dates,
        "complete": not warnings,
        "warnings": warnings,
        "prices": prices,
    }
    emit(data, args.json, render_prices)


def generation_url(yyyymm: str) -> str:
    return f"{EMI_GENERATION_MD}/{yyyymm}_Generation_MD.csv"


def normalise_fuel(raw: str | None) -> str | None:
    if not raw:
        return None
    key = raw.strip().lower()
    return FUEL_ALIASES.get(key, raw.strip())


def generation_code(raw: str | None) -> str:
    code = (raw or "").strip()
    return GENERATION_CODES.get(code.lower(), code) or "Unknown"


def row_kwh(row: dict[str, str], periods: int) -> tuple[float, int]:
    """A plant's output for one day, and how many of the day's trading periods have no figure."""
    figures = {key: as_float(value) for key, value in row.items() if key.startswith("TP")}
    known = [value for value in figures.values() if value is not None]
    return sum(known), sum(figures.get(f"TP{n}") is None for n in range(1, periods + 1))


def cmd_generation(args: argparse.Namespace) -> None:
    yyyymm = parse_month(args.month) if args.month else latest_generation_month()
    fuel_filter = normalise_fuel(args.type)
    started = time.perf_counter()

    try:
        rows, source_url = fetch_csv_rows(generation_url(yyyymm), lambda row: True, {"Trading_Date", "Gen_Code", "Fuel_Code", "Tech_Code", "TP1"})
    except nzfetch.Blocked as e:
        die(f"network error fetching EMI generation file for {month_label(yyyymm)}: {e}")
    except DamagedFile as e:
        die(str(e), 6)
    except nzfetch.FetchError as e:
        die(f"error fetching EMI generation file for {month_label(yyyymm)}: {e}")

    fuel_totals: dict[str, float] = defaultdict(float)
    tech_totals: dict[str, float] = defaultdict(float)
    plant_totals: dict[tuple[str, str, str, str], float] = defaultdict(float)
    input_rows = 0
    matched_rows = 0
    days: set[dt.date] = set()
    outside: set[str] = set()
    kinds: set[str] = set()
    gaps: dict[str, int] = defaultdict(int)
    listed: dict[tuple[str, str, str, str], set[dt.date]] = defaultdict(set)
    for row in rows:
        input_rows += 1
        day = emi_date(row.get("Trading_Date"), "trading date")
        if day.strftime("%Y%m") != yyyymm:
            outside.add(day.isoformat())
            continue
        days.add(day)
        fuel, tech = generation_code(row.get("Fuel_Code")), generation_code(row.get("Tech_Code"))
        kinds.add(fuel)
        # Co-generation is how a plant runs, not what it burns, so EMI gives it as a technology.
        if fuel_filter and fuel_filter != (tech if fuel_filter == "Cogen" else fuel):
            continue
        matched_rows += 1
        kwh, absent = row_kwh(row, trading_periods(day))
        if absent:
            gaps[row.get("Gen_Code") or "unknown"] += absent
        fuel_totals[fuel] += kwh
        tech_totals[tech] += kwh
        key = (
            row.get("Gen_Code") or "unknown",
            fuel,
            tech,
            row.get("Site_Code") or "",
        )
        plant_totals[key] += kwh
        listed[key].add(day)  # a plant can have a row for each network it feeds

    if not days:
        die(f"schema failure: EMI's generation file for {month_label(yyyymm)} has only other dates in it: {', '.join(sorted(outside)[:5])}", 6)
    total_kwh = sum(fuel_totals.values())
    fuel_items = [
        {
            "fuel_type": fuel,
            "gwh": round(kwh / 1_000_000, 3),
            "share_pct": round((kwh / total_kwh) * 100, 2) if total_kwh else 0,
        }
        for fuel, kwh in sorted(fuel_totals.items(), key=lambda item: item[1], reverse=True)
    ]
    tech_items = [
        {
            "technology": tech,
            "gwh": round(kwh / 1_000_000, 3),
            "share_pct": round((kwh / total_kwh) * 100, 2) if total_kwh else 0,
        }
        for tech, kwh in sorted(tech_totals.items(), key=lambda item: item[1], reverse=True)
    ]
    plant_items = [
        {
            "plant": key[0],
            "fuel_type": key[1],
            "technology": key[2],
            "site_code": key[3],
            "gwh": round(kwh / 1_000_000, 3),
        }
        for key, kwh in sorted(plant_totals.items(), key=lambda item: item[1], reverse=True)
    ]
    limit = args.limit if args.limit is not None else 20
    warnings = []
    first = dt.date(int(yyyymm[:4]), int(yyyymm[4:]), 1)
    month_days = list(dates_between(first, (first + dt.timedelta(days=31)).replace(day=1) - dt.timedelta(days=1)))
    lacking = [day.isoformat() for day in month_days if day not in days]
    if lacking:
        warnings.append(f"EMI's file has {len(month_days) - len(lacking)} of the month's {len(month_days)} days, so the totals are not for a whole month. Missing: "
                        + ", ".join(lacking[:5]) + (f" and {len(lacking) - 5} more" if len(lacking) > 5 else ""))
    if gaps:
        named = [f"{plant} ({count})" for plant, count in sorted(gaps.items())]
        warnings.append("Some plants have half hours without a figure, left out of the totals: " + ", ".join(named[:5])
                        + (f" and {len(named) - 5} more" if len(named) > 5 else ""))
    part = sorted((len(held), plant[0], plant[1]) for plant, held in listed.items() if len(held) < len(days))
    if part:
        named = [f"{plant} {fuel} ({count} of {len(days)} days)" for count, plant, fuel in part]
        warnings.append("EMI's file has no row for some plants on some days. They may not have run, but the file does not say so: " + ", ".join(named[:8])
                        + (f" and {len(named) - 8} more" if len(named) > 8 else ""))
    if not matched_rows:
        warnings.append(f"EMI's file lists no {fuel_filter or 'plant'} output for this month, which does not show there was none. It lists: "
                        + (", ".join(sorted(kinds)) or "nothing"))
    complete = not warnings
    if outside:
        warnings.append(f"EMI's file also has rows for dates outside the month, left out here: {', '.join(sorted(outside)[:5])}"
                        + (f" and {len(outside) - 5} more" if len(outside) > 5 else ""))
    data = {
        "source": "EMI Generation output by plant CSV dataset",
        "source_url": source_url,
        "month": month_label(yyyymm),
        "fuel_filter": fuel_filter,
        "input_rows": input_rows,
        "matched_rows": matched_rows,
        "total_gwh": round(total_kwh / 1_000_000, 3) if matched_rows else None,
        "elapsed_ms": round((time.perf_counter() - started) * 1000),
        "complete": complete,
        "warnings": warnings,
        "fuel_totals": fuel_items,
        "technology_totals": tech_items,
        "returned_plants": min(len(plant_items), limit),
        "total_plants": len(plant_items),
        "plants": plant_items[:limit],
    }
    emit(data, args.json, render_generation)


def clean_text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).replace("\r", " ").replace("\n", " ").strip()
    text = re.sub(r"\s+", " ", text)
    if len(text) >= 2 and text[0] == text[-1] == '"':
        text = text[1:-1].strip()
    return text or None


def first_value(*values: Any) -> Any:
    for value in values:
        if value is not None and value != "":
            return value
    return None


def safe_int(value: Any) -> int | str | None:
    if value is None or value == "":
        return None
    if isinstance(value, int):
        return value
    try:
        return int(str(value).replace(",", "").strip())
    except (TypeError, ValueError):
        return clean_text(value)


def join_parts(*parts: Any) -> str | None:
    cleaned: list[str] = []
    seen: set[str] = set()
    for part in parts:
        text = clean_text(part)
        if not text:
            continue
        key = text.lower()
        if key in seen:
            continue
        cleaned.append(text)
        seen.add(key)
    return ", ".join(cleaned) if cleaned else None


def parse_datetime_value(value: Any) -> dt.datetime | None:
    text = clean_text(value)
    if not text:
        return None
    try:
        if text.endswith("Z"):
            return dt.datetime.fromisoformat(text[:-1] + "+00:00")
        return dt.datetime.fromisoformat(text)
    except ValueError:
        pass
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S"):
        try:
            return dt.datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def is_active_window(start: Any, end: Any) -> bool:
    parsed_start = parse_datetime_value(start)
    parsed_end = parse_datetime_value(end)
    if not parsed_start or not parsed_end:
        return False
    now = dt.datetime.now(parsed_start.tzinfo) if parsed_start.tzinfo else dt.datetime.now()
    if parsed_end.tzinfo and not now.tzinfo:
        now = now.replace(tzinfo=parsed_end.tzinfo)
    return parsed_start <= now <= parsed_end


def epoch_ms_to_iso(value: Any) -> str | None:
    if value is None or value == "":
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return clean_text(value)
    if number <= 0:
        return None
    return dt.datetime.fromtimestamp(number / 1000, dt.timezone.utc).isoformat().replace("+00:00", "Z")


def iter_geojson_lonlat(value: Any) -> Iterable[tuple[float, float]]:
    if not isinstance(value, list):
        return
    if len(value) >= 2 and all(isinstance(v, (int, float)) for v in value[:2]):
        yield float(value[0]), float(value[1])
        return
    for item in value:
        yield from iter_geojson_lonlat(item)


def geojson_centroid(geometry: dict[str, Any] | None) -> dict[str, float] | None:
    if not geometry:
        return None
    coords = list(iter_geojson_lonlat(geometry.get("coordinates")))
    if not coords:
        return None
    lon = sum(item[0] for item in coords) / len(coords)
    lat = sum(item[1] for item in coords) / len(coords)
    return {"lat": round(lat, 6), "lng": round(lon, 6)}


def outage_record(
    company_key: str,
    company: str,
    status: str,
    location: str | None,
    customers: Any,
    cause: Any,
    estimated_restoration_time: Any,
    outage_start_time: Any,
    source_url: str,
    outage_id: Any = None,
    coordinates: dict[str, float] | None = None,
    raw: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "company_key": company_key,
        "company": company,
        "status": status,
        "location": location or "Unknown location",
        "customers_affected": safe_int(customers),
        "cause": clean_text(cause),
        "estimated_restoration_time": clean_text(estimated_restoration_time),
        "outage_start_time": clean_text(outage_start_time),
        "outage_id": clean_text(outage_id),
        "coordinates": coordinates,
        "source_url": source_url,
        "raw": raw or {},
    }


def group_customers(properties: dict[str, Any]) -> int | None:
    groups = properties.get("groupOutages")
    if not isinstance(groups, list):
        return None
    total = 0
    found = False
    for group in groups:
        if not isinstance(group, dict):
            continue
        value = safe_int(group.get("AffectedCustomers"))
        if isinstance(value, int):
            total += value
            found = True
    return total if found else None


def feed_list(payload: Any, key: str | None, url: str) -> list[Any]:
    """The feed's own list, which may be empty. A reply without one is a failure, not "no outages"."""
    if key:
        found = payload.get(key) if isinstance(payload, dict) else None
    else:
        found = payload
    if isinstance(found, list):
        return found
    problem = payload.get("error") if isinstance(payload, dict) else None
    if problem:  # map servers send their errors with HTTP 200
        detail = problem.get("message") or problem.get("code") if isinstance(problem, dict) else problem
        raise nzfetch.FetchError(f"{url} answered with an error: {str(detail)[:200]}")
    raise json_reply.UnreadableReply(f"unexpected JSON from {url}: no list of outages")


def fetch_vector_outages(include_all: bool) -> list[dict[str, Any]]:
    feeds = [
        (
            "https://outagereporter.api.vector.co.nz/outagereporter/outages/shapes",
            "current",
            {"apikey": "o2AGN2LXeYbNvyE5cytNGX9INtcPLfj7"},
        )
    ]
    if include_all:
        feeds.append(
            (
                "https://outage-centre.api.vector.co.nz/v1/outages/planned-outages/shapes",
                "planned",
                {"apikey": "378657d8-674d-4e20-9fcc-4e23fdfdf224"},
            )
        )
    records: list[dict[str, Any]] = []
    for url, status, headers in feeds:
        payload = request_url_json(url, headers=headers)
        for feature in feed_list(payload, "features", url):
            if not isinstance(feature, dict):
                continue
            props = feature.get("properties") or {}
            centroid = geojson_centroid(feature.get("geometry"))
            location = None
            if centroid:
                location = f"approx {centroid['lat']:.5f}, {centroid['lng']:.5f}"
            outage_type = clean_text(props.get("outageType")) or status
            records.append(
                outage_record(
                    "vector",
                    "Vector",
                    outage_type.lower(),
                    location,
                    None,
                    outage_type,
                    None,
                    None,
                    url,
                    coordinates=centroid,
                    raw={"properties": props, "geometry_type": (feature.get("geometry") or {}).get("type")},
                )
            )
    return records


def fetch_wellington_outages(include_all: bool) -> list[dict[str, Any]]:
    url = "https://www.welectricity.co.nz/outages/getalloutages"
    payload = request_url_json(url)
    records: list[dict[str, Any]] = []
    for item in feed_list(payload, "unplannedOutages", url):
        status = clean_text(item.get("timeBasedStatus") or item.get("status") or "current") or "current"
        if not include_all and status.lower() != "current":
            continue
        records.append(
            outage_record(
                "wellington",
                "Wellington Electricity",
                status.lower(),
                item.get("suburbsText"),
                item.get("lastUpdatedCustomersAffected"),
                item.get("lastUpdatedComments"),
                item.get("lastUpdatedEta"),
                item.get("timeOfFault"),
                url,
                outage_id=item.get("id"),
                coordinates=item.get("location") if isinstance(item.get("location"), dict) else None,
                raw=item,
            )
        )
    for item in feed_list(payload, "plannedOutages", url):
        if clean_text(item.get("status")) == "Cancelled":
            continue
        start = item.get("alternateStartDateTime") if item.get("useAlternateDate") else item.get("outageStartDateTime")
        end = item.get("alternateEndDateTime") if item.get("useAlternateDate") else item.get("outageEndDateTime")
        if not include_all and not is_active_window(start, end):
            continue
        records.append(
            outage_record(
                "wellington",
                "Wellington Electricity",
                clean_text(item.get("timeBasedStatus") or item.get("status") or "planned") or "planned",
                item.get("suburbsText"),
                item.get("customersAffected"),
                item.get("reasonForOutage"),
                end,
                start,
                url,
                outage_id=item.get("distributorEventNumber") or item.get("id"),
                coordinates=item.get("location") if isinstance(item.get("location"), dict) else None,
                raw=item,
            )
        )
    return records


def fetch_orion_outages(include_all: bool) -> list[dict[str, Any]]:
    url = "https://www.oriongroup.co.nz/outages-and-support/outages/refresh-outages"
    payload = request_url_json(url)
    groups = [("CurrentOutages", "current")]
    if include_all:
        groups.append(("PlannedOutages", "planned"))
    records: list[dict[str, Any]] = []
    for key, status in groups:
        for item in feed_list(payload, key, url):
            if clean_text(item.get("JobStatus")) == "Cancelled":
                continue
            start = item.get("PlannedStart") if status == "planned" else item.get("TimeDown")
            end = first_value(item.get("PlannedEnd"), item.get("EstTimeUp"), item.get("TimeUp"))
            customers = item.get("MaxNumberOff") if status == "planned" else first_value(item.get("TotalNumberOff"), item.get("MaxNumberOff"))
            records.append(
                outage_record(
                    "orion",
                    "Orion",
                    status,
                    join_parts(item.get("Areas"), item.get("Streets")),
                    customers,
                    first_value(item.get("OutageCause"), item.get("PublicComments")),
                    end,
                    start,
                    url,
                    outage_id=item.get("IncidentRef") or item.get("Id"),
                    coordinates={"lat": item.get("Latitude"), "lng": item.get("Longitude")}
                    if item.get("Latitude") is not None and item.get("Longitude") is not None
                    else None,
                    raw=item,
                )
            )
    return records


def fetch_powerco_outages(include_all: bool) -> list[dict[str, Any]]:
    url = "https://outages.powerco.co.nz/server/rest/services/Hosted/Outages/FeatureServer/1/query"
    payload = request_url_json(
        url,
        params={
            "f": "json",
            "where": "1=1",
            "outFields": "*",
            "returnGeometry": "true",
            "orderByFields": "interruption_start_date DESC",
        },
    )
    records: list[dict[str, Any]] = []
    for feature in feed_list(payload, "features", url):
        attrs = feature.get("attributes") or {}
        status = "planned" if attrs.get("planned_outage") else "current"
        if not include_all and status == "planned":
            continue
        records.append(
            outage_record(
                "powerco",
                "Powerco",
                status,
                join_parts(attrs.get("suburb"), attrs.get("town"), attrs.get("feeder")),
                attrs.get("number_of_detail_records"),
                attrs.get("interruption_reason"),
                epoch_ms_to_iso(attrs.get("interruption_restore_date")),
                epoch_ms_to_iso(attrs.get("interruption_start_date")),
                url,
                outage_id=attrs.get("distributor_event_number") or attrs.get("objectid"),
                raw=attrs,
            )
        )
    return records


def fetch_aurora_outages(include_all: bool) -> list[dict[str, Any]]:
    feeds = [
        ("https://www.auroraenergy.co.nz/Umbraco/Api/Outage/currentCenterPoints", "current"),
    ]
    if include_all:
        feeds.append(("https://www.auroraenergy.co.nz/Umbraco/Api/Outage/plannedCenterPoints", "planned"))
    records: list[dict[str, Any]] = []
    for url, status in feeds:
        payload = request_url_json(url)
        for feature in feed_list(payload, "features", url):
            props = feature.get("properties") or {}
            if clean_text(props.get("eventStatus")) == "Cancelled":
                continue
            customers = first_value(
                props.get("currentAffectedCustomers"),
                props.get("plannedAffectedCustomers"),
                props.get("totalFaultAffectedCustomers"),
                group_customers(props),
            )
            if customers == 0:
                customers = group_customers(props) or customers
            records.append(
                outage_record(
                    "aurora",
                    "Aurora Energy",
                    status,
                    join_parts(props.get("suburbsAffected"), props.get("town"), props.get("streetsAffected")),
                    customers,
                    props.get("eventCause"),
                    props.get("endDateTime"),
                    props.get("startDateTime"),
                    url,
                    outage_id=props.get("eventNumber"),
                    coordinates=geojson_centroid(feature.get("geometry")),
                    raw=props,
                )
            )
    return records


def fetch_wel_outages(include_all: bool) -> list[dict[str, Any]]:
    url = "https://server.ourpower.co.nz/api/?FETCH_GROUPED_FAULTS"
    payload = request_url_json(
        url,
        method="POST",
        body={"application": "outages", "emit": True, "type": "FETCH_GROUPED_FAULTS"},
    )
    inner = payload.get("payload") if isinstance(payload, dict) else None
    grouped = feed_list(inner if isinstance(inner, dict) else payload, "groupedFaults", url)
    records: list[dict[str, Any]] = []
    for group in grouped:
        coordinates = None
        if group.get("lat") is not None and group.get("lng") is not None:
            coordinates = {"lat": group.get("lat"), "lng": group.get("lng")}
        for incident in group.get("incidents") or []:
            planned = incident.get("faultType") == 1
            start = incident.get("start")
            end = incident.get("end")
            if not include_all and planned and not is_active_window(start, end):
                continue
            status = "planned" if planned else "current"
            records.append(
                outage_record(
                    "wel",
                    "WEL Networks",
                    status,
                    join_parts(incident.get("suburb"), incident.get("street")) or (
                        f"approx {coordinates['lat']:.5f}, {coordinates['lng']:.5f}" if coordinates else None
                    ),
                    incident.get("propertiesAffected"),
                    incident.get("reason"),
                    end,
                    start,
                    url,
                    outage_id=incident.get("incidentReference"),
                    coordinates=coordinates,
                    raw=incident,
                )
            )
    return records


def fetch_unison_outages(include_all: bool) -> list[dict[str, Any]]:
    url = "https://www.unison.co.nz/api/outages"
    payload = request_url_json(url)
    records: list[dict[str, Any]] = []
    for item in feed_list(payload, None, url):
        state = clean_text(item.get("outageState") or item.get("outageStatus") or item.get("outageType")) or "unknown"
        state_key = state.lower()
        if state_key in ("cancelled", "completed"):
            continue
        if not include_all and state_key not in ("current", "ongoing"):
            continue
        records.append(
            outage_record(
                "unison",
                "Unison",
                state_key,
                join_parts(item.get("networkRegion"), item.get("areaAffected")),
                item.get("customersOff"),
                item.get("interruptionReason"),
                item.get("finishTime"),
                item.get("startTime"),
                url,
                outage_id=item.get("outageID"),
                raw={k: v for k, v in item.items() if k != "outageWindows"},
            )
        )
    return records


def fetch_counties_outages(include_all: bool) -> list[dict[str, Any]]:
    unplanned_url = "https://api.integration.countiesenergy.co.nz/user/v1.0/outages"
    planned_url = "https://api.integration.countiesenergy.co.nz/user/v1.0/shutdowns"
    records: list[dict[str, Any]] = []
    unplanned = request_url_json(unplanned_url)
    for item in feed_list(unplanned, "service_orders", unplanned_url):
        records.append(
            outage_record(
                "counties",
                "Counties Energy",
                "current",
                item.get("address"),
                item.get("customersAffected"),
                first_value(item.get("description"), item.get("crewStatus")),
                first_value(item.get("etrDateTime"), item.get("estimatedRestoration"), item.get("etrTime")),
                item.get("serviceOrderDateTime"),
                unplanned_url,
                outage_id=item.get("no"),
                coordinates={"lat": item.get("lat"), "lng": item.get("lng")}
                if item.get("lat") is not None and item.get("lng") is not None
                else None,
                raw={k: v for k, v in item.items() if k != "hull"},
            )
        )
    planned = request_url_json(planned_url)
    for item in feed_list(planned, "planned_outages", planned_url):
        periods = item.get("shutdownPeriods") or []
        start = periods[0].get("start") if periods and isinstance(periods[0], dict) else item.get("shutdownDateTime")
        end = periods[-1].get("end") if periods and isinstance(periods[-1], dict) else None
        if not include_all and not is_active_window(start, end):
            continue
        records.append(
            outage_record(
                "counties",
                "Counties Energy",
                "planned",
                item.get("address"),
                item.get("affectedCustomers"),
                first_value(item.get("projectType"), item.get("latestInformation")),
                end,
                start,
                planned_url,
                outage_id=item.get("id"),
                coordinates={"lat": item.get("lat"), "lng": item.get("lng")}
                if item.get("lat") is not None and item.get("lng") is not None
                else None,
                raw={k: v for k, v in item.items() if k != "hull"},
            )
        )
    return records


def fetch_top_outages(include_all: bool) -> list[dict[str, Any]]:
    url = "https://outages.topenergy.co.nz/api/outages/regions"
    payload = request_url_json(url)
    records: list[dict[str, Any]] = []
    if isinstance(payload, dict) and payload.get("no_results") is True:  # how this feed says "none"
        return records
    if isinstance(payload, dict) and ("active" in payload or "planned" in payload):
        payload = {"active": [], "planned": [], **payload}  # either list may be left out
    for item in feed_list(payload, "active", url):
        records.append(
            outage_record(
                "top",
                "Top Energy",
                "current",
                item.get("circuitName") or item.get("name"),
                item.get("customersCurrentlyOff"),
                first_value(item.get("additionalInformation"), "Unplanned outage"),
                item.get("endDateTime"),
                item.get("startDateTime"),
                url,
                outage_id=item.get("name"),
                raw=item,
            )
        )
    for item in feed_list(payload, "planned", url):
        if not include_all and not item.get("isActive"):
            continue
        records.append(
            outage_record(
                "top",
                "Top Energy",
                "planned",
                item.get("circuitName") or item.get("name"),
                item.get("customersCurrentlyOff"),
                first_value(item.get("additionalInformation"), "Planned outage"),
                item.get("endDateTime"),
                item.get("startDateTime"),
                url,
                outage_id=item.get("name"),
                raw=item,
            )
        )
    return records


OUTAGE_FETCHERS: dict[str, tuple[str, Callable[[bool], list[dict[str, Any]]]]] = {
    "vector": ("Vector", fetch_vector_outages),
    "wellington": ("Wellington Electricity", fetch_wellington_outages),
    "orion": ("Orion", fetch_orion_outages),
    "powerco": ("Powerco", fetch_powerco_outages),
    "aurora": ("Aurora Energy", fetch_aurora_outages),
    "wel": ("WEL Networks", fetch_wel_outages),
    "unison": ("Unison", fetch_unison_outages),
    "counties": ("Counties Energy", fetch_counties_outages),
    "top": ("Top Energy", fetch_top_outages),
}

OUTAGE_COMPANY_ALIASES = {
    "welectricity": "wellington",
    "wellington-electricity": "wellington",
    "wel-networks": "wel",
    "counties-energy": "counties",
    "top-energy": "top",
    "topenergy": "top",
}

_OTHER_SKILL = "not read by this command; use the nz-utility-outages skill: outages --utility {}"
OUTAGE_UNSUPPORTED = {
    "northpower": _OTHER_SKILL.format("northpower"),
    "mainpower": _OTHER_SKILL.format("mainpower"),
    "network-tasman": _OTHER_SKILL.format("networktasman"),
    "electra": _OTHER_SKILL.format("electra"),
    "network-waitaki": _OTHER_SKILL.format("networkwaitaki"),
    "waipa": _OTHER_SKILL.format("waipa"),
    "alpine": _OTHER_SKILL.format("alpine"),
    "ea-networks": _OTHER_SKILL.format("eanetworks"),
    "firstlight": _OTHER_SKILL.format("firstlight"),
    "marlborough": "no readable outage feed found; check the company's own site",
    "marlborough-lines": "no readable outage feed found; check the company's own site",
    "westpower": "its outage page refuses automated access; check the company's own site",
}
OUTAGE_GAP_NOTE = (
    "This covers only the networks named here and only what they publish. It does not show that the power is on anywhere. "
    "Other networks are in the nz-utility-outages skill or have no readable feed."
)


def resolve_outage_company(raw: str) -> str:
    key = raw.strip().lower().replace("_", "-").replace(" ", "-")
    return OUTAGE_COMPANY_ALIASES.get(key, key)


def error_body(exc: urllib.error.HTTPError, size: int) -> str:
    """The start of an HTTP error's page, or nothing if the server stops partway through it."""
    try:
        return exc.read(size).decode("utf-8", "replace")
    except (OSError, http.client.HTTPException):
        return ""


def fetch_company_outages(company_key: str, include_all: bool) -> tuple[list[dict[str, Any]], str | None]:
    label, fetcher = OUTAGE_FETCHERS[company_key]
    try:
        return fetcher(include_all), None
    except urllib.error.HTTPError as e:
        detail = error_body(e, 6000)[:180]
        return [], f"{label}: HTTP {e.code} {detail}".strip()
    except urllib.error.URLError as e:
        return [], f"{label}: network error {e.reason}"
    except json.JSONDecodeError as e:
        return [], f"{label}: invalid JSON ({e})"
    except TimeoutError as e:
        return [], f"{label}: timeout ({e})"
    except Exception as e:
        return [], f"{label}: {type(e).__name__}: {e}"


def record_matches_region(record: dict[str, Any], region: str) -> bool:
    needle = region.strip().lower()
    haystack = [
        record.get("company"),
        record.get("location"),
        record.get("cause"),
        record.get("outage_id"),
        json.dumps(record.get("raw") or {}, ensure_ascii=False),
    ]
    return any(needle in str(value).lower() for value in haystack if value)


def cmd_outages(args: argparse.Namespace) -> None:
    started = time.perf_counter()
    errors: list[str] = []
    if args.company:
        company_key = resolve_outage_company(args.company)
        if company_key in OUTAGE_UNSUPPORTED:
            data = {
                "source": "NZ lines-company public outage feeds",
                "count": 0,
                "companies_queried": [],
                "region_filter": args.region,
                "include_scheduled": args.all,
                "elapsed_ms": round((time.perf_counter() - started) * 1000),
                "outages": [],
                "errors": [f"{args.company}: {OUTAGE_UNSUPPORTED[company_key]}"],
                "coverage_note": OUTAGE_GAP_NOTE,
            }
            emit(data, args.json, render_outages)
            raise SystemExit(7)
        if company_key not in OUTAGE_FETCHERS:
            valid = ", ".join(sorted(OUTAGE_FETCHERS))
            die(f"unknown outage company '{args.company}'. Supported companies: {valid}")
        company_keys = [company_key]
    else:
        company_keys = list(OUTAGE_FETCHERS)

    outages: list[dict[str, Any]] = []
    for company_key in company_keys:
        company_outages, error = fetch_company_outages(company_key, args.all)
        if error:
            errors.append(error)
        outages.extend(company_outages)

    if args.region:
        outages = [record for record in outages if record_matches_region(record, args.region)]

    outages.sort(key=lambda item: (item.get("company") or "", item.get("status") or "", item.get("outage_start_time") or ""))
    data = {
        "source": "NZ lines-company public outage feeds",
        "count": len(outages),
        "companies_queried": [OUTAGE_FETCHERS[key][0] for key in company_keys],
        "region_filter": args.region,
        "include_scheduled": args.all,
        "elapsed_ms": round((time.perf_counter() - started) * 1000),
        "outages": outages,
        "errors": errors,
        "coverage_note": OUTAGE_GAP_NOTE,
    }
    emit(data, args.json, render_outages)
    if company_keys and len(errors) == len(company_keys):
        low_errors = [e.lower() for e in errors]
        if all("blocked" in e or "ratelimited" in e or "rate_limited" in e or "http 429" in e or "http 403" in e for e in low_errors):
            raise SystemExit(4)
        if all("invalid json" in e or "unexpected json" in e or "non-finite" in e for e in low_errors):
            raise SystemExit(6)
        raise SystemExit(5)


def http_probe(
    url: str,
    *,
    timeout: int = 15,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    data: bytes | None = None,
) -> dict[str, Any]:
    req_headers = {
        "User-Agent": nzfetch.DEFAULT_UA,
        "Accept": "application/json, text/html, */*",
        "Accept-Language": "en-NZ,en;q=0.8",
        "Accept-Encoding": "identity",
    }
    if headers:
        req_headers.update(headers)
    request_obj = urllib.request.Request(url, data=data, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(request_obj, timeout=timeout) as response:
            body = response.read(6000)
            status = response.status
            content_type = response.headers.get("Content-Type", "")
            final_url = response.geturl()
    except urllib.error.HTTPError as e:
        body = error_body(e, 6000).encode()
        status = e.code
        content_type = e.headers.get("Content-Type", "")
        final_url = e.geturl()
    except urllib.error.URLError as e:
        return {"url": url, "ok": False, "error": f"network error: {e.reason}"}
    except TimeoutError as e:
        return {"url": url, "ok": False, "error": f"timeout: {e}"}

    text = body.decode("utf-8", "replace")
    lower = text.lower()
    signals = []
    if "where's the viz" in lower or "could not be found" in lower or "removed or renamed" in lower:
        signals.append("tableau_removed_or_renamed")
    if "awswaf" in lower or "captcha" in lower:
        signals.append("bot_challenge")
    return {
        "url": url,
        "final_url": final_url,
        "ok": 200 <= status < 300,
        "status_code": status,
        "content_type": content_type,
        "signals": signals,
    }


def energy_margin_checks(timeout: int) -> list[dict[str, Any]]:
    viz_location = (
        "https://public.tableau.com/views/Energymargin/Energymargin"
        "?%3AshowVizHome=no&%3Aembed=y&%3Adisplay_count=n&%3Aorigin=viz_share_link&%3Aredirect=auth"
    )
    return [
        http_probe(EA_ENERGY_MARGIN_DASHBOARD, timeout=timeout),
        http_probe(EA_ENERGY_MARGIN_ARTICLE, timeout=timeout),
        http_probe(TABLEAU_ENERGY_MARGIN_VIEW, timeout=timeout),
        http_probe(TABLEAU_ENERGY_MARGIN_PROFILE_API, timeout=timeout),
        http_probe(
            TABLEAU_ENERGY_MARGIN_VIZQL,
            timeout=timeout,
            method="POST",
            data=b"",
            headers={
                "Accept": "application/json",
                "Content-Type": "application/x-www-form-urlencoded",
                "Referer": TABLEAU_ENERGY_MARGIN_VIEW,
                "Tableau-Viz-Location": viz_location,
                "Tableau-Viz-Path": "/w/Energymargin#0",
            },
        ),
    ]


def cmd_energy_margin(args: argparse.Namespace) -> None:
    started = time.perf_counter()
    from_date = parse_date(args.from_date).isoformat() if args.from_date else None
    to_date = parse_date(args.to_date).isoformat() if args.to_date else None
    if from_date and to_date and to_date < from_date:
        die("--to must be on or after --from")
    company_filter = None
    if args.company:
        key = args.company.strip().lower()
        company_filter = ENERGY_MARGIN_COMPANIES.get(key)
        if not company_filter:
            valid = ", ".join(sorted(ENERGY_MARGIN_COMPANIES))
            die(f"unknown energy-margin company '{args.company}'. Supported companies: {valid}")

    retail_margins = retail.margins(company_filter)
    checks = energy_margin_checks(args.timeout)
    tableau_view = next((item for item in checks if item.get("url") == TABLEAU_ENERGY_MARGIN_VIEW), {})
    profile_api = next((item for item in checks if item.get("url") == TABLEAU_ENERGY_MARGIN_PROFILE_API), {})
    vizql = next((item for item in checks if item.get("url") == TABLEAU_ENERGY_MARGIN_VIZQL), {})
    removed = "tableau_removed_or_renamed" in (tableau_view.get("signals") or [])
    unavailable = removed or profile_api.get("status_code") == 404 or vizql.get("status_code") == 404

    status = "source_unavailable" if unavailable else "source_probe_inconclusive"
    reason = (
        "The official Authority-linked Tableau workbook/profile and VizQL session endpoints return 404. "
        "No official machine-readable per-company energy-margin rows are available from this public surface."
        if unavailable
        else "The official Tableau workbook did not yield machine-readable per-company rows from this probe."
    )
    alternatives = ENERGY_MARGIN_ALTERNATIVES
    if company_filter:
        # Keep only alternatives that cover the requested company (all cover it except
        # the four-company net-profit list, which omits Manawa/Nova).
        alternatives = [
            alt
            for alt in alternatives
            if "reference_values_million_nzd" not in alt
            or company_filter in alt["reference_values_million_nzd"]
        ]
    data = {
        "source": "Electricity Authority gentailer energy margin dashboard/article",
        "source_url": EA_ENERGY_MARGIN_DASHBOARD,
        "article_url": EA_ENERGY_MARGIN_ARTICLE,
        "tableau_url": "https://public.tableau.com/app/profile/electricity.authority/viz/Energymargin/Energymargin",
        "status": status,
        "reason": reason,
        "company_filter": company_filter,
        "from": from_date,
        "to": to_date,
        "count": 0,
        "energy_margins": [],
        "guidance": ENERGY_MARGIN_GUIDANCE,
        "aggregate_energy_margin": ENERGY_MARGIN_AGGREGATE,
        "alternatives": alternatives,
        "retail_margins": retail_margins,
        "source_checks": checks,
        "caveats": [
            "This command does not reconstruct margins from prices and generation volumes.",
            "This command does not ship copied chart values or third-party preserved data.",
            "The per-company energy-margin split is not officially machine-retrievable; use 'alternatives' for related official per-company data.",
            "When the Authority publishes an official CSV/API feed, wire that feed here before returning rows.",
        ],
        "elapsed_ms": round((time.perf_counter() - started) * 1000),
    }
    emit(data, args.json, render_energy_margin)


def money(value: Any) -> str:
    if value is None:
        return "-"
    try:
        return f"${float(value):,.2f}"
    except Exception:
        return str(value)


def render_spot(data: dict[str, Any]) -> str:
    prices = data.get("prices") or []
    if not prices:
        return "No regional spot prices returned."
    def when(item: dict[str, Any]) -> str:
        return f"{item.get('timestamp') or 'time not given'}  TP{item.get('trading_period')}"

    together = len({when(item) for item in prices}) == 1
    lines = [f"EM6 regional spot prices: {len(prices)} region(s) ({data.get('elapsed_ms')} ms)"]
    if together:
        lines.append(f"Timestamp: {when(prices[0])}")
    lines += [f"WARNING: {warning}" for warning in data.get("warnings") or []]
    lines.append("")
    for item in prices:
        lines.append(
            f"{str(item.get('grid_zone_id')).rjust(2)}  "
            f"{str(item.get('grid_zone_name')).ljust(14)} "
            + (f"{money(item.get('dollars_per_mwh'))}/MWh" if as_float(item.get("dollars_per_mwh")) is not None else "no price")
            + ("" if together else f"  at {when(item)}")
        )
    return "\n".join(lines)


def render_carbon(data: dict[str, Any]) -> str:
    readings = data.get("readings") or []
    if not readings:
        return "No carbon intensity readings returned."
    latest = readings[0]

    def given(key: str, unit: str = "") -> str:
        return "not given" if as_float(latest.get(key)) is None else f"{latest[key]}{unit}"

    lines = [
        f"EM6 current carbon intensity ({data.get('elapsed_ms')} ms)",
        f"Timestamp: {latest.get('timestamp') or 'not given'}  TP{latest.get('trading_period') or ' not given'}",
        *(f"WARNING: {warning}" for warning in data.get("warnings") or []),
        f"Carbon intensity: {latest.get('nz_carbon_gkwh')} gCO2/kWh",
        f"Renewable generation: {given('nz_renewable', '%')}",
        f"24h range: {given('min_24hrs_gkwh')} - {given('max_24hrs_gkwh')} gCO2/kWh",
    ]
    return "\n".join(lines)


def render_demand(data: dict[str, Any]) -> str:
    rows = data.get("demand") or []
    summary = data.get("summary") or {}
    lines = [
        f"EMI demand for {data.get('region_filter')}: {data.get('count')} trading periods ({data.get('elapsed_ms')} ms)",
        f"Range: {data.get('from')} to {data.get('to')}",
    ]
    if rows:
        lines.append(
            f"Total {summary.get('total_gwh')} GWh  "
            f"peak {summary.get('peak_gwh')} GWh ({summary.get('peak_average_mw')} MW avg) "
            f"at {summary.get('peak_period_start')}"
        )
    lines += [f"WARNING: {warning}" for warning in data.get("warnings") or []]
    lines.append("")
    for item in rows[:24]:
        lines.append(
            f"{item.get('period_start')}  {item.get('region_id', '').ljust(3)}  "
            f"{item.get('demand_gwh'):.3f} GWh  {item.get('average_mw'):,.1f} MW avg" + ("  (EMI label, not a clock time)" if item.get("time_is_label") else "")
        )
    if len(rows) > 24:
        lines.append(f"... {len(rows) - 24} more rows; use --json for full output")
    return "\n".join(lines).rstrip()


def render_prices(data: dict[str, Any]) -> str:
    prices = data.get("prices") or []
    lines = [
        f"EMI prices for {data.get('node')}: {data.get('count')} trading periods ({data.get('elapsed_ms')} ms)",
        f"Range: {data.get('from')} to {data.get('to')}",
    ]
    summary = data.get("summary") or {}
    if prices:
        lines.append(
            f"Average {money(summary.get('average'))}/MWh  "
            f"min {money(summary.get('min'))}  max {money(summary.get('max'))}"
        )
    lines += [f"WARNING: {warning}" for warning in data.get("warnings") or []]
    interim = data.get("interim_dates") or []
    if interim:
        lines.append("Includes interim prices, which EMI may still change, on: " + ", ".join(interim[:10])
                     + (f" and {len(interim) - 10} more days (use --json)" if len(interim) > 10 else ""))
    lines.append("")
    for item in prices[:24]:
        lines.append(
            f"{item.get('trading_date')} TP{str(item.get('trading_period')).rjust(2)}  "
            f"{money(item.get('dollars_per_mwh'))}/MWh"
        )
    if len(prices) > 24:
        lines.append(f"... {len(prices) - 24} more rows; use --json for full output")
    return "\n".join(lines).rstrip()


def render_generation(data: dict[str, Any]) -> str:
    lines = [
        f"EMI generation output by plant: {data.get('month')} ({data.get('elapsed_ms')} ms)",
        f"Total: {data.get('total_gwh')} GWh" if data.get("total_gwh") is not None else "Total: not known",
    ]
    lines += [f"WARNING: {warning}" for warning in data.get("warnings") or []]
    if data.get("fuel_filter"):
        lines.append(f"Fuel filter: {data.get('fuel_filter')}")
    lines.append("")
    lines.append("Fuel totals")
    for item in data.get("fuel_totals") or []:
        lines.append(f"{item['fuel_type'].ljust(14)} {item['gwh']:>10,.3f} GWh  {item['share_pct']:>5.2f}%")
    lines.append("")
    lines.append(f"Top plants ({data.get('returned_plants')} of {data.get('total_plants')})")
    for item in data.get("plants") or []:
        lines.append(f"{item['plant'].ljust(24)} {item['fuel_type'].ljust(12)} {item['gwh']:>10,.3f} GWh")
    return "\n".join(lines).rstrip()


def number(value: Any, decimals: int = 3) -> str:
    if value is None:
        return "-"
    if isinstance(value, int):
        return f"{value:,}"
    if isinstance(value, float):
        return f"{value:,.{decimals}f}"
    return str(value)


def dg_filter_label(data: dict[str, Any]) -> str:
    filters = data.get("filters") or {}
    return (
        f"fuel={filters.get('fuel')} market_segment={filters.get('market_segment')} "
        f"capacity={filters.get('capacity')} region_type={filters.get('region_type')}"
    )


def render_dg_rows(rows: list[dict[str, Any]], limit: int = 24) -> list[str]:
    lines = []
    for item in rows[:limit]:
        lines.append(
            f"{item.get('month_end')}  {str(item.get('region_id') or '').ljust(6)} "
            f"{str(item.get('region_name') or '').ljust(22)[:22]} "
            f"ICPs {number(item.get('icp_count'), 0).rjust(8)}  "
            f"capacity {number(item.get('total_capacity_mw')).rjust(10)} MW  "
            f"new {number(item.get('new_installation_count'), 0).rjust(6)}"
        )
    if len(rows) > limit:
        lines.append(f"... {len(rows) - limit} more rows; use --json for full output")
    return lines


def render_dg_trends(data: dict[str, Any]) -> str:
    rows = data.get("trends") or []
    summary = data.get("summary") or {}
    lines = [
        f"EMI distributed generation trends: {data.get('count')} row(s) ({data.get('elapsed_ms')} ms)",
        dg_filter_label(data),
        f"EMI run: {data.get('emi_run_at') or '-'}",
        f"Range: {summary.get('first_month_end') or '-'} to {summary.get('latest_month_end') or '-'}",
        "",
    ]
    lines.extend(render_dg_rows(rows))
    lines.append("")
    lines.append("Caveat: market segments are not mutually exclusive; Solar+Batteries categories changed in Nov 2023.")
    return "\n".join(lines).rstrip()


def render_dg_latest(data: dict[str, Any]) -> str:
    rows = data.get("latest") or []
    lines = [
        f"EMI distributed generation latest month: {data.get('latest_month_end') or '-'} ({data.get('elapsed_ms')} ms)",
        dg_filter_label(data),
        f"EMI run: {data.get('emi_run_at') or '-'}",
        "",
    ]
    lines.extend(render_dg_rows(rows))
    return "\n".join(lines).rstrip()


def render_dg_summary(data: dict[str, Any]) -> str:
    summary = data.get("summary") or {}
    yearly = data.get("yearly") or []
    lines = [
        f"EMI distributed generation summary: {data.get('count')} row(s) ({data.get('elapsed_ms')} ms)",
        dg_filter_label(data),
        f"Range: {summary.get('first_month_end') or '-'} to {summary.get('latest_month_end') or '-'}",
        f"Latest ICPs: {number(summary.get('latest_icp_count'), 0)}  "
        f"capacity: {number(summary.get('latest_total_capacity_mw'))} MW  "
        f"new installations in rows: {number(summary.get('total_new_installation_count'), 0)}",
    ]
    if yearly:
        lines.append("")
        lines.append("Yearly")
        for item in yearly[:30]:
            lines.append(
                f"{item.get('year')} {str(item.get('region_id') or '').ljust(6)} "
                f"ICPs {number(item.get('end_icp_count'), 0).rjust(8)}  "
                f"change {number(item.get('icp_count_change'), 0).rjust(7)}  "
                f"capacity {number(item.get('end_total_capacity_mw')).rjust(10)} MW  "
                f"new {number(item.get('new_installation_count'), 0).rjust(7)}"
            )
        if len(yearly) > 30:
            lines.append(f"... {len(yearly) - 30} more rows; use --json for full output")
    lines.append("")
    lines.append("Caveat: market segments are not mutually exclusive; Solar+Batteries categories changed in Nov 2023.")
    return "\n".join(lines).rstrip()


def render_outages(data: dict[str, Any]) -> str:
    outages = data.get("outages") or []
    mode = "current, scheduled, and recent" if data.get("include_scheduled") else "current"
    if not outages:
        lines = [
            f"No {mode} outages listed by the networks that answered. Asked: "
            f"{', '.join(data.get('companies_queried') or []) or 'none'} ({data.get('elapsed_ms')} ms)."
        ]
    else:
        lines = [
            f"NZ lines-company outages: {len(outages)} {mode} record(s) from "
            f"{len(data.get('companies_queried') or [])} feed(s) ({data.get('elapsed_ms')} ms)"
        ]
        if data.get("region_filter"):
            lines.append(f"Region filter: {data.get('region_filter')}")
        lines.append("")
        for item in outages:
            parts = [
                item.get("company") or "Unknown company",
                item.get("status") or "unknown",
                item.get("location") or "Unknown location",
            ]
            customers = item.get("customers_affected")
            if customers is not None:
                parts.append(f"{customers} customers")
            if item.get("cause"):
                parts.append(f"cause {item.get('cause')}")
            if item.get("outage_start_time"):
                parts.append(f"start {item.get('outage_start_time')}")
            if item.get("estimated_restoration_time"):
                parts.append(f"ETR {item.get('estimated_restoration_time')}")
            if item.get("outage_id"):
                parts.append(f"id {item.get('outage_id')}")
            lines.append(" | ".join(str(part) for part in parts if part))
    if data.get("errors"):
        lines.append("")
        lines.append("Warnings:")
        lines.extend(str(error) for error in data["errors"])
    if data.get("coverage_note"):
        lines.extend(["", data["coverage_note"]])
    return "\n".join(lines).rstrip()


def render_retail_margins(data: dict[str, Any]) -> list[str]:
    lines = ["", f"{data.get('measure')} ({data.get('units')}): {data.get('status')}", str(data.get("note") or "")]
    for key in ("by_retailer", "by_brand", "by_region"):
        for row in data.get(key) or []:
            name = " / ".join(str(row[k]) for k in ("retailer", "brand", "customer_segment", "region") if row.get(k))
            lines.append(f"  {row['period_start']}  {name}: {row['margin_nzd_per_mwh']:.2f}")
    lines.extend(f"  {error}" for error in data.get("errors") or [])
    return lines


def render_energy_margin(data: dict[str, Any]) -> str:
    rows = data.get("energy_margins") or []
    lines = [
        f"EA gentailer energy margins: {data.get('status')} ({data.get('elapsed_ms')} ms)",
        f"Source: {data.get('source_url')}",
    ]
    if data.get("company_filter"):
        lines.append(f"Company filter: {data.get('company_filter')}")
    if rows:
        lines.append("")
        for item in rows:
            lines.append(
                f"{item.get('period') or '-'}  {item.get('company') or '-'}  "
                f"{number(item.get('energy_margin_million_nzd'))} $m"
            )
    else:
        lines.append(data.get("reason") or "No official energy-margin rows returned.")
        lines.extend(render_retail_margins(data.get("retail_margins") or {}))
        if data.get("guidance"):
            lines.append("")
            lines.append(data["guidance"])
        agg = data.get("aggregate_energy_margin") or {}
        if agg:
            lo, hi = (agg.get("weekly_range_million_nzd") or [None, None])[:2]
            lines.append("")
            lines.append(
                f"Official EA aggregate ({agg.get('period')}): ${lo}-{hi}m/week, "
                f"avg ${agg.get('weekly_average_million_nzd')}m across all gentailers combined."
            )
        alternatives = data.get("alternatives") or []
        if alternatives:
            lines.append("")
            lines.append("Where to get official per-company data instead:")
            for alt in alternatives:
                lines.append(f"- {alt.get('what')} ({alt.get('metric')})")
                refs = alt.get("reference_values_million_nzd") or {}
                for company, value in refs.items():
                    sign = "-" if value < 0 else ""
                    lines.append(f"    {company}: {sign}${abs(value)}m")
                if alt.get("source_url"):
                    lines.append(f"    {alt['source_url']}")
                for label, url in (alt.get("source_urls") or {}).items():
                    lines.append(f"    {label}: {url}")
        lines.append("")
        lines.append("Checked official surfaces:")
        for check in data.get("source_checks") or []:
            status = check.get("status_code") if check.get("status_code") is not None else check.get("error")
            signals = ", ".join(check.get("signals") or [])
            suffix = f" [{signals}]" if signals else ""
            lines.append(f"- {status} {check.get('url')}{suffix}")
    return "\n".join(lines).rstrip()


class SolarCommandError(Exception):
    def __init__(self, code: int, message: str, retry_after: str | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.retry_after = retry_after


def solar_fail(args: argparse.Namespace, exc: SolarCommandError, source_url: str) -> None:
    if getattr(args, "json", False):
        meta = provenance(source_url, SOLAR_PUBLISHER, licence=SOLAR_LICENCE)
        meta["units"] = SOLAR_UNITS
        meta["suppression"] = SOLAR_SUPPRESSION_NOTE
        payload = error_envelope(
            exc.code, exc.message, meta, retry_after=exc.retry_after
        )
        print(json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False))
    else:
        print(f"nz-electricity: {exc.message}", file=sys.stderr)
    raise SystemExit(exc.code)


def solar_fold(value: str) -> str:
    return re.sub(r"\s+", " ", value.strip()).casefold()


def canonical_market_segment(raw: str) -> str:
    text = raw.strip()
    if not text:
        raise SolarCommandError(2, "invalid market segment: value is empty")
    canonical = SOLAR_SEGMENT_ALIASES.get(text.casefold())
    if canonical is None:
        allowed = ", ".join(SOLAR_SEGMENTS)
        raise SolarCommandError(2, f"invalid market segment {raw!r}; expected one of {allowed}")
    return canonical


def resolve_street_limit(raw: str | None) -> int:
    if raw is None:
        return SOLAR_STREET_DEFAULT_LIMIT
    text = raw.strip()
    if not re.fullmatch(r"[0-9]+", text):
        raise SolarCommandError(2, f"invalid street limit {raw!r}; expected a positive integer")
    value = int(text)
    if value <= 0:
        raise SolarCommandError(2, f"invalid street limit {raw!r}; expected a positive integer")
    if value > SOLAR_STREET_MAX_LIMIT:
        raise SolarCommandError(
            7,
            f"refusing an unbounded street dump: --limit {value} exceeds the hard maximum of {SOLAR_STREET_MAX_LIMIT}",
        )
    return value


def clean_region_query(raw: str | None) -> str | None:
    if raw is None:
        return None
    text = re.sub(r"\s+", " ", raw.strip())
    if not text:
        raise SolarCommandError(2, "invalid region: value is empty")
    if len(text) > 120:
        raise SolarCommandError(2, "invalid region: value is too long")
    return text


def clean_sa2(raw: str | None) -> str | None:
    if raw is None:
        return None
    text = raw.strip()
    if not text:
        raise SolarCommandError(2, "invalid SA2 code: value is empty")
    if not re.fullmatch(r"[0-9]{6}", text):
        raise SolarCommandError(2, f"invalid SA2 code {raw!r}; expected a 6-digit Statistical Area 2 code")
    return text


def parse_solar_measure(raw: str, *, allow_blank: bool) -> int | float | str | None:
    text = raw.strip()
    if text == SOLAR_SUPPRESSED:
        return SOLAR_SUPPRESSED
    if text == "":
        if allow_blank:
            return None
        raise SolarCommandError(6, "schema failure: solar measure is blank")
    if re.fullmatch(r"[0-9]+", text):
        return int(text)
    if re.fullmatch(r"[0-9]+\.[0-9]+", text):
        value = float(text)
        rendered = format(value, "f").rstrip("0").rstrip(".")
        expected = text.rstrip("0").rstrip(".")
        if rendered != expected:
            return text
        return value
    raise SolarCommandError(6, f"schema failure: unrecognised solar measure {raw!r}")


def parse_solar_row(raw: dict[str, str | None], columns: tuple[str, ...], line_no: int) -> dict[str, Any]:
    if None in raw:
        raise SolarCommandError(6, f"schema failure: solar CSV row {line_no} has extra columns")
    values: dict[str, str] = {}
    for column in columns:
        cell = raw.get(column)
        if cell is None:
            raise SolarCommandError(6, f"schema failure: solar CSV row {line_no} is missing {column}")
        values[column] = cell
    segment = values["MarketSegment"].strip()
    if segment not in SOLAR_SEGMENTS:
        raise SolarCommandError(
            6,
            f"schema failure: solar CSV row {line_no} has market segment {segment!r}",
        )
    icps = parse_solar_measure(values["ICPs"], allow_blank=False)
    avg = parse_solar_measure(values["GenerationCapacityKilowattsAvg"], allow_blank=False)
    total = parse_solar_measure(values["GenerationCapacityKilowattsSum"], allow_blank=True)
    if columns == SOLAR_REGION_COLUMNS:
        region_type = values["RegionType"].strip()
        region_code = values["RegionCode"].strip()
        region = values["Region"].strip()
        if not region_type or not region_code or not region:
            raise SolarCommandError(6, f"schema failure: solar CSV row {line_no} has an empty region field")
        return {
            "region_type": region_type,
            "region_code": region_code,
            "region": region,
            "market_segment": segment,
            "icps": icps,
            "generation_capacity_kilowatts_avg": avg,
            "generation_capacity_kilowatts_sum": total,
        }
    sa2_code = values["StatisticalArea2Code"].strip()
    sa2_name = values["StatisticalArea2Name"].strip()
    street = values["PhysicalAddressStreet"].strip()
    if not re.fullmatch(r"[0-9]{6}", sa2_code):
        raise SolarCommandError(6, f"schema failure: solar CSV row {line_no} has SA2 code {sa2_code!r}")
    if not sa2_name or not street:
        raise SolarCommandError(6, f"schema failure: solar CSV row {line_no} has an empty street field")
    return {
        "statistical_area_2_code": sa2_code,
        "statistical_area_2_name": sa2_name,
        "physical_address_street": street,
        "market_segment": segment,
        "icps": icps,
        "generation_capacity_kilowatts_avg": avg,
        "generation_capacity_kilowatts_sum": total,
    }


def iter_solar_rows(text: str, columns: tuple[str, ...], max_rows: int) -> Iterable[dict[str, Any]]:
    if not text.strip():
        raise SolarCommandError(6, "schema failure: solar CSV was empty")
    reader = csv.DictReader(io.StringIO(text), strict=True)
    try:
        header = list(reader.fieldnames or [])
    except csv.Error as exc:
        raise SolarCommandError(6, f"schema failure: solar CSV is damaged: {exc}") from exc
    if header != list(columns):
        raise SolarCommandError(
            6,
            f"schema failure: solar CSV header {header} did not match {list(columns)}",
        )
    count = 0
    try:
        for raw in reader:
            count += 1
            if count > max_rows:
                raise SolarCommandError(
                    7,
                    f"refusing solar CSV above the {max_rows}-row bound",
                )
            yield parse_solar_row(raw, columns, count + 1)
    except csv.Error as exc:
        raise SolarCommandError(6, f"schema failure: solar CSV is damaged: {exc}") from exc


def parse_solar_csv(text: str, columns: tuple[str, ...], max_rows: int) -> list[dict[str, Any]]:
    return list(iter_solar_rows(text, columns, max_rows))


def fetch_solar_csv(url: str, max_bytes: int, timeout: int) -> str:
    try:
        body, _content_type, final_url = nzfetch.fetch_bytes(
            url,
            timeout=timeout,
            accept="text/csv,text/plain,*/*",
            headers={"User-Agent": UA},
            browser_headers=False,
            allowed_hosts=SOLAR_HOSTS,
            max_bytes=max_bytes,
            expect_json=False,
        )
    except nzfetch.RateLimited as exc:
        raise SolarCommandError(
            4,
            f"network error: rate limited: {exc}",
            retry_after=exc.retry_after,
        ) from exc
    except nzfetch.Blocked as exc:
        raise SolarCommandError(4, f"network error: {exc}") from exc
    except nzfetch.ResponseTooLarge as exc:
        raise SolarCommandError(
            7,
            f"refusing solar CSV larger than {max_bytes} bytes",
        ) from exc
    except nzfetch.FetchError as exc:
        raise SolarCommandError(5, f"upstream unavailable: {exc}") from exc
    final_host = urllib.parse.urlparse(final_url).hostname
    if final_host != SOLAR_BLOB_HOST:
        raise SolarCommandError(
            5,
            f"upstream unavailable: solar CSV redirect left {SOLAR_BLOB_HOST}",
        )
    if len(body) > max_bytes:
        raise SolarCommandError(7, f"refusing solar CSV larger than {max_bytes} bytes")
    stripped = body.lstrip()
    if not stripped:
        raise SolarCommandError(6, "schema failure: solar CSV was empty")
    if stripped.startswith(b"<"):
        raise SolarCommandError(6, "schema failure: solar response was HTML, not a CSV")
    try:
        return body.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise SolarCommandError(6, f"schema failure: solar CSV is not UTF-8: {exc}") from exc


def solar_meta(source_url: str, matched_count: int, returned_count: int) -> dict[str, Any]:
    meta: dict[str, Any] = provenance(source_url, SOLAR_PUBLISHER, licence=SOLAR_LICENCE)
    meta["units"] = SOLAR_UNITS
    meta["suppression"] = SOLAR_SUPPRESSION_NOTE
    meta["matched_count"] = matched_count
    meta["returned_count"] = returned_count
    meta["truncated"] = matched_count > returned_count
    return meta


def format_solar_measure(value: Any) -> str:
    if value is None:
        return "-"
    if value == SOLAR_SUPPRESSED:
        return SOLAR_SUPPRESSED
    return str(value)


def render_solar(data: dict[str, Any], kind: str) -> str:
    meta = data["meta"]
    label = "region" if kind == "region" else "street"
    lines = [
        f"EMI solar installations by {label}: {meta.get('returned_count')} of {meta.get('matched_count')} row(s)",
        f"Source: {meta.get('publisher')} ({meta.get('licence')}) {meta.get('source_url')}",
        str(meta.get("units") or ""),
        str(meta.get("suppression") or ""),
    ]
    if meta.get("truncated"):
        lines.append(
            "Result limit reached. Narrow the Statistical Area 2 filter, or raise --limit up to the hard maximum."
        )
    lines.append("")
    for row in data.get("results") or []:
        measures = (
            f"ICPs {format_solar_measure(row.get('icps'))}  "
            f"avg {format_solar_measure(row.get('generation_capacity_kilowatts_avg'))} kW  "
            f"sum {format_solar_measure(row.get('generation_capacity_kilowatts_sum'))} kW"
        )
        if kind == "region":
            lines.append(
                f"{row.get('region_type')}  {row.get('region_code')}  {row.get('region')}  "
                f"{row.get('market_segment')}  {measures}"
            )
        else:
            lines.append(
                f"{row.get('statistical_area_2_code')}  {row.get('statistical_area_2_name')}  "
                f"{row.get('physical_address_street')}  {row.get('market_segment')}  {measures}"
            )
    return "\n".join(lines).rstrip()


def filter_solar_regions(
    rows: Iterable[dict[str, Any]],
    *,
    region: str | None,
    market_segment: str | None,
) -> list[dict[str, Any]]:
    selected: list[dict[str, Any]] = []
    region_key = solar_fold(region) if region else None
    for row in rows:
        if region_key is not None:
            if solar_fold(str(row["region"])) != region_key and solar_fold(str(row["region_code"])) != region_key:
                continue
        if market_segment is not None and row["market_segment"] != market_segment:
            continue
        selected.append(row)
    return selected


def filter_solar_streets(
    rows: Iterable[dict[str, Any]],
    *,
    region: str | None,
    sa2: str | None,
    market_segment: str | None,
    limit: int,
) -> tuple[list[dict[str, Any]], int]:
    if not region and not sa2:
        raise SolarCommandError(
            7,
            "refusing an unbounded street dump: provide --region (Statistical Area 2 name) or --sa2",
        )
    if limit <= 0 or limit > SOLAR_STREET_MAX_LIMIT:
        raise SolarCommandError(
            7,
            f"refusing an unbounded street dump: limit must be 1 to {SOLAR_STREET_MAX_LIMIT}",
        )
    region_key = solar_fold(region) if region else None
    selected: list[dict[str, Any]] = []
    matched = 0
    for row in rows:
        if region_key is not None and solar_fold(str(row["statistical_area_2_name"])) != region_key:
            continue
        if sa2 is not None and row["statistical_area_2_code"] != sa2:
            continue
        if market_segment is not None and row["market_segment"] != market_segment:
            continue
        matched += 1
        if len(selected) < limit:
            selected.append(row)
    return selected, matched


def emit_solar(args: argparse.Namespace, source_url: str, results: list[dict[str, Any]], matched_count: int, kind: str) -> None:
    payload = result_envelope(results, solar_meta(source_url, matched_count, len(results)))
    emit(payload, args.json, lambda data: render_solar(data, kind))


def cmd_solar_regions(args: argparse.Namespace) -> None:
    try:
        region = clean_region_query(args.region)
        segment = canonical_market_segment(args.market_segment) if args.market_segment else None
        text = fetch_solar_csv(SOLAR_REGION_URL, SOLAR_REGION_MAX_BYTES, SOLAR_REGION_TIMEOUT)
        rows = parse_solar_csv(text, SOLAR_REGION_COLUMNS, SOLAR_REGION_MAX_ROWS)
        if not rows:
            raise SolarCommandError(6, "schema failure: solar region CSV had a header and no data rows")
        selected = filter_solar_regions(rows, region=region, market_segment=segment)
    except SolarCommandError as exc:
        solar_fail(args, exc, SOLAR_REGION_URL)
    emit_solar(args, SOLAR_REGION_URL, selected, len(selected), "region")


def cmd_solar_streets(args: argparse.Namespace) -> None:
    try:
        region = clean_region_query(args.region)
        sa2 = clean_sa2(args.sa2)
        segment = canonical_market_segment(args.market_segment) if args.market_segment else None
        limit = resolve_street_limit(args.limit)
        if not region and not sa2:
            raise SolarCommandError(
                7,
                "refusing an unbounded street dump: provide --region (Statistical Area 2 name) or --sa2",
            )
        text = fetch_solar_csv(SOLAR_STREET_URL, SOLAR_STREET_MAX_BYTES, SOLAR_STREET_TIMEOUT)
        rows = iter_solar_rows(text, SOLAR_STREET_COLUMNS, SOLAR_STREET_MAX_ROWS)
        selected, matched = filter_solar_streets(
            rows,
            region=region,
            sa2=sa2,
            market_segment=segment,
            limit=limit,
        )
    except SolarCommandError as exc:
        solar_fail(args, exc, SOLAR_STREET_URL)
    emit_solar(args, SOLAR_STREET_URL, selected, matched, "street")


def retail_command(args: argparse.Namespace, source_url: str, load: Callable[[], Any], columns: tuple[str, ...]) -> None:
    """Run a retail.py query and print the standard envelope, table or error."""
    try:
        url, extra, rows = load()
    except retail.RetailError as exc:
        if args.json:
            meta = provenance(source_url, "Electricity Authority" if "emidata" in source_url else "MBIE")
            print(json.dumps(error_envelope(exc.code, str(exc), meta), indent=2, ensure_ascii=False))
            raise SystemExit(exc.code) from exc
        die(str(exc), code=exc.code)
    meta = provenance(url, extra.pop("publisher"), licence=extra.pop("licence", None), latest_data=extra.pop("latest_data"))
    shown = rows[: args.limit] if args.limit else rows
    meta.update(extra, total=len(rows), returned=len(shown), complete=len(shown) == len(rows) and not extra.get("warnings"))
    if args.json:
        print(json.dumps(result_envelope(shown, meta), indent=2, ensure_ascii=False, allow_nan=False))
        return
    print(f"{meta['publisher']}, newest data {meta['latest_data']}. {meta['units']}.")
    print(" | ".join(columns))
    for row in shown:
        print(" | ".join("-" if row[c] is None else str(row[c]) for c in columns))
    if len(shown) < len(rows):
        print(f"Showing {len(shown)} of {len(rows)} rows; raise --limit for the rest.")
    for warning in meta.get("warnings", []):
        print(warning)
    for key in ("stale_warning", "note"):
        if meta.get(key):
            print(meta[key])
    print(f"Source: {url} (retrieved {meta['retrieved_at']})")


def cmd_power_prices(args: argparse.Namespace) -> None:
    if args.source == "advertised":
        if args.user != "all":
            die("--user applies only to --source bills; the MBIE survey models one low-user household", code=2)
        retail_command(
            args,
            retail.MBIE_SURVEY.rsplit("/", 1)[0],
            lambda: retail.advertised(args.region, args.from_month, nz_today()),
            ("date", "town", "retail_cents_per_kwh", "lines_cents_per_kwh", "energy_and_other_cents_per_kwh"),
        )
        return
    retail_command(
        args,
        f"{retail.BLOB}/Datasets/Retail/RegionalPowerPrices/",
        lambda: retail.bills(args.region, args.user, args.from_month, nz_today()),
        (
            "month_end", "region", "user_type", "average_monthly_bill_nzd", "lines_part_of_bill_nzd",
            "daily_charge_nzd", "unit_rate_nzd_per_kwh", "average_monthly_use_kwh",
        ),
    )


def cmd_retailers(args: argparse.Namespace) -> None:
    retail_command(
        args,
        f"{retail.BLOB}/Datasets/Retail/MarketStructure/",
        lambda: retail.retailers(args.region, args.from_month, nz_today()),
        ("month_end", "region", "retailer", "connections", "share_percent"),
    )


def emit(data: dict[str, Any], as_json: bool, render: Callable[[dict[str, Any]], str]) -> None:
    # Serialise in both modes so a non-finite number that slipped past the
    # parsers (e.g. an overflowing sum) fails closed as schema exit 6 rather
    # than a traceback or a "nan" in human output.
    try:
        text = json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False)
    except ValueError as e:
        die(f"schema failure: output contained a value that is not valid JSON ({e})", code=6)
    if as_json:
        print(text)
    else:
        print(render(data))


def positive_int(raw: str) -> int:
    try:
        value = int(raw)
    except ValueError:
        raise argparse.ArgumentTypeError(f"expected positive integer, received: {raw}")
    if value <= 0:
        raise argparse.ArgumentTypeError(f"expected positive integer, received: {raw}")
    return value


def add_dg_filter_args(sp: argparse.ArgumentParser) -> None:
    sp.add_argument("--fuel", default="solar_all", help="GUEHMT FuelType value or alias; default solar_all")
    sp.add_argument("--market-segment", default="All", help="All, Res, SME, Com, or Ind; default All")
    sp.add_argument("--capacity", default="All_Total", help="All_Total, Small, or Large; default All_Total")
    sp.add_argument("--region-type", default="NZ", help="NZ, ZONE, ISLAND_1, MAIN_CENTRE, REG_COUNCIL, NWKP, or NSP_ROOT")


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        description="Read-only NZ electricity data CLI using public EM6 JSON feeds, EMI CSV/report data, and EMI solar-installation CSVs."
    )
    sub = ap.add_subparsers(dest="command", required=True)

    sp = sub.add_parser("spot", help="current EM6 regional wholesale spot prices")
    sp.add_argument("--region", help="grid zone id or name, e.g. auckland, wellington, 2")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_spot)

    sp = sub.add_parser("carbon", help="current EM6 NZ carbon intensity and renewable percentage")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_carbon)

    sp = sub.add_parser("demand", help="EMI grid demand by New Zealand or zone region")
    sp.add_argument("--region", help="NZ, UNI, CNI, LNI, USI, or LSI; default NZ")
    sp.add_argument("--from", dest="from_date", help="start date YYYY-MM-DD; defaults to today")
    sp.add_argument("--to", dest="to_date", help="end date YYYY-MM-DD; defaults to --from")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_demand)

    sp = sub.add_parser("dg-trends", help="EMI GUEHMT distributed-generation trends by month")
    add_dg_filter_args(sp)
    sp.add_argument("--from", dest="from_date", help="start date YYYY-MM-DD")
    sp.add_argument("--to", dest="to_date", help="end date YYYY-MM-DD")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_dg_trends)

    sp = sub.add_parser("dg-latest", help="latest EMI GUEHMT distributed-generation records")
    add_dg_filter_args(sp)
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_dg_latest)

    sp = sub.add_parser("dg-summary", help="summarise EMI GUEHMT distributed-generation records")
    add_dg_filter_args(sp)
    sp.add_argument("--from", dest="from_date", help="start date YYYY-MM-DD")
    sp.add_argument("--to", dest="to_date", help="end date YYYY-MM-DD")
    sp.add_argument("--yearly", action="store_true", help="include year-by-year summaries")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_dg_summary)

    sp = sub.add_parser("prices", help="historical EMI final/interim energy prices for a node")
    sp.add_argument("--node", required=True, help="point of connection code, e.g. BEN2201")
    sp.add_argument("--from", dest="from_date", help="start date YYYY-MM-DD; defaults to latest available daily file")
    sp.add_argument("--to", dest="to_date", help="end date YYYY-MM-DD; defaults to --from")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_prices)

    sp = sub.add_parser("generation", help="monthly EMI generation output by fuel type and plant")
    sp.add_argument("--type", choices=sorted(FUEL_ALIASES), help="fuel type filter")
    sp.add_argument("--month", help="month YYYY-MM; defaults to latest available EMI Generation_MD month")
    sp.add_argument("--limit", type=positive_int, help="limit returned top plants; default 20")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_generation)

    sp = sub.add_parser("outages", help="current public outage records from supported NZ lines companies")
    sp.add_argument("--company", help="supported company key, e.g. vector, wellington, powerco, aurora, wel")
    sp.add_argument("--region", help="case-insensitive suburb, town, region, or street text filter")
    sp.add_argument("--all", action="store_true", help="include planned, scheduled, or recent outage records where feeds expose them")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_outages)

    sp = sub.add_parser("solar-regions", help="EMI solar installation counts and kilowatt capacity by region")
    sp.add_argument("--region", help="exact region name or region code, for example New Zealand or NZ")
    sp.add_argument("--market-segment", help="Res, Bus, or All")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_solar_regions)

    sp = sub.add_parser(
        "solar-streets",
        help="bounded EMI solar installation counts by street; requires a Statistical Area 2 filter",
    )
    sp.add_argument(
        "--region",
        help="exact Statistical Area 2 name; the street file has no Region column",
    )
    sp.add_argument("--sa2", help="exact 6-digit Statistical Area 2 code")
    sp.add_argument("--market-segment", help="Res, Bus, or All")
    sp.add_argument(
        "--limit",
        help=f"maximum rows to return (default {SOLAR_STREET_DEFAULT_LIMIT}, hard maximum {SOLAR_STREET_MAX_LIMIT})",
    )
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_solar_streets)

    sp = sub.add_parser("power-prices", help="what households pay for power, by region")
    sp.add_argument("--source", choices=("bills", "advertised"), default="bills",
                    help="bills: Electricity Authority average bills by network region; advertised: MBIE quarterly survey by town")
    sp.add_argument("--region", help="region, lines company or town, e.g. Dunedin")
    sp.add_argument("--user", choices=("all", "low", "standard"), default="all", help="low or standard user plans (bills only)")
    sp.add_argument("--from", dest="from_month", help="first month YYYY-MM; default is the newest month only")
    sp.add_argument("--limit", type=positive_int, help="maximum rows; default all")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_power_prices)

    sp = sub.add_parser("retailers", help="power company market share by region")
    sp.add_argument("--region", help="region or lines company, e.g. Dunedin; default all of New Zealand")
    sp.add_argument("--from", dest="from_month", help="first month YYYY-MM; default is the newest month only")
    sp.add_argument("--limit", type=positive_int, help="maximum rows; default all")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_retailers)

    sp = sub.add_parser("energy-margin", help="probe official EA gentailer energy-margin source availability")
    sp.add_argument("--company", help="Contact, Genesis, Manawa, Mercury, Meridian, or Nova")
    sp.add_argument("--from", dest="from_date", help="requested period start date YYYY-MM-DD; returned as metadata until an official data feed is available")
    sp.add_argument("--to", dest="to_date", help="requested period end date YYYY-MM-DD; returned as metadata until an official data feed is available")
    sp.add_argument("--timeout", type=positive_int, default=15, help="per-source probe timeout in seconds; default 15")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_energy_margin)

    return ap


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        args.func(args)
    except OverflowError as e:
        # Finite but absurdly large upstream numbers can overflow summaries
        # (sums, means); treat that as schema drift, not a crash.
        die(f"schema failure: upstream numbers overflowed while summarising ({e})", code=6)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
