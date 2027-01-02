#!/usr/bin/env python3
"""Named capital projects disclosed by New Zealand's regulated airports: actual, forecast and forward plans."""
from __future__ import annotations

import html
import re
import sys
from collections import Counter
from urllib.parse import urljoin

from frame import Answer, Fail, Parser, get, has_words, plain, run
from workbook import Workbook, excel_date

HOSTS = ("www.comcom.govt.nz",)
INDEX = ("https://www.comcom.govt.nz/regulated-industries/airports/"
         "regulated-airports-performance-and-data/information-disclosed-by-airports/")
SOURCE = (INDEX, "Commerce Commission",
          "CC BY 4.0, third-party material excepted (https://www.comcom.govt.nz/using-our-website/copyright/)")
AIRPORTS = {"auckland": "Auckland Airport", "christchurch": "Christchurch Airport", "wellington": "Wellington Airport"}
CODES = {"akl": "auckland", "chc": "christchurch", "wlg": "wellington"}
MEASURES = {
    "Forecast for Current Disclosure Year": "forecast_year",
    "Actual for Current Disclosure Year": "actual_year",
    "% Variance for Current Disclosure Year": "variance_year",
    "Forecast for Period to Date": "forecast_period_to_date",
    "Actual for Period to Date": "actual_period_to_date",
    "% Variance for Period to Date": "variance_period_to_date",
}
MONTHS = "january february march april may june july august september october november december".split()
UNITS = "NZD thousand ($000), as disclosed"


def airport(value: str) -> str:
    key = plain(value).removesuffix(" airport").removesuffix(" international")
    key = CODES.get(key, key)
    if key not in AIRPORTS:
        raise Fail(2, f"unknown airport {value!r}: only auckland, christchurch and wellington are regulated and disclosed")
    return AIRPORTS[key]


def year(value: str) -> str:
    if value not in ("latest", "all") and not re.fullmatch(r"20\d\d", value):
        raise Fail(2, f"invalid year {value!r}: give a disclosure year such as 2025, latest or all")
    return value


def find_workbook(page: str) -> tuple[str, str]:
    """The newest consolidated disclosure database linked from the index: (address, title)."""
    found = []
    for href, body in re.findall(r'<a\s[^>]*?href="([^"]+\.xlsx)"[^>]*>(.*?)</a>', page, re.S | re.I):
        if "information-disclosure-database" not in href.lower():
            continue
        title = re.search(r'class="file__title">(.*?)</span>', body, re.S)
        when = re.search(r"to-([a-z]+)-(20\d\d)", href, re.I)
        month = MONTHS.index(when[1].lower()) + 1 if when and when[1].lower() in MONTHS else 0
        if not month:
            raise Fail(6, "cannot date a disclosure database link, so the latest workbook is unknown")
        found.append(((int(when[2]), month), urljoin(INDEX, html.unescape(href)),
                      " ".join(html.unescape(title[1]).split()) if title else href.rsplit("/", 1)[-1]))
    if not found:
        raise Fail(6, "the disclosure index no longer links an information disclosure database workbook")
    return max(found)[1:]


def load() -> tuple[Workbook, dict]:
    address, title = find_workbook(get(INDEX, HOSTS).text)
    reply = get(address, HOSTS, timeout=60)
    book = Workbook(reply.body)
    return book, {"source_url": address, "retrieved_at": reply.retrieved_at,
                  "workbook": {"title": title, **book.release()}}


def number(text: str | None) -> float | None:
    if text is None:
        return None
    value = float(text)
    if value != value or abs(value) > 1e12:
        raise ValueError(f"unusable number {text}")
    return value


def base(row: dict) -> dict:
    if row["Airport"] not in AIRPORTS.values() or not re.fullmatch(r"20\d\d", row["Disclosure year"] or "") or not row["Description"]:
        raise ValueError("missing airport, disclosure year or project name")
    if not re.fullmatch(r"[0-9]+", row["Schedule reference"] or ""):
        raise ValueError("missing or invalid schedule reference")
    begin, end = excel_date(row["Period beginning"]), excel_date(row["Period ending"])
    if not begin or not end or begin > end:
        raise ValueError("unreadable period")
    return {"airport": row["Airport"], "disclosure_year": int(row["Disclosure year"]), "name": " ".join(row["Description"].split()),
            "schedule_reference": row["Schedule reference"], "period_beginning": begin, "period_ending": end}


def is_total(name: str) -> bool:
    return plain(name) == "total capital expenditure"


def fault(row: dict, exc: Exception) -> dict:
    return {"airport": row["Airport"], "year": row["Disclosure year"], "text": f"{row['Airport']} {row['Disclosure year']} {row['Description']}: {exc}"}


def comparisons(rows) -> tuple[list[dict], list[dict]]:
    """Schedule 6a: one record per airport, year and project line, with six published measures."""
    records: dict[tuple, dict] = {}
    skipped: list[dict] = []
    for row in rows:
        if not (row["Section"] or "").startswith("6a:") or row["Category"] != "Capital projects":
            continue
        if not plain(row["Description"]) and row["Value"] in (None, "0"):
            continue  # an unused line of the disclosure form
        try:
            line = base(row)
            measure = MEASURES.get(row["Sub-category"])
            units = "proportion" if measure and measure.startswith("variance") else "$000"
            if measure is None or row["Units"] != units:
                raise ValueError(f"unexpected measure {row['Sub-category']!r} in {row['Units']!r}")
            value = number(row["Value"])
        except ValueError as exc:
            skipped.append(fault(row, exc))
            continue
        key = (line["airport"], line["disclosure_year"], line["schedule_reference"], line["name"])
        record = records.setdefault(key, {
            **line, "line_type": "total" if is_total(line["name"]) else "project", "units": UNITS,
            **dict.fromkeys(MEASURES.values()), "section": row["Section"]})
        record[measure] = value
    return list(records.values()), skipped


def forward(rows) -> tuple[list[dict], list[dict]]:
    """Schedule 18 forecast capital expenditure: one record per disclosure and line, with a value per year."""
    records: dict[tuple, dict] = {}
    skipped: list[dict] = []
    for row in rows:
        if not re.match(r"18\([ivx]+\):? *forecast capital expenditure", row["Section"] or "", re.I):
            continue
        try:
            line = base(row)
            if row["Units"] != "$000":
                raise ValueError(f"unexpected units {row['Units']!r}")
            value = number(row["Value"])
            if row["Sub-category"] not in (None, "Total"):
                raise ValueError(f"unexpected sub-category {row['Sub-category']!r}")
        except ValueError as exc:
            skipped.append(fault(row, exc))
            continue
        key = (line["airport"], line["disclosure_year"], line["schedule_reference"], line["name"])
        begin, end = line.pop("period_beginning"), line.pop("period_ending")
        record = records.setdefault(key, {**line, "line_type": None, "units": UNITS, "years": [],
                                          "published_total": None, "section": row["Section"]})
        if row["Sub-category"] == "Total":
            record["published_total"] = value
        else:
            record["years"].append({"period_beginning": begin, "period_ending": end, "forecast": value})
    # The same schedule lists spending by purpose first and then by project. Recent releases do not label the two
    # blocks, but the purpose block always ends with its own total, before the first project.
    purpose_end: dict[tuple, int] = {}
    for record in records.values():
        if plain(record["name"]) in ("capacity growth", "asset replacement and renewal"):
            key = (record["airport"], record["disclosure_year"])
            purpose_end[key] = max(purpose_end.get(key, 0), int(record["schedule_reference"]) + 1)
    for record in records.values():
        reference = int(record["schedule_reference"])
        by_purpose = reference <= purpose_end.get((record["airport"], record["disclosure_year"]), 0)
        total = is_total(record["name"])
        record["line_type"] = ("purpose total" if total else "purpose") if by_purpose else ("total" if total else "project")
        record["years"].sort(key=lambda item: item["period_ending"])
    lines = list(records.values())
    for key in {(r["airport"], r["disclosure_year"]) for r in lines}:
        unlabelled_total([r for r in lines if (r["airport"], r["disclosure_year"]) == key])
    return lines, skipped


def unlabelled_total(lines: list[dict]) -> None:
    """Some disclosures list the multi-year sum as one more year. The total line shows it: its last value is the sum."""
    total = next((r["years"] for r in lines if r["line_type"] == "total" and r["published_total"] is None), [])
    values = [y["forecast"] or 0 for y in total]
    if len(values) < 4 or not values[-1] or abs(sum(values[:-1]) - values[-1]) > 1:
        return
    for record in lines:
        if record["years"] and record["years"][-1]["period_ending"] == total[-1]["period_ending"]:
            record["published_total"] = record["years"].pop()["forecast"]


def check_dates(plans: list[dict], actual: list[dict]) -> None:
    """Compare the workbook's forecast dates with the airports' own annual comparison.

    Schedule 6a repeats each year's forecast beside the actual. Where the same line has the same amount under a
    different year, the workbook has dated the forward schedule wrongly. Both dates are returned.
    """
    published = {}
    for r in actual:
        if r["forecast_year"]:
            published.setdefault((r["airport"], plain(r["name"])), []).append((r["disclosure_year"], r["forecast_year"]))
    votes: dict[tuple, Counter] = {}
    for r in plans:
        for y in r["years"]:
            for when, amount in published.get((r["airport"], plain(r["name"])), []) if y["forecast"] and "purpose" not in r["line_type"] else []:
                if abs(amount - y["forecast"]) <= 0.1:
                    votes.setdefault((r["airport"], r["disclosure_year"]), Counter())[when - int(y["period_ending"][:4])] += 1
    for r in plans:
        count = votes.get((r["airport"], r["disclosure_year"]), Counter())
        shift, matches = count.most_common(1)[0] if count else (None, 0)
        known = matches >= 3 and matches >= 0.8 * sum(count.values())
        r["date_check"] = {"matching_amounts": matches, "workbook_dates_agree": shift == 0 if known else None}
        for y in r["years"]:
            y["annual_comparison_period_ending"] = f"{int(y['period_ending'][:4]) + shift}{y['period_ending'][4:]}" if known else None


def choose(records: list[dict], args, wanted: tuple[str, ...]) -> list[dict]:
    """Apply the airport, year and name filters. A year with no disclosure is an error, not an empty answer."""
    if not records:
        raise Fail(6, "the workbook holds no capital project rows any more")
    name = airport(args.airport) if args.airport else None
    pool = [r for r in records if name in (None, r["airport"])]
    years = {a: sorted({r["disclosure_year"] for r in pool if r["airport"] == a}) for a in {r["airport"] for r in pool}}
    if not years:
        raise Fail(6, f"the workbook holds no capital project rows for {name}")
    if args.year == "latest":
        pool = [r for r in pool if r["disclosure_year"] == years[r["airport"]][-1]]
    elif args.year != "all":
        pool = [r for r in pool if r["disclosure_year"] == int(args.year)]
        if not pool:
            listed = "; ".join(f"{a}: {', '.join(map(str, y))}" for a, y in sorted(years.items()))
            raise Fail(2, f"no disclosure for {args.year}. Available: {listed}")
    pool = [r for r in pool if r["line_type"] in wanted and (not args.project or has_words(args.project, r["name"]))]
    return sorted(pool, key=lambda r: (r["airport"], -r["disclosure_year"], int(r["schedule_reference"])))


def finish(records: list[dict], faults: list[dict], args, meta: dict, notes: list[str]) -> Answer:
    # Only rows that could belong to this answer make it partial.
    wanted, when = getattr(args, "airport", None), getattr(args, "year", "all")
    since = when if when.isdigit() else str(min((r["disclosure_year"] for r in records), default=0)) if when == "latest" else "0"
    skipped = [f["text"] for f in faults if (not wanted or f["airport"] in (None, airport(wanted)))
               and (f["year"] is None or f["year"] == when or (not when.isdigit() and f["year"] >= since))]
    shown = records[: args.limit]
    if not records:
        notes.insert(0, "No project line matches. Names are the airport's own and change between disclosures: try one word, or --year all.")
    reasons = []
    if skipped:
        reasons.append(f"{len(skipped)} unreadable workbook rows skipped: " + " | ".join(skipped[:5]))
    if len(shown) < len(records):
        reasons.append(f"showing {len(shown)} of {len(records)} lines: raise --limit")
    meta.update(matched=len(records), returned=len(shown), skipped=len(skipped), partial=bool(reasons),
                skipped_reasons=reasons, notes=notes)
    return Answer(shown, meta)


def handle(args) -> Answer:
    if getattr(args, "limit", 1) < 1:
        raise Fail(2, "--limit must be 1 or more")
    if getattr(args, "project", None) is not None and not plain(args.project):
        raise Fail(2, "give words from the project name")
    if args.command == "projects":
        args.airport and airport(args.airport)
        year(args.year)
        book, meta = load()
        records, skipped = comparisons(book.database())
        chosen = choose(records, args, ("project", "total") if args.totals else ("project",))
        ends = [r["period_ending"] for r in chosen or records]
        meta["latest_data"] = max(ends)
        return finish(chosen, skipped, args, meta, [
            "Values are $000 for the airport's own disclosure year (Wellington to 31 March, Auckland and Christchurch to 30 June).",
            "Period to date runs from the start of the current pricing period. Variances are the published proportions (-0.5 is 50% under forecast).",
            "A blank cell in the workbook is null here. Spending does not show whether a project is finished, approved or late."])
    if args.command == "forecasts":
        args.airport and airport(args.airport)
        year(args.year)
        book, meta = load()
        database = list(book.database())
        records, skipped = forward(database)
        check_dates(records, comparisons(database)[0])
        kinds = {"project": ("project",), "purpose": ("purpose",)}[args.by]
        chosen = choose(records, args, kinds + (("total",) if args.by == "project" else ("purpose total",)) if args.totals else kinds)
        used = sorted({(r["airport"], r["disclosure_year"]) for r in chosen})
        if used:
            meta["latest_data"] = "forecasts disclosed in " + "; ".join(f"{y} ({a})" for a, y in used)
        shifted = sorted({f"{r['airport']} {r['disclosure_year']}" for r in chosen if r["date_check"]["workbook_dates_agree"] is False})
        unknown = sorted({f"{r['airport']} {r['disclosure_year']}" for r in chosen if r["date_check"]["workbook_dates_agree"] is None})
        warn = []
        if shifted:
            warn.append("The workbook dates these forecasts a year away from the airport's own annual comparison (schedule 6a), which has the "
                        f"same amounts: {', '.join(shifted)}. Use annual_comparison_period_ending; period_ending is the workbook's date.")
        if unknown:
            warn.append(f"The forecast dates could not be checked against the annual comparison: {', '.join(unknown)}.")
        return finish(chosen, skipped, args, meta, warn + [
            "Forecasts were set at the airport's price-setting disclosure and are not updated until the next one.",
            "published_total is the source's multi-year total for the line, not one year's value. Values are $000."])
    book, meta = load()
    database = list(book.database())
    actual, bad = comparisons(database)
    plans, bad2 = forward(database)
    check_dates(plans, actual)
    rows = []
    for name in AIRPORTS.values():
        done = [r for r in actual if r["airport"] == name]
        planned = [r for r in plans if r["airport"] == name]
        if done or planned:
            rows.append({"airport": name,
                         "actual_disclosure_years": sorted({r["disclosure_year"] for r in done}),
                         "latest_actual_period_ending": max((r["period_ending"] for r in done), default=None),
                         "forecast_disclosure_years": sorted({r["disclosure_year"] for r in plans if r["airport"] == name}),
                         "latest_forecast_period_ending": max((y["annual_comparison_period_ending"] or y["period_ending"]
                                                               for r in planned for y in r["years"]), default=None)})
    if not rows:
        raise Fail(6, "the workbook holds no capital project rows any more")
    meta["latest_data"] = max(r["latest_actual_period_ending"] or "" for r in rows)
    args.limit = 10
    return finish(rows, bad + bad2, args, meta, ["Only Auckland, Christchurch and Wellington disclose under this regime."])


def money(value: float | None) -> str:
    return "not given" if value is None else f"{value:,.1f}"


def show(answer: Answer):
    book = answer.meta["workbook"]
    yield f"{book['title']} (version {book['version']}, released {book['released']}). Values in $000."
    for r in answer.results:
        if "actual_disclosure_years" in r:
            years = r["actual_disclosure_years"]
            period = f"{years[0]} to {years[-1]}, to {r['latest_actual_period_ending']}" if years else "not listed"
            forecasts = ", ".join(map(str, r["forecast_disclosure_years"]))
            plan = f"disclosed {forecasts}, to {r['latest_forecast_period_ending']}" if forecasts else "not listed"
            yield f"{r['airport']}: actuals {period}; forecasts {plan}"
        elif "years" in r:
            yield f"{r['airport']}, {r['disclosure_year']} disclosure: {r['name']} (total {money(r['published_total'])})"
            for y in r["years"]:
                checked = y["annual_comparison_period_ending"]
                odd = f" (dated {y['period_ending']} in the workbook)" if checked and checked != y["period_ending"] else ""
                yield f"  year to {checked or y['period_ending']}{odd}: {money(y['forecast'])}"
        else:
            yield f"{r['airport']}, year to {r['period_ending']}: {r['name']}"
            yield (f"  year: actual {money(r['actual_year'])}, forecast {money(r['forecast_year'])}; "
                   f"period to date: actual {money(r['actual_period_to_date'])}, forecast {money(r['forecast_period_to_date'])}")
    yield f"{answer.meta['returned']} of {answer.meta['matched']} lines"


def build() -> Parser:
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    projects = sub.add_parser("projects", help="actual against forecast spending on named projects")
    plans = sub.add_parser("forecasts", help="forward capital forecasts by year")
    listing = sub.add_parser("disclosures", help="which airports and years the workbook covers")
    for command in (projects, plans):
        command.add_argument("--airport", help="auckland, christchurch or wellington (default: all three)")
        command.add_argument("--year", default="latest", help="disclosure year, latest (default) or all")
        command.add_argument("--project", help="words in the project name")
        command.add_argument("--totals", action="store_true", help="also return the published total lines")
        command.add_argument("--limit", type=int, default=200, help="most lines to return (default 200)")
    plans.add_argument("--by", choices=("project", "purpose"), default="project",
                       help="project lines (default) or growth against renewal")
    for command in (projects, plans, listing):
        command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(build(), handle, show, SOURCE, argv)


if __name__ == "__main__":
    sys.exit(main())
