#!/usr/bin/env python3
"""New Zealand taxpayers, taxable income and income tax by income band, from Inland Revenue via Figure.NZ."""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode, urljoin

sys.path.insert(0, str(Path(__file__).resolve().parent))

import skillbase as base  # noqa: E402
import taxbands  # noqa: E402

HOSTS = {"figure.nz"}
TABLE_PAGE = "https://figure.nz/table/R9wuqbMnwiIW7PA2"
SEARCH = "https://figure.nz/search/?" + urlencode({"query": "Tax Income distribution for individuals", "types": "t"})
TITLE = re.compile(r"Tax - Income distribution for individuals (20\d\d)")
PUBLISHER = "Inland Revenue, republished by Figure.NZ"
LICENCE = "CC BY 4.0"
GAP = 5.0  # robots.txt asks for 5 seconds between requests
BREAK = ("Coverage changed in 2019: people with only small interest or dividend income, many of them children, were added, "
         "so do not compare years up to 2018 with years from 2019.")
GROUPED = "Figure.NZ added up Inland Revenue's bands to make these $5,000 bands."


def build_parser():
    root = base.Parser(description=__doc__)
    commands = root.add_subparsers(dest="command", required=True, parser_class=base.Parser)
    bands = commands.add_parser("bands", help="people, taxable income and tax in each income band")
    bands.add_argument("--year", type=int, help="March tax year, 2001 on (default latest)")
    bands.add_argument("--grouped", action="store_true", help="$5,000 bands to $300,000, latest year only")
    ages = commands.add_parser("ages", help="people, taxable income and tax by age group, 2019 on")
    ages.add_argument("--year", type=int, help="March tax year (default latest)")
    both = commands.add_parser("age-bands", help="people by age group within each income band, latest year")
    both.add_argument("--grouped", action="store_true", help="$5,000 bands instead of $1,000 bands")
    for command in (bands, both):
        command.add_argument("--income", type=money, help="the band holding this yearly income, in dollars")
        command.add_argument("--from", dest="low", type=money, help="bands reaching this income or more")
        command.add_argument("--to", dest="high", type=money, help="bands starting at this income or less")
    edges = commands.add_parser("percentiles", help="income at the top of each tenth of taxpayers, and each hundredth of the top tenth, 2019 on")
    edges.add_argument("--year", type=int, help="March tax year (default latest)")
    commands.add_parser("years", help="total taxpayers, taxable income and tax for every year")
    for command in commands.choices.values():
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return root


def money(text: str) -> float:
    if not re.fullmatch(r"\$?\d[\d,]*(\.\d+)?", text.strip()):
        raise base.argparse.ArgumentTypeError(f"{text!r} is not a dollar amount of zero or more")
    return float(text.strip().lstrip("$").replace(",", ""))


def release() -> dict:
    """The newest release Figure.NZ lists. The table address changes with each release, so it is looked up."""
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
        raise base.SourceChanged("Figure.NZ's search no longer lists the income distribution table")
    item = max(found, key=lambda pair: pair[0])[1]
    try:
        return {"page": urljoin(SEARCH, item["url"]), "workbook": item["dataset"]["url"],
                "name": item["dataset"]["name"], "released": item["dataset"]["date_released"]}
    except (KeyError, TypeError):
        raise base.SourceChanged("Figure.NZ's search result lost its download link") from None


def load() -> tuple[taxbands.Workbook, dict]:
    found = release()
    book = taxbands.Workbook(base.get_bytes(found["workbook"], HOSTS, gap=GAP))
    meta = {**base.provenance(found["page"], PUBLISHER, licence=LICENCE), "workbook_url": found["workbook"],
            "release": f"{found['name']}, released {found['released']}"}
    due = re.search(r"The (20\d\d) income tax year will be published in (\w+ 20\d\d)", book.notes())
    if due:
        late = datetime.strptime(due[2], "%B %Y").strftime("%Y-%m") <= base.nztime.now().strftime("%Y-%m")
        meta["next_release"] = f"Inland Revenue planned to publish {due[1]} figures in {due[2]}." + (
            " That date has passed, so newer figures may exist at Inland Revenue that Figure.NZ does not have yet." if late else "")
    return book, meta


def for_year(year: int | None, tables: dict[int, list], what: str) -> int:
    if year is None:
        return max(tables)
    if year not in tables:
        raise base.InputError(f"no {what} for {year}; the workbook has {min(tables)} to {max(tables)}")
    return year


def dated(meta: dict, year: int, **extra) -> dict:
    return {**meta, "latest_data": f"{year}-03-31", "period": f"tax year ended 31 March {year}", **extra}


def pick(args, bands: list[dict]) -> list[dict]:
    if args.income is not None and (args.low is not None or args.high is not None):
        raise base.InputError("use --income, or --from and --to, not both")
    if args.low is not None and args.high is not None and args.low > args.high:
        raise base.InputError("--from is above --to")
    if args.income is None and args.low is None and args.high is None:
        return bands
    return taxbands.choose(bands, args.income, args.low, args.high)


def clean(record: dict) -> dict:
    return {key: value for key, value in record.items() if not key.startswith("_")}


def bands(args):
    book, meta = load()
    rows = book.sheet("Income tables")
    kind = "grouped" if args.grouped else "detailed"
    places = {place["year"]: place for place in taxbands.years(rows) if place["kind"] == kind}
    if not places:
        raise base.SourceChanged(f"the workbook has no {kind} table")
    year = for_year(args.year, places, f"{kind} income bands")
    found, total, skipped = taxbands.table(rows, places[year])
    chosen = [clean(band) for band in pick(args, found)]
    if skipped and not chosen:
        raise base.SourceChanged(f"the band asked for could not be read: {skipped[0]}")
    meta = dated(meta, year, all_taxpayers=total, bands_by=GROUPED if args.grouped else "Inland Revenue",
                 note="Money is in millions of New Zealand dollars for the whole band. Counts are rounded. " + BREAK)
    return chosen, base.mark_partial(meta, skipped)


def age_bands(args):
    book, meta = load()
    year, _, found, skipped = taxbands.age_bands(book.sheet("Age by income band"), args.grouped)
    asked = args.income is not None or args.low is not None or args.high is not None
    chosen = [clean(band) for band in pick(args, [b for b in found if b["_low"] is not None] if asked else found)]
    if skipped and not chosen:
        raise base.SourceChanged(f"the band asked for could not be read: {skipped[0]}")
    meta = dated(meta, year, bands_by=GROUPED if args.grouped else "Inland Revenue",
                 note="Number of people by age group. This sheet has one open band above $180,000. Counts are rounded.")
    return chosen, base.mark_partial(meta, skipped)


def ages(args):
    book, meta = load()
    tables = taxbands.ages(book.sheet("Income tables"))
    year = for_year(args.year, tables, "age group figures")
    return tables[year], dated(meta, year, note="Money is in millions of New Zealand dollars. Counts are rounded.")


def percentiles(args):
    book, meta = load()
    tables = taxbands.percentiles(book.sheet("Income tables"))
    year = for_year(args.year, tables, "percentiles")
    return tables[year], dated(meta, year, note=(
        "Taxpayers in order of taxable income. Decile 10 and percentile 100 have no upper limit, so their highest income is empty. "
        "To be in the top 10% a person needs more than the decile 9 figure, and in the top 1% more than the percentile 99 figure. "
        "Money is in millions of New Zealand dollars."))


def years(args):
    book, meta = load()
    rows = book.sheet("Income tables")
    output = [{"tax_year": place["year"], "year_ended": f"{place['year']}-03-31", **taxbands.table(rows, place)[1]}
              for place in taxbands.years(rows) if place["kind"] == "detailed"]
    latest = max(row["tax_year"] for row in output)
    return output, {**meta, "latest_data": f"{latest}-03-31", "note": "Money is in millions of New Zealand dollars. " + BREAK}


def main(argv: list[str] | None = None) -> int:
    return base.run(argv, build_parser(), {"bands": bands, "ages": ages, "age-bands": age_bands, "percentiles": percentiles, "years": years},
                    source_url=TABLE_PAGE, publisher=PUBLISHER, licence=LICENCE,
                    title={"bands": "band", "ages": "age", "age-bands": "band", "percentiles": "group", "years": "tax_year"})


if __name__ == "__main__":
    raise SystemExit(main())
