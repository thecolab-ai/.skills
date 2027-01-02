#!/usr/bin/env python3
"""Asset replacement plans, actual spending and reported asset condition of New Zealand's regulated gas networks."""
from __future__ import annotations

import csv
import gzip
import html
import io
import json
import re
import sys
import zlib
from datetime import date
from urllib.parse import urljoin

from frame import Answer, Fail, Parser, get, has_words, plain, run

HOSTS = ("www.comcom.govt.nz",)
INDEX = ("https://www.comcom.govt.nz/regulated-industries/gas-pipelines/"
         "gas-pipelines-performance-and-data/information-disclosed-by-gas-pipeline-businesses/")
SOURCE = (INDEX, "Commerce Commission",
          "CC BY 4.0, third-party material excepted (https://www.comcom.govt.nz/using-our-website/copyright/)")
# Current businesses. The transmission file also holds owners before First Gas, reached with their own names.
BUSINESSES = {
    "gasnet": ("GasNet", "GDB"), "vector": ("Vector Distribution", "GDB"), "powerco": ("Powerco", "GDB"),
    "firstgas-distribution": ("First Gas Distribution", "GDB"), "firstgas-transmission": ("First Gas Transmission", "GTB"),
}
ALIASES = {"vector distribution": "vector", "first gas distribution": "firstgas-distribution",
           "first gas transmission": "firstgas-transmission", "firstgas distribution": "firstgas-distribution",
           "firstgas transmission": "firstgas-transmission", "transmission": "firstgas-transmission"}
COLUMNS = {"NETWORK", "DISC_YR", "SCH_REF", "SCHEDULE", "SECTION", "CATEGORY", "SUB_CATEGORY", "DESCRIPTION",
           "PERIOD_BEGINNING", "PERIOD_ENDING", "UNITS", "VALUE", "VERSION"}
KINDS = {"GDB": "distribution", "GTB": "transmission"}
RENEWAL = "asset replacement and renewal"
UNITS = "NZD thousand ($000), as disclosed"
GRADES = {"grade 1": "grade_1", "grade 2": "grade_2", "grade 3": "grade_3", "grade 4": "grade_4",
          "grade unknown": "grade_unknown", "data accuracy 1 4": "data_accuracy_1_to_4",
          "of asset forecast to be replaced in next five years": "forecast_replacement_next_5_years"}


def businesses(value: str | None) -> list[str]:
    if value is None:
        return list(BUSINESSES)
    key = plain(value)
    key = ALIASES.get(key, key.replace(" ", "-"))
    if key in ("firstgas", "first-gas"):
        return ["firstgas-distribution", "firstgas-transmission"]
    if key not in BUSINESSES:
        raise Fail(2, f"unknown gas network {value!r}: choose {', '.join(BUSINESSES)}")
    return [key]


def find_files(page: str) -> dict[str, dict]:
    """The newest full file for distribution (GDB) and transmission (GTB)."""
    found: dict[str, dict] = {}
    for href in re.findall(r'href="([^"]+\.csv\.gz)"', page):
        match = re.search(r"/(GDB|GTB)_ID_Full_(\d{4})\.(\d{2})\.v(\d+)\.csv\.gz$", html.unescape(href))
        if match:
            order = tuple(map(int, match.groups()[1:]))
            if match[1] not in found or order > found[match[1]]["order"]:
                found[match[1]] = {"order": order, "version": f"{match[2]}.{match[3]}.v{match[4]}",
                                   "url": urljoin(INDEX, html.unescape(href))}
    if not found:
        raise Fail(6, "the disclosure index no longer links the full gas data files")
    return found


def released(kind: str, version: str) -> str | None:
    """The date the Commission gives this release in its version history, or None."""
    address = urljoin(INDEX, f"/assets/regulated-industries/gas-pipelines/{kind}_ID_Version_History.json")
    try:
        entries = next(iter(json.loads(get(address, HOSTS, json_body=True).text).values()))["fields"]
        return next((e["DATE"] for e in entries if e.get("VERSION") == version), None)
    except (Fail, ValueError, KeyError, TypeError, AttributeError, StopIteration):
        return None


def read_rows(body: bytes, kind: str, schedule: str) -> list[dict]:
    """The rows of one schedule from a gzip CSV file."""
    try:
        with gzip.open(io.BytesIO(body), "rt", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            missing = (COLUMNS | {kind}) - set(reader.fieldnames or [])
            if missing:
                raise Fail(6, f"the {kind} file has lost columns: {', '.join(sorted(missing))}")
            return [row for row in reader if (row["SCHEDULE"] or "").startswith(f"SCHEDULE {schedule}:")]
    except (OSError, EOFError, zlib.error, UnicodeDecodeError, csv.Error) as exc:
        raise Fail(6, f"the {kind} file cannot be read: {exc}") from exc


def load(chosen: list[str], schedule: str) -> tuple[list[dict], dict, list[str]]:
    """Rows of one schedule for the chosen networks. One failed file of two leaves a partial answer."""
    files = find_files(get(INDEX, HOSTS).text)
    rows, sources, problems, last = [], [], [], None
    for kind in ("GDB", "GTB"):
        names = {BUSINESSES[b][0] for b in chosen if BUSINESSES[b][1] == kind}
        if not names:
            continue
        try:
            if kind not in files:
                raise Fail(6, f"the index no longer links the {KINDS[kind]} file")
            info = files[kind]
            reply = get(info["url"], HOSTS, timeout=60)
            table = read_rows(reply.body, kind, schedule)
            if not table:
                raise Fail(6, f"the {KINDS[kind]} file has no schedule {schedule} rows any more")
        except Fail as exc:
            last = exc
            problems.append(f"{KINDS[kind]} file missing from this answer: {exc}")
            continue
        for row in table:
            if row[kind] not in names:
                continue
            if not re.fullmatch(r"20\d\d", row["DISC_YR"] or ""):
                problems.append(f"{row[kind]}: skipped a row with an unreadable disclosure year")
                continue
            rows.append({**row, "business": row[kind], "kind": KINDS[kind], "source_url": info["url"]})
        sources.append({"file": KINDS[kind], "url": info["url"], "version": info["version"],
                        "released": released(kind, info["version"]), "retrieved_at": reply.retrieved_at})
    if not sources:
        raise last or Fail(6, "no gas data file could be read")
    return rows, {"sources": sources, "source_url": sources[0]["url"] if len(sources) == 1 else INDEX,
                  "retrieved_at": sources[0]["retrieved_at"]}, problems


def number(text: str | None) -> float | None:
    if text is None or text.strip() in ("", "NA"):
        return None
    value = float(text)
    if value != value or abs(value) > 1e12:
        raise ValueError(f"unusable number {text}")
    return value


def day(text: str | None) -> str | None:
    return None if text in (None, "", "NA") else date.fromisoformat(text).isoformat()


def years_of(rows: list[dict]) -> dict[str, list[int]]:
    years: dict[str, set[int]] = {}
    for row in rows:
        if re.fullmatch(r"20\d\d", row["DISC_YR"] or ""):
            years.setdefault(row["business"], set()).add(int(row["DISC_YR"]))
    return {name: sorted(found) for name, found in years.items()}


def pick_year(rows: list[dict], wanted: str) -> list[dict]:
    """Rows of one disclosure year, or each network's latest."""
    years = years_of(rows)
    if not years:
        raise Fail(6, "the files hold no rows for this network and schedule")
    if wanted == "all":
        return rows
    if wanted == "latest":
        return [r for r in rows if r["DISC_YR"] == str(years[r["business"]][-1])]
    if not re.fullmatch(r"20\d\d", wanted):
        raise Fail(2, f"invalid year {wanted!r}: give a disclosure year such as 2026, latest or all")
    picked = [r for r in rows if r["DISC_YR"] == wanted]
    if not picked:
        raise Fail(2, f"no disclosure for {wanted}. Available: " + "; ".join(f"{n}: {', '.join(map(str, y))}" for n, y in sorted(years.items())))
    return picked


def head(row: dict) -> dict:
    return {"business": row["business"], "network_type": row["kind"], "sub_network": None if row["NETWORK"] in ("All", "", "NA") else row["NETWORK"],
            "disclosure_year": int(row["DISC_YR"])}


def is_total(name: str) -> bool:
    return plain(name).endswith("total") or plain(name).startswith((RENEWAL, "capital contributions"))


def renewals(rows: list[dict], by_asset: bool, price: str) -> tuple[list[dict], list[str], list[str]]:
    """Schedule 11a: forecast replacement and renewal spending, one record per network (or asset line)."""
    records: dict[tuple, dict] = {}
    skipped, undated = [], set()
    for row in rows:
        section, name = row["SECTION"] or "", row["DESCRIPTION"] or ""
        if by_asset:
            if not (section.startswith("11a(iv)") and plain(row["CATEGORY"]).startswith(RENEWAL)):
                continue
        elif not (section.startswith("11a(i):") and plain(name) == RENEWAL and plain(row["SUB_CATEGORY"]) == f"{price} price forecasts"):
            continue
        try:
            if row["UNITS"] != "$000":
                raise ValueError(f"unexpected units {row['UNITS']}")
            begin, end = day(row["PERIOD_BEGINNING"]), day(row["PERIOD_ENDING"])
            value = number(row["VALUE"])
            top = head(row)
        except ValueError as exc:
            skipped.append(f"{row['business']} {row['DISC_YR']} {name}: {exc}")
            continue
        if end is None:
            undated.add(f"{row['business']} {row['DISC_YR']}")
            continue
        group = None if row["SUB_CATEGORY"] in ("NA", "") else row["SUB_CATEGORY"]
        key = (row["business"], row["NETWORK"], row["DISC_YR"], row["SCH_REF"], group, name)
        record = records.setdefault(key, {
            **top, "asset_group": group if by_asset else None, "line": name, "line_type": "total" if by_asset and is_total(name) else "line",
            "price_basis": "constant" if by_asset else price, "units": UNITS, "years": [], "schedule_section": section,
            "release": row["VERSION"], "source_url": row["source_url"]})
        record["years"].append({"period_beginning": begin, "period_ending": end, "forecast": value})
    for record in records.values():
        record["years"].sort(key=lambda y: y["period_ending"])
    return list(records.values()), skipped, sorted(undated)


def spending(rows: list[dict], by_asset: bool) -> tuple[list[dict], list[str]]:
    """Schedule 6a: actual replacement and renewal spending for each disclosure year."""
    out, skipped = [], []
    for row in rows:
        section, name = row["SECTION"] or "", row["DESCRIPTION"] or ""
        if by_asset:
            if not (section.startswith("6a(iv)") and plain(row["CATEGORY"]) == RENEWAL):
                continue
        elif not (section.startswith("6a(i):") and plain(name) == RENEWAL):
            continue
        try:
            if row["UNITS"] != "$000":
                raise ValueError(f"unexpected units {row['UNITS']}")
            group = None if row["SUB_CATEGORY"] in ("NA", "") or not by_asset else row["SUB_CATEGORY"]
            out.append({**head(row), "asset_group": group, "line": name, "line_type": "total" if by_asset and is_total(name) else "line",
                        "period_beginning": day(row["PERIOD_BEGINNING"]), "period_ending": day(row["PERIOD_ENDING"]),
                        "actual": number(row["VALUE"]), "units": UNITS, "schedule_section": section,
                        "release": row["VERSION"], "source_url": row["source_url"], "_order": int(row["SCH_REF"])})
        except ValueError as exc:
            skipped.append(f"{row['business']} {row['DISC_YR']} {name}: {exc}")
    out.sort(key=lambda r: (r["business"], -r["disclosure_year"], r["_order"]))
    for record in out:
        del record["_order"]
    return out, skipped


def condition(rows: list[dict]) -> tuple[list[dict], list[str]]:
    """Schedule 12a: share of each asset class in each condition grade."""
    records: dict[tuple, dict] = {}
    skipped = []
    for row in rows:
        field = GRADES.get(plain(row["DESCRIPTION"]))
        try:
            if field is None:
                raise ValueError(f"unknown measure {row['DESCRIPTION']!r}")
            value = number(row["VALUE"])
            top, end = head(row), day(row["PERIOD_ENDING"])
            order = int(row["SCH_REF"] or "")
        except ValueError as exc:
            skipped.append(f"{row['business']} {row['DISC_YR']} {row['SUB_CATEGORY']}: {exc}")
            continue
        key = (row["business"], row["NETWORK"], row["DISC_YR"], row["SCH_REF"], row["CATEGORY"], row["SUB_CATEGORY"])
        record = records.setdefault(key, {
            **top, "asset_category": row["CATEGORY"], "asset_class": row["SUB_CATEGORY"], "period_ending": end,
            **dict.fromkeys(GRADES.values()), "asset_measured_in": None, "schedule_section": row["SECTION"],
            "release": row["VERSION"], "source_url": row["source_url"], "_order": order})
        record[field] = value
        if row["UNITS"] in ("km", "No.") and field != "data_accuracy_1_to_4":
            record["asset_measured_in"] = row["UNITS"]
    percent = {(r["business"], r["disclosure_year"]) for r in records.values() if (r["forecast_replacement_next_5_years"] or 0) > 1}
    out = []
    for record in sorted(records.values(), key=lambda r: (r["business"], -r["disclosure_year"], r["_order"])):
        grades = [record[f"grade_{g}"] or 0 for g in (1, 2, 3, 4, "unknown")]
        # Allow rounding of five shares to two decimal places.
        if any(not 0 <= g <= 1 for g in grades) or sum(grades) > 1.025:
            skipped.append(f"{record['business']} {record['disclosure_year']} {record['asset_class']}: impossible grade shares {grades}")
            continue
        out.append(record)
        del record["_order"]
        # All zeros or blanks: the network has none of this asset or did not grade it.
        record["graded"] = any(record[f"grade_{g}"] for g in (1, 2, 3, 4, "unknown"))
        record["replacement_scale"] = ("percent" if (record["business"], record["disclosure_year"]) in percent else "proportion")
    return out, skipped


def finish(records: list[dict], skipped: list[str], problems: list[str], args, meta: dict, notes: list[str]) -> Answer:
    if args.asset:
        records = [r for r in records if has_words(args.asset, r.get("line"), r.get("asset_group"), r.get("asset_category"), r.get("asset_class"))]
        if not records:
            notes.insert(0, f"No asset line matches {args.asset!r}. Try one word such as pipe, station, valve or cathodic.")
    shown = records[: args.limit]
    reasons = list(problems)
    if skipped:
        reasons.append(f"{len(skipped)} unreadable rows skipped: " + " | ".join(skipped[:5]))
    if len(shown) < len(records):
        reasons.append(f"showing {len(shown)} of {len(records)} records: raise --limit")
    meta.update(matched=len(records), returned=len(shown), skipped=len(skipped), partial=bool(reasons), skipped_reasons=reasons, notes=notes)
    return Answer(shown, meta)


def handle(args) -> Answer:
    if args.limit < 1:
        raise Fail(2, "--limit must be 1 or more")
    if args.asset is not None and not plain(args.asset):
        raise Fail(2, "give words from the asset name")
    chosen = businesses(args.business)
    if args.year not in ("latest", "all") and not re.fullmatch(r"20\d\d", args.year):
        raise Fail(2, f"invalid year {args.year!r}: give a disclosure year such as 2026, latest or all")
    if args.command == "renewals":
        by_asset = args.by == "asset" or bool(args.asset)
        if by_asset and args.price == "nominal":
            raise Fail(2, "the asset breakdown is published in constant prices only: leave out --price nominal")
        rows, meta, problems = load(chosen, "11a")
        records, skipped, undated = renewals(pick_year(rows, args.year), by_asset, args.price or "nominal")
        notes = []
        if undated:
            text = f"The file gives no period for these forecasts, so they are left out: {', '.join(undated)}."
            if not records:
                raise Fail(6, text + " Transmission forecasts are dated from the 2025 disclosure on.")
            problems.append(text)
        if records:
            meta["latest_data"] = "plans disclosed for " + "; ".join(f"{y} ({b})" for b, y in sorted({(r["business"], r["disclosure_year"]) for r in records}))
        notes += ["Forecast spending on asset replacement and renewal in $000, from each network's asset management plan. The first year is the year of the plan itself.",
                  "Year ends differ: GasNet and Vector 30 June, Powerco and First Gas 30 September.",
                  "Nominal forecasts include expected inflation. Constant price forecasts do not. A plan is not a commitment and spending is not a work schedule."]
        return finish(records, skipped, problems, args, meta, notes)
    if args.command == "spending":
        rows, meta, problems = load(chosen, "6a")
        records, skipped = spending(pick_year(rows, args.year), args.by == "asset" or bool(args.asset))
        ends = [r["period_ending"] for r in records if r["period_ending"]]
        if records:
            meta["latest_data"] = max(ends) if ends else f"disclosure year {max(r['disclosure_year'] for r in records)}"
        return finish(records, skipped, problems, args, meta, [
            "Actual spending on asset replacement and renewal in $000 for the network's disclosure year.",
            "A null period means the file gives only the disclosure year (transmission before 2025)."])
    rows, meta, problems = load(chosen, "12a")
    records, skipped = condition(pick_year(rows, args.year))
    if args.needs_work:
        records = [r for r in records if (r["grade_1"] or 0) > 0 or (r["grade_2"] or 0) > 0 or (r["forecast_replacement_next_5_years"] or 0) > 0]
    if records:
        meta["latest_data"] = max((r["period_ending"] or str(r["disclosure_year"]) for r in records))
    return finish(records, skipped, problems, args, meta, [
        "Grades are shares of the asset class, 0 to 1. Grade 1: end of serviceable life. Grade 2: material deterioration, intervention likely within 3 years. "
        "Grade 3: normal deterioration. Grade 4: good or as new. Data accuracy runs from 1 (poor) to 4 (good).",
        "forecast_replacement_next_5_years is as published and networks fill it in differently. replacement_scale is percent where the same disclosure "
        "has values above 1, so 5 means 5%; otherwise it is a proportion, so 0.05 means 5%. Do not compare networks on it without checking.",
        "null means the network left the cell blank or wrote NA. graded is false where every grade is blank or 0: it has none of that asset or did not grade it. These are the networks' own reports, not a safety assessment."])


def money(value: float | None) -> str:
    return "not given" if value is None else f"{value:,.1f}"


def share(value: float | None) -> str:
    return "-" if value is None else f"{value:.3g}"


def show(answer: Answer):
    for s in answer.meta["sources"]:
        yield f"{s['file']} file {s['version']}, released {s['released'] or 'date not found'}"
    for r in answer.results:
        where = f"{r['business']}{' / ' + r['sub_network'] if r['sub_network'] else ''}, {r['disclosure_year']} disclosure"
        name = " / ".join(x for x in (r.get("asset_group"), r.get("line")) if x)
        if "years" in r:
            yield f"{where}: {name}, {r['price_basis']} prices, $000"
            yield "  " + "; ".join(f"to {y['period_ending']}: {money(y['forecast'])}" for y in r["years"])
        elif "actual" in r:
            yield f"{where}: {name}, year to {r['period_ending'] or 'date not given'}: {money(r['actual'])} ($000)"
        else:
            if not r["graded"]:
                yield f"{where}: {r['asset_category']} / {r['asset_class']}: no grades reported; replace in 5 years {share(r['forecast_replacement_next_5_years'])} ({r['replacement_scale']})"
                continue
            yield (f"{where}: {r['asset_category']} / {r['asset_class']}: grade 1 {share(r['grade_1'])}, 2 {share(r['grade_2'])}, 3 {share(r['grade_3'])}, "
                   f"4 {share(r['grade_4'])}, unknown {share(r['grade_unknown'])}; replace in 5 years {share(r['forecast_replacement_next_5_years'])} "
                   f"({r['replacement_scale']}); accuracy {share(r['data_accuracy_1_to_4'])}")
    yield f"{answer.meta['returned']} of {answer.meta['matched']} records"


def build() -> Parser:
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    plans = sub.add_parser("renewals", help="planned replacement and renewal spending by year")
    actual = sub.add_parser("spending", help="actual replacement and renewal spending")
    state = sub.add_parser("condition", help="reported condition grades by asset class")
    for command in (plans, actual, state):
        command.add_argument("--business", help=f"one of {', '.join(BUSINESSES)} (default: all five)")
        command.add_argument("--year", default="latest", help="disclosure year, latest (default) or all")
        command.add_argument("--asset", help="words in the asset name, such as pipe, station or valve")
        command.add_argument("--limit", type=int, default=200, help="most records to return (default 200)")
        command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    for command in (plans, actual):
        command.add_argument("--by", choices=("total", "asset"), default="total", help="network total (default) or by asset type")
    plans.add_argument("--price", choices=("nominal", "constant"), help="nominal (default) includes expected inflation")
    state.add_argument("--needs-work", action="store_true", help="only classes with grade 1, grade 2 or planned replacement above zero")
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(build(), handle, show, SOURCE, argv)


if __name__ == "__main__":
    sys.exit(main())
