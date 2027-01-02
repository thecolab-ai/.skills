#!/usr/bin/env python3
"""Average household water and wastewater charges by district, from the Commerce Commission's workbook."""
from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Any

import support
from support import ArgumentParser, SkillError, changed, choices, fold, matching, number, one_of, positive, run, some_of, tidy
from workbook import Workbook

PAGE = ("https://www.comcom.govt.nz/regulated-industries/water-wai/water-sector-performance-and-data/"
        "initial-observations-on-pricing-in-the-water-sector/")
NAME = "nz-water-charge-benchmarks"
YEARS = r"\((20\d\d)/(20\d\d)\)"
# Heading in the Data sheet (as a pattern) -> field
HEADINGS = {
    r"Territorial authority": "district",
    rf"Water service supplier {YEARS}": "supplier_now",
    rf"Business model {YEARS}": "supplier_type_now",
    r"Water service supplier \(expected future\)": "supplier_expected",
    r"Business model \(expected future\)": "supplier_type_expected",
    r"Classification": "council_class",
    r"Average charge": "average_charge_nzd",
    r"Affordability ratio \(charges as % of median household income\)": "charge_percent_of_median_income",
    r"Water supply charging arrangement": "how_charged",
    r"Water supply connections \(count\)": "water_connections",
    r"Network length \(km\)": "network_km",
}
NUMBERS = ("average_charge_nzd", "charge_percent_of_median_income", "water_connections", "network_km")
TYPES = {"IBU": "council business unit", "Single WSCCO": "council-owned water company, one council", "Joint WSCCO": "council-owned water company, several councils"}
ALIASES = {"lower hutt": "Hutt City", "queenstown": "Queenstown-Lakes District", "coromandel": "Thames-Coromandel District"}
COLUMNS = ("district", "average_charge_nzd", "charge_percent_of_median_income", "how_charged", "supplier_now", "supplier_expected", "same_estimate_as")


def as_date(raw: str) -> str | None:
    """A workbook date (days since 1899-12-30) as YYYY-MM-DD."""
    days = number(raw)
    return (date(1899, 12, 30) + timedelta(days=int(days))).isoformat() if days is not None and 40000 < days < 80000 else None


def load(skipped: list[str]) -> tuple[list[dict[str, Any]], dict[str, Any], Workbook]:
    page_html = support.fetch_page(PAGE, "water sector")
    urls = support.links(page_html, PAGE, r"(?i)pricing-in-the-water-sector[^/]*\.xlsx$")
    if len(urls) != 1:
        raise changed(f"expected one water charges workbook on the Commission's page, found {len(urls)}")
    body, retrieved = support.fetch_file(urls[0], NAME)
    book = Workbook(body, "the water charges workbook")
    lines = book.rows("Data")
    _, heads = next(lines, (0, {}))
    fields: dict[int, str] = {}
    period = None
    for position, text in heads.items():
        for pattern, field in HEADINGS.items():
            if found := re.fullmatch(pattern, " ".join(text.split())):
                fields[position] = field
                if found.groups():
                    start, end = found.groups()
                    stated = f"{start}/{end[2:]}"
                    if int(end) != int(start) + 1 or (period and period != stated):
                        raise changed("the supplier and business model years are inconsistent")
                    period = stated
    if missing := set(HEADINGS.values()) - set(fields.values()):
        raise changed(f"the Data sheet no longer has the columns for: {', '.join(sorted(missing))}")
    records = []
    for line, cells in lines:
        raw = {field: " ".join(cells.get(position, "").split()) for position, field in fields.items()}
        charge, share = number(raw["average_charge_nzd"]), number(raw["charge_percent_of_median_income"])
        if not raw["district"] or charge is None or not 0 < charge < 20000 or (share is not None and not 0 < share < 1):
            skipped.append(f"line {line} ({raw['district'] or 'no name'})")
            continue
        record: dict[str, Any] = {field: raw[field] or None for field in HEADINGS.values()}
        record.update(average_charge_nzd=tidy(round(charge, 2)), charge_percent_of_median_income=None if share is None else tidy(round(100 * share, 2)),
                      water_connections=tidy(number(raw["water_connections"])), network_km=tidy(number(raw["network_km"])))
        for field in ("supplier_type_now", "supplier_type_expected"):
            record[field] = TYPES.get(raw[field], raw[field] or None)
        records.append(record)
    if not records:
        raise changed("the Data sheet has no readable districts")
    for record in records:
        record["same_estimate_as"] = [other["district"] for other in records if other is not record and record["supplier_expected"] and other["supplier_expected"] == record["supplier_expected"]
                                      and other["average_charge_nzd"] == record["average_charge_nzd"]]
    return records, {"source_url": urls[0], "source_page": PAGE, "retrieved_at": retrieved, "charge_year": period}, book


def details(book: Workbook, extra: dict[str, Any]) -> list[dict[str, Any]]:
    """The versions of the workbook, newest first. Sets where the charge and share come from, and the data's date."""
    versions = []
    for line, cells in book.rows("Change log"):
        when = as_date(cells.get(1, ""))
        if when:
            versions.append({"version": cells.get(0), "date": when, "change": " ".join(cells.get(2, "First version").split())})
        elif line > 1:
            raise changed(f"line {line} of the Change log has no date")
    if not versions:
        raise changed("the workbook's Change log has no versions")
    versions.sort(key=lambda v: v["date"], reverse=True)
    about = {fold(cells.get(0, "")): (cells.get(1, ""), cells.get(2, "")) for _, cells in book.rows("Sources")}
    charge = about.get("average charge", ("", ""))
    share = next((text for name, text in about.items() if name.startswith("affordability ratio")), ("", ""))
    if not re.search(r"water supply and wastewater", charge[0]):
        raise changed("the Sources sheet no longer says that the average charge covers water supply and wastewater")
    start = int(extra["charge_year"][:4])
    if f"{start}/{start + 1}" not in charge[0]:
        raise changed("the charge year in Sources does not match the supplier year in Data")
    extra.update(latest_data=versions[0]["date"], file_version=versions[0]["version"],
                 charge_definition=" ".join(charge[0].split()), charge_source=" ".join(charge[1].split()), income_share_source=" ".join(share[1].split()))
    return versions


def find(query: str, names: list[str]) -> list[str]:
    query = re.sub(r"(?i)\s+council$", "", query.strip())
    hits = [ALIASES[fold(query)]] if ALIASES.get(fold(query)) in names else matching(query, names, every=True)
    if not hits:
        raise SkillError(2, f"no district matches {query!r}. The source goes by council, not town or suburb. Choose from: {choices(names, 80)}")
    return hits


def cmd_charges(args):
    skipped: list[str] = []
    records, extra, book = load(skipped)
    details(book, extra)
    everything = records
    if args.district:
        hits = {name for query in args.district for name in find(query, [r["district"] for r in everything])}
        records = [r for r in records if r["district"] in hits]
    if args.supplier:
        names = some_of(args.supplier, {r[field] for r in everything for field in ("supplier_now", "supplier_expected") if r[field]}, "water supplier", every=True)
        records = [r for r in records if r["supplier_now"] in names or r["supplier_expected"] in names]
    if args.council_class:
        name = one_of(args.council_class, {r["council_class"] for r in everything if r["council_class"]}, "council class")
        records = [r for r in records if r["council_class"] == name]
    if args.sort == "name":
        records = sorted(records, key=lambda r: fold(r["district"]))
    else:
        records = sorted(records, key=lambda r: r["average_charge_nzd"], reverse=args.sort == "dearest")
    shown, counts = support.page(records, args.limit)
    warnings = []
    if any(r["same_estimate_as"] for r in shown):
        warnings.append("The source gives one figure to all districts named in same_estimate_as, which expect to share a supplier. It may differ from what each council charges now.")
    if extra["charge_year"] and support.today() > date(int(extra["charge_year"][:4]) + 1, 6, 30):
        warnings.append(f"STALE: the estimates are for {extra['charge_year']}, which has ended.")
    extra.update(counts, districts_in_source=len(everything), units="NZD a year for an average household connection; share in percent",
                 note="Estimated averages for water supply and wastewater together, not a bill. The source does not say whether GST is included. "
                      "Methods differ between suppliers, so small differences mean little.")
    return shown, support.finish(extra, warnings, skipped), COLUMNS


def cmd_versions(args):
    skipped: list[str] = []
    _, extra, book = load(skipped)
    versions = details(book, extra)
    shown, counts = support.page(versions, None)
    extra.update(counts)
    return shown, support.finish(extra, [], skipped), ("version", "date", "change")


def build() -> ArgumentParser:
    parser = ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    charges = commands.add_parser("charges", help="average charge, share of income, charging method and supplier by district")
    charges.set_defaults(func=cmd_charges)
    charges.add_argument("district", nargs="*", help="council areas such as Ashburton or 'Palmerston North' (default: all)")
    charges.add_argument("--supplier", help="water supplier now or expected, such as Watercare or 'Tiaki Wai'")
    charges.add_argument("--class", dest="council_class", help="Metro, Provincial or Rural")
    charges.add_argument("--sort", choices=("name", "dearest", "cheapest"), default="name")
    charges.add_argument("--limit", type=positive, help="most rows to return (default: all)")
    versions = commands.add_parser("versions", help="what changed in each version of the source")
    versions.set_defaults(func=cmd_versions)
    for command in (charges, versions):
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(NAME, build(), argv, PAGE)


if __name__ == "__main__":
    raise SystemExit(main())
