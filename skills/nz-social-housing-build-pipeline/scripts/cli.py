#!/usr/bin/env python3
"""Government-funded social homes approved, delivered and expected in each region, from the monthly delivery dashboard."""
from __future__ import annotations

import argparse
import html
import re
import urllib.parse
from typing import Any

from core import Parser, Problem, changed, envelope, fetch, fetch_file, fetch_page, fold, modified, now, refuse, run
from dashboard import COLUMNS, REGIONS, read_dashboard
from periods import month as as_month
from periods import months_from, stale_warning, today

NAME = "nz-social-housing-build-pipeline"
SITEMAP = "https://www.hud.govt.nz/sitemap.xml"
PUBLISHER = "Ministry for Cities, Environment, Regions and Transport (housing website, hud.govt.nz)"
LICENCE = "CC BY 4.0 (mcert.govt.nz/copyright), except third-party material"
MONTHS = ("january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december")
EDITION = re.compile(rf"/documents/budget-[\w-]*housing-delivery-dashboard-for-({'|'.join(MONTHS)})-(20\d\d)$")
USUAL = "https://www.hud.govt.nz/documents/budget-2024-and-2025-funded-housing-delivery-dashboard-for-"
OLD_LAYOUT = "2025-08"  # groups regions differently and labels one social housing row by another name
MAX_MONTHS = 6
NAMES = {"social": "social housing", "maori": "Māori housing"}
DEFINITIONS = ("homes: approved means funding is committed but the home is not finished; delivered means built or acquired and available for tenants; "
               "expected is approved, delivered, and proposed homes still being evaluated, so it can change")


def editions() -> dict[str, str]:
    """{YYYY-MM: document page} from every part of the website's sitemap, because pages move between parts."""
    text = fetch(SITEMAP).decode("utf-8", "replace")
    parts = [html.unescape(url.strip()) for url in re.findall(r"<loc>([^<]+)</loc>", text)]
    parts = [url for url in parts if url.startswith(SITEMAP + "/sitemap/")]
    if "</sitemapindex>" not in text or not 1 <= len(parts) <= 20:
        raise changed(f"the website's sitemap index lists {len(parts)} usable parts", SITEMAP)
    found: dict[str, str] = {}
    for part in parts:
        text = fetch(part).decode("utf-8", "replace")
        if "</urlset>" not in text:
            raise changed("part of the website's sitemap is cut off or has changed", part)
        for url in re.findall(r"<loc>([^<]+)</loc>", text):
            url = html.unescape(url.strip())
            hit = EDITION.search(url)
            if hit and url.startswith("https://www.hud.govt.nz/"):
                found[f"{hit[2]}-{MONTHS.index(hit[1]) + 1:02d}"] = url
    if not found:
        raise changed("the website's sitemap lists no monthly housing delivery dashboards", SITEMAP)
    return dict(sorted(found.items()))


def usual_page(when: str) -> tuple[str, str] | None:
    """(address, page) at the address every edition has had so far, or None. The sitemap takes about 30 seconds, so this is tried first."""
    url = f"{USUAL}{MONTHS[int(when[5:7]) - 1]}-{when[:4]}"
    try:
        return url, fetch_page(url)
    except Problem as exc:
        if exc.code == 6 and "HTTP 404" in str(exc):
            return None
        raise


def newest() -> tuple[str, str, str]:
    """(month, address, page). A month's dashboard comes out during the next month, sometimes late in it."""
    day = today()
    this_month = f"{day.year}-{day.month:02d}"
    _older, before, last = months_from(f"{day.year - 1}-{day.month:02d}", this_month)[-4:-1]
    for when in (last, before) if day.day <= 25 else (last,):
        found = usual_page(when)
        if found:
            return when, *found
    listed = editions()
    return max(listed), listed[max(listed)], fetch_page(listed[max(listed)])


def edition(when: str) -> tuple[str, str]:
    if when == OLD_LAYOUT:
        raise refuse(f"the {when} dashboard groups regions differently, so it isn't read here. See {USUAL}august-2025")
    found = usual_page(when)
    if found:
        return found
    listed = editions()
    if when not in listed:
        raise refuse(f"there is no dashboard for {when}. Months with one: {', '.join(listed)}.")
    return listed[when], fetch_page(listed[when])


def choose_regions(wanted: list[str], notes: list[str]) -> list[str]:
    chosen = []
    for name in wanted:
        target = re.sub(r" region$", "", fold(name))
        found = [region for region in REGIONS if fold(region) == target]
        if not found:
            found = [region for region in REGIONS if target in [fold(part) for part in region.split("/")]]
            notes += [f"The dashboard counts {name} as part of {region}." for region in found]
        if not found:
            raise refuse(f"the dashboard has no region named '{name}'. It covers {', '.join(REGIONS)}.")
        chosen += [region for region in found if region not in chosen]
    return chosen


def handle(args: argparse.Namespace) -> dict[str, Any]:
    warnings: list[str] = []
    if args.command == "homes":
        wanted = choose_regions(args.region or [], warnings) or list(REGIONS)
        months = sorted({as_month(value, "--month") for value in args.month or []})
        if len(months) > MAX_MONTHS:
            raise refuse(f"ask for at most {MAX_MONTHS} months at a time.")
        if months and months[-1] > today().isoformat()[:7]:
            raise refuse(f"{months[-1]} is in the future.")
    if args.command == "editions":
        available = editions()
        latest = max(available)
        stale = stale_warning(latest, 3, "dashboards")
        results = [{"month": when, "page": url} for when, url in sorted(available.items(), reverse=True)]
        return envelope(results, url=SITEMAP, publisher=PUBLISHER, licence=LICENCE, retrieved_at=now(), latest=latest, warnings=stale, latest_data_meaning="newest monthly dashboard")
    results: list[dict[str, Any]] = []
    skipped: list[str] = []
    dashboards = []
    chosen = [(when, *edition(when)) for when in months] or [newest()]
    for when, address, page in chosen:
        links = {urllib.parse.urljoin(address, html.unescape(link)) for link in re.findall(r'href="([^"]+\.pdf(?:\?[^"]*)?)"', page)}
        if len(links) != 1:
            raise changed(f"expected one dashboard PDF on the page, found {len(links)}", address)
        url = links.pop()
        read = read_dashboard(fetch_file(url), url, when)
        warnings += [f"{when}: {line}" for line in read["warnings"]]
        skipped += [f"{when}: {line}" for line in read["skipped"]]
        dashboards.append({"month": when, "source_url": url, "page": address, "page_updated": modified(page),
                           "social_housing_as_at": read["dates"]["social"], "maori_housing_as_at": read["dates"]["maori"],
                           "national_expected_homes": read["pathways"]})
        for region in wanted:
            for programme in args.programme or ["social"]:
                if region not in read["regions"]:
                    warnings.append(f"INCOMPLETE: {when} figures for {region} could not be read.")
                    break
                figures = read["regions"][region][programme]
                row = {"region": region, "month": when, "programme": NAMES[programme], **{column: figures[column] for column in COLUMNS}, "as_at": read["dates"][programme]}
                if figures["contracted"]:
                    row["note"] = "the source marks this approved figure as homes contracted"
                results.append(row)
    last = dashboards[-1]
    if not months:
        warnings = stale_warning(last["month"], 3, "dashboards") + warnings
    if any(0 != row["expected"] - row["approved"] - row["delivered"] for row in results):
        warnings.append("Where expected is more than approved plus delivered, the rest are proposed homes that are not yet approved.")
    warnings.append("These are only homes funded by Budget 2024 and Budget 2025 and run by community housing providers. Kāinga Ora's own building and older programmes are not included."
                    if "maori" not in (args.programme or []) else
                    "These are only homes funded by Budget 2024, Budget 2025 and the Māori housing funding approved since December 2023. Kāinga Ora's own building and older programmes are not included.")
    return envelope(results, url=last["source_url"], publisher=PUBLISHER, licence=LICENCE, retrieved_at=now(), latest=last["social_housing_as_at"] or last["month"],
                    warnings=warnings, skipped=skipped, latest_data_meaning="the dashboard's own as-at date for social housing", figures=DEFINITIONS, dashboards=dashboards)


def show(args: argparse.Namespace, payload: dict[str, Any]) -> None:
    for row in payload["results"]:
        if args.command == "editions":
            print(f"{row['month']}: {row['page']}")
        else:
            print(f"{row['region']}, {row['programme']}, {row['month']}: {row['approved']:,} approved, {row['delivered']:,} delivered, {row['expected']:,} expected in total"
                  + (f" ({row['note']})" if "note" in row else ""))


def build_parser() -> Parser:
    parser = Parser(prog=NAME, description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    homes = sub.add_parser("homes", help="homes approved, delivered and expected, by region")
    homes.add_argument("--region", action="append", help="repeat for several; all 14 if left out")
    homes.add_argument("--month", action="append", metavar="YYYY-MM", help=f"an earlier dashboard; repeat to compare, up to {MAX_MONTHS}")
    homes.add_argument("--programme", action="append", choices=tuple(NAMES), help="social (default) or maori; repeat for both")
    listing = sub.add_parser("editions", help="months that have a dashboard")
    for command in (homes, listing):
        command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(NAME, build_parser(), handle, show, argv, source_url=SITEMAP, publisher=PUBLISHER)


if __name__ == "__main__":
    raise SystemExit(main())
