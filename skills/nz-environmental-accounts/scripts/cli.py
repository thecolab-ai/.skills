#!/usr/bin/env python3
"""Stats NZ environmental-economic accounts: protection spending, environmental taxes, marine economy, renewable energy."""
from __future__ import annotations

import csv
import io
import re

import statsnz
from skillbase import Answer, Changed, Fail, Parser, nztime, plain, run

RELEASE = statsnz.SITE + "/information-releases/environmental-economic-accounts-data-to-{year}/"
HOME = RELEASE.format(year=2024)
LICENCE = "CC BY 4.0, attribute Stats NZ (https://www.stats.govt.nz/about-us/copyright/)"
END = ["units", "magnitude", "source", "data_value", "flag"]
ACCOUNTS = {
    "expenditure": ("environmental-protection-expenditure-account", ["year", "sector", "class", "cfn_tle1", "cfn_tle2"],
                    "Stats NZ calls the protection expenditure account experimental. Councils are one national total, not listed one by one."),
    "tax": ("environmental-tax-account", ["year", "Industry_code", "Industry_desc", "Environmental_base", "National_accounts_var"],
            "Series starting 'All taxes' cover all government tax, not environmental tax."),
    "marine": ("marine-economy-account", ["year", "category", "variable"], "Direct contribution of marine industries only."),
    "energy": ("renewable-energy-stock-account", ["year", "resource", "variable"],
               "Dollar stocks are the estimated asset value of the resource used to make electricity, not the value of power stations."),
}
UNITS = {("Dollars", "Millions"): "$ million", ("Dollars", "Thousands"): "$ thousand", ("Dollars", "Actual"): "$",
         ("Proportion", "Actual"): "%", ("Percent", "Actual"): "%", ("Number", "Percent"): "%",
         ("Number", "Actual"): "people", ("Gigawatt hours", "Actual"): "GWh"}
FLAGS = {"F": "final", "P": "provisional", "R": "revised", "": None}
WORDS = {"council": "local government", "councils": "local government", "operating": "final consumption expenditure",
         "capital": "gross fixed capital formation", "sewage": "wastewater", "rubbish": "solid waste",
         "jobs": "wage and salary earners", "asset value": "closing stock"}


def label(account: str, row: dict) -> str:
    """One readable name per series, built only from the published columns."""
    if account == "expenditure":
        if row["cfn_tle1"] == "Total":
            name = f"{row['sector']}: all spending, {row['cfn_tle2']}"
        else:
            kind = "total" if row["class"] == "Total" else row["class"]
            name = f"{row['sector']}: environmental protection, {kind}, {row['cfn_tle2']}"
        if row["units"] == "Proportion":
            name += f" (share of the sector's total {row['cfn_tle2'].lower()})"
        return name
    if account == "tax":
        base, industry, variable = row["Environmental_base"], row["Industry_desc"], row["National_accounts_var"]
        if base == "Total":
            return "Total environmental taxes"
        if base:
            return f"Environmental taxes by base: {base}"
        if variable:
            return f"{'All taxes' if row['source'] == 'National Accounts' else 'Environmental taxes'}: {variable}"
        return f"Environmental taxes paid by: {industry}" if industry else ""
    first = row["category" if account == "marine" else "resource"]
    variable = row["variable"].replace("Cont. to ME Wage", "Contribution to marine economy wage")
    if account == "energy" and row["magnitude"] == "Percent":
        variable = f"share of total {'generation' if variable == 'Gigawatt hours' else variable.lower()}"
    if account == "energy" and variable == "Prices":
        variable = "average electricity price"
    return f"{first}: {variable}" if first and variable else ""


def unit(account: str, row: dict) -> str:
    if account == "energy" and row["variable"] == "Prices":
        return "average price (the file does not state the unit)"
    return UNITS.get((row["units"], row["magnitude"]), f"{row['units']} ({row['magnitude']})")


def read(account: str, body: bytes) -> tuple[list[dict], list[str]]:
    rows = list(csv.DictReader(io.StringIO(body.decode("utf-8-sig"))))
    if not rows or list(rows[0]) != ACCOUNTS[account][1] + END:
        raise Changed(f"the {account} file does not have the documented columns")
    series: dict[tuple[str, str], dict] = {}
    skipped = []
    for line, row in enumerate(rows, 2):
        try:
            name, year, text = label(account, row), int(row["year"]), row["data_value"].strip()
            if None in row or not name or not 1990 < year < 2100 or not row["units"] or not row["magnitude"]:
                raise ValueError
            if row["flag"] is None:
                raise ValueError
            value = None if not text else float(text) if "." in text else int(text)
            entry = series.setdefault((name, unit(account, row)), {
                "account": account, "series": name, "unit": unit(account, row), "source": row["source"], "values": {}})
            if year in entry["values"]:
                entry["values"][year] = {"year_ended_march": year, "value": None, "flag": None}
                raise ValueError
            entry["values"][year] = {"year_ended_march": year, "value": value,
                                     "flag": FLAGS.get(row["flag"].strip(), row["flag"].strip())}
        except (ValueError, TypeError, AttributeError):
            skipped.append(f"line {line} ({row.get('year')} {', '.join(str(row.get(c)) for c in ACCOUNTS[account][1][1:])})")
    if not series:
        raise Changed(f"no {account} figures could be read")
    return list(series.values()), skipped


def release() -> tuple[dict, str, list[str]]:
    """The newest release: data to March of year Y comes out in March of Y+2."""
    today = nztime.now()
    expected = today.year - (2 if today.month >= 3 else 3)
    for year in (expected, expected - 1):
        url = RELEASE.format(year=year)
        try:
            page = statsnz.page(url, missing="not published")
        except Fail as exc:
            if exc.code != 2 or year != expected:
                raise exc if exc.code != 2 else Fail(6, "source moved: no environmental-economic accounts release found") from exc
            continue
        late = [] if year == expected else [f"The release with data to {expected} was not found at its expected address, so this is data to {year}."]
        return page, url, late
    raise Changed("no release found")


def account(args) -> Answer:
    if args.year is not None and args.since is not None:
        raise Fail(2, "use --year or --from, not both")
    if 0 in (args.year, args.since):
        raise Fail(2, "give a year in the account's range")
    page, url, notes = release()
    prefix, _, caution = ACCOUNTS[args.account]
    links = [d["DocumentLink"] for d in statsnz.documents(page)
             if str(d["DocumentLink"]).rsplit("/", 1)[-1].lower().startswith(prefix) and str(d["DocumentLink"]).lower().endswith(".csv")]
    if len(links) != 1:
        raise Changed(f"expected one {args.account} CSV on {url}, found {len(links)}")
    link = statsnz.SITE + links[0]
    series, skipped = read(args.account, statsnz.get(link))
    years = sorted({y for s in series for y in s["values"]})
    first, last = years[0], years[-1]
    expected = int(url.rstrip("/").rsplit("-", 1)[1])
    if last != expected:
        raise Changed(f"the {args.account} file ends in {last}, expected {expected}")
    for asked in (args.year, args.since):
        if asked and not first <= asked <= last:
            raise Fail(2, f"the {args.account} account covers years ended March {first} to {last}")
    chosen = series
    for term in args.term:
        key = WORDS.get(plain(term), plain(term))
        found = [s for s in chosen if re.search(r"(?<!\w)" + re.escape(key), plain(s["series"]))]
        if not key or not found:
            names = "; ".join(dict.fromkeys(s["series"] for s in chosen))
            raise Fail(2, f"no {args.account} series matches {term!r}. Published here: {names[:1500]}")
        chosen = found
    wanted = [args.year] if args.year else [y for y in years if y >= (args.since or last)]
    results, absent = [], 0
    for item in chosen:
        values = [item["values"].get(y) or {"year_ended_march": y, "value": None, "flag": None} for y in wanted]
        absent += sum(v["value"] is None for v in values)
        results.append({**item, "values": values})
    notes += ["Years end 31 March. Dollar figures are in current prices, so they include inflation.", caution]
    if absent:
        notes.append(f"{absent} value(s) are unavailable. Check any skipped rows. They are not zero.")
    if any(v["value"] == 0 for r in results for v in r["values"]):
        notes.append("A figure shown as 0 can be a small amount rounded down.")
    return Answer(results, link, latest_data=f"year ended March {last}", notes=notes, skipped=skipped,
                  extra={"release_page": url, "released": str(page["PageDate"])[:10], "first_year": first, "last_year": last})


def show(row: dict) -> str:
    def cell(v: dict) -> str:
        text = "unavailable" if v["value"] is None else f"{v['value']:,}"
        return f"{v['year_ended_march']}: {text}" + (f" ({v['flag']})" if v["flag"] else "")
    return f"{row['series']} [{row['unit']}]\n  " + "; ".join(map(cell, row["values"]))


def main(argv: list[str] | None = None) -> int:
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="account", required=True, parser_class=Parser)
    for name, about in (("expenditure", "central and local government spending on environmental protection"),
                        ("tax", "environmental taxes by base, industry and share of all tax"),
                        ("marine", "GDP, earnings and jobs in the marine economy"),
                        ("energy", "renewable electricity: asset value, resource rent and generation")):
        one = sub.add_parser(name, help=about)
        one.add_argument("term", nargs="*", help="words the series name must contain, for example councils wastewater")
        one.add_argument("--year", type=int, help="one year ended March; the latest when left out")
        one.add_argument("--from", dest="since", type=int, metavar="YEAR", help="every year from this one")
        one.add_argument("--json", action="store_true", help="machine-readable output")
    return run(parser, account, show, publisher="Stats NZ", url=HOME, licence=LICENCE, argv=argv)


if __name__ == "__main__":
    raise SystemExit(main())
