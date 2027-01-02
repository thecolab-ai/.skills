#!/usr/bin/env python3
"""Adoption applications filed and granted by New Zealand court, from the Ministry of Justice via Figure.NZ."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from urllib.parse import urljoin

sys.path.insert(0, str(Path(__file__).resolve().parent))

import adoptions  # noqa: E402
import skillbase as base  # noqa: E402

HOSTS = {"figure.nz"}
TABLE_PAGE = "https://figure.nz/table/N6mKukKlOO83cR2o"
SEARCH = "https://figure.nz/search/?query=adoption&types=t"
TITLE = re.compile(r"Justice - Adoption applications filed, by court 20\d\d\W(20\d\d)")
PUBLISHER = "Ministry of Justice, republished by Figure.NZ"
LICENCE = "CC BY 4.0"
GAP = 5.0  # robots.txt asks for 5 seconds between requests
NOTE = ("Years end 30 June. Each application is one child. Filed counts use the year and court of filing. Granted counts use the year of the "
        "decision and the current court, so an application can be in different years or courts. Do not divide granted by filed.")


def build_parser():
    root = base.Parser(description=__doc__)
    commands = root.add_subparsers(dest="command", required=True, parser_class=base.Parser)
    national = commands.add_parser("national", help="applications filed, granted and not granted in New Zealand each year")
    court = commands.add_parser("court", help="applications filed and granted at one court each year")
    court.add_argument("name", help="court name or part of it, such as Wellington")
    courts = commands.add_parser("courts", help="every court in one year")
    courts.add_argument("--area", help="one justice service area, such as Waikato")
    commands.add_parser("children", help="gender and age group of the children in granted applications")
    for command in commands.choices.values():
        command.add_argument("--year", type=int, help="June year, such as 2025" + (
            " (default every year)" if command in (national, court) else " (default latest)"))
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return root


def load() -> tuple[adoptions.Adoptions, dict]:
    """The table address changes with each release, so the newest one is looked up first."""
    page = base.get_text(SEARCH, HOSTS, gap=GAP)
    at = page.find("results:", max(page.find("render_search_results"), 0))
    if at < 0:
        raise base.SourceChanged("Figure.NZ's search page no longer carries its results")
    try:
        results, _ = json.JSONDecoder().raw_decode(page[at + 8:].lstrip())
    except json.JSONDecodeError:
        raise base.SourceChanged("Figure.NZ's search results could not be read") from None
    found = [(int(match[1]), item) for item in results if (match := TITLE.fullmatch(str(item.get("title", "")).strip()))]
    if not found:
        raise base.SourceChanged("Figure.NZ's search no longer lists the adoption table")
    item = max(found, key=lambda pair: pair[0])[1]
    try:
        page_url, link = urljoin(SEARCH, item["url"]), item["dataset"]["url"]
        release = f"{item['dataset']['name']}, released {item['dataset']['date_released']}"
    except (KeyError, TypeError):
        raise base.SourceChanged("Figure.NZ's search result lost its download link") from None
    data = adoptions.Adoptions(base.get_bytes(link, HOSTS, gap=GAP))
    meta = {**base.provenance(page_url, PUBLISHER, licence=LICENCE, latest_data=f"{data.years[-1]}-06-30"),
            "workbook_url": link, "release": release, "unit": "adoption applications", "note": NOTE}
    return data, meta


def pick_year(data, year: int | None) -> int:
    if year is None:
        return data.years[-1]
    if year not in data.years:
        raise base.InputError(f"no figures for {year}; the workbook covers June years {data.years[0]} to {data.years[-1]}")
    return year


def partial(data, meta: dict, rows: list[dict]) -> dict:
    """Name unreadable figures only where they are part of the answer."""
    shown = {(row["court"], row["june_year"]) for row in rows}
    return base.mark_partial(meta, [s for s in data.skipped if (s["court"], s["year"]) in shown])


def national(args):
    data, meta = load()
    years = [pick_year(data, args.year)] if args.year is not None else data.years
    return [{"june_year": year, **{name: figures.get(year) for name, figures in data.national.items()}} for year in years], meta


def court(args):
    data, meta = load()
    places = [place for place in data.places() if place[1] != adoptions.AREA_TOTAL]
    wanted = adoptions.fold(args.name)
    found = [p for p in places if adoptions.fold(p[1]) == wanted] or [p for p in places if wanted and wanted in adoptions.fold(p[1])]
    if not found:
        raise base.InputError(f"no court matches {args.name!r}. Courts listed: {', '.join(p[1] for p in places)}. "
                              "Some closed courts are counted under the court that took over.")
    years = [pick_year(data, args.year)] if args.year is not None else data.years
    rows = [data.record(place, year) for place in found for year in years]
    return rows, partial(data, meta, rows)


def courts(args):
    data, meta = load()
    year, places = pick_year(data, args.year), data.places()
    if args.area:
        wanted = adoptions.fold(args.area)
        places = [p for p in places if wanted and wanted in adoptions.fold(p[0])]
        if not places:
            raise base.InputError(f"no area matches {args.area!r}. Areas: {', '.join(dict.fromkeys(p[0] for p in data.places()))}")
    rows = [data.record(place, year) for place in places]
    return rows, partial(data, meta, rows)


def children(args):
    data, meta = load()
    rows = data.profile(pick_year(data, args.year))
    return rows, {**meta, "unit": "children in granted applications",
                  "note": "Years end 30 June, by date of decision. Age is the child's age when the application was filed."}


def main(argv: list[str] | None = None) -> int:
    return base.run(argv, build_parser(), {"national": national, "court": court, "courts": courts, "children": children},
                    source_url=TABLE_PAGE, publisher=PUBLISHER, licence=LICENCE,
                    title={"national": "june_year", "court": "june_year", "courts": "court", "children": "category"})


if __name__ == "__main__":
    raise SystemExit(main())
