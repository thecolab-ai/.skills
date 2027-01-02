#!/usr/bin/env python3
"""Research and development spending, businesses and staff in New Zealand, from the yearly Stats NZ survey."""
from __future__ import annotations

import argparse
import re
import sys
from typing import Any

from statsnz import (
    RELEASES_URL, ArgumentParser, SourceError, choose, decode, editions, fold, load_file, load_page, meta_for, number, positive, read_csv, result_envelope,
    run,
)

COLLECTION = 108
LIST_URL = f"{RELEASES_URL}?dateFiltersID={COLLECTION}"
COLUMNS = ("Variable", "Breakdown", "Breakdown_category", "Year", "RD_Value", "Status", "Unit", "Footnotes", "Relative_Sampling_Error")
SHORT = {"spending": "01", "wages": "02", "businesses": "05", "staff": "25", "headcount": "21"}
BREAKDOWNS = {"industry": "Published_Industry", "anzsic": "ANZSIC_1_Digit", "group": "Industry", "size": "Size", "sector": "Sector", "total": "Total"}
SHARES = {"business": "92", "government": "93", "higher-education": "94", "total": "95"}
MARKERS = {"...": "not collected", "..": "not applicable or no data", "C": "confidential", "S": "suppressed for quality reasons"}


def split(variable: str) -> tuple[str, str]:
    """'_09a_Source_of_Funds:_Overseas' -> ('09a', 'Source of Funds: Overseas')."""
    found = re.fullmatch(r"_?(\d+[a-z]*)_(.+)", variable)
    if not found:
        return "", variable
    return found[1], re.sub(r":(?=\S)", ": ", re.sub(r"\bRDD?\b", "R&D", found[2].replace("_", " ")))


def label(category: str) -> str:
    return re.sub(r"^(\d\d|[A-Z])_", "", category).replace("_", " ")


def load() -> tuple[list[dict[str, str]], dict[str, str], dict[str, Any]]:
    """Every CSV row, the numbered footnotes, and what meta_for needs."""
    page = load_page(editions(COLLECTION, r"Research and development survey: 20\d\d")[0].url)
    _, url = page.document(r"\.csv", r"notes")
    _, notes_url = page.document(r"notes\.csv")
    item = load_file(url)
    skipped: list[str] = []
    rows = read_csv(decode(item, url), url, COLUMNS, skipped)
    valid = []
    for row in rows:
        if re.fullmatch(r"20\d\d", row["Year"]):
            valid.append(row)
        else:
            skipped.append(f"{row['Variable']}, {row['Breakdown_category']}: invalid year {row['Year']!r}")
    rows = valid
    if len(rows) < 100 or not any(split(r["Variable"])[0] == "01" for r in rows):
        raise SourceError(6, "the R&D file no longer has total spending as measure 01", url)
    footnotes = {m[1]: re.sub(r"\s+", " ", m[2].strip().strip('"')) for m in re.finditer(r"(?m)^(\d+),(.+?)\r?$", decode(load_file(notes_url), notes_url))}
    survey = max(int(r["Year"]) for r in rows if r["Year"].isdigit())
    return rows, footnotes, {"url": url, "retrieved_at": item.retrieved_at, "latest_data": str(survey), "page": page, "skipped": skipped}


def measure(wanted: str, rows: list[dict[str, str]], url: str) -> str:
    """The one variable a code, short name or words stand for."""
    known = {v: split(v) for v in dict.fromkeys(r["Variable"] for r in rows) if split(v)[0] not in SHARES.values()}
    code = SHORT.get(wanted.lower(), wanted.lower())
    for variable, (own, _) in known.items():
        if own == code or own == code.zfill(2):
            return variable
    names = choose(wanted, [name for _, name in known.values()], "measure", url)
    if len(names) > 1:
        shown = "; ".join(f"{own} {name}" for own, name in known.values() if name in names[:8])
        raise SourceError(2, f"{wanted!r} fits {len(names)} measures. Use a code: {shown}", url)
    return next(v for v, (_, name) in known.items() if name == names[0])


def years_wanted(args: argparse.Namespace, rows: list[dict[str, str]], url: str) -> set[int]:
    years = sorted({int(r["Year"]) for r in rows if r["Year"].isdigit()})
    if args.year:
        if args.year not in years:
            raise SourceError(2, f"no figures for {args.year}. Published: {', '.join(map(str, years))}", url)
        return {args.year}
    if args.since:
        kept = {y for y in years if y >= args.since}
        if not kept or args.since < years[0]:
            raise SourceError(2, f"figures run from {years[0]} to {years[-1]}", url)
        return kept
    return set(years[-5:])


def answer(rows: list[dict[str, str]], name_key: str, footnotes: dict[str, str], about: dict[str, Any], **extra: Any) -> dict[str, Any]:
    out, skipped, used = [], about["skipped"], set()
    for r in rows:
        value, raw, error = number(r["RD_Value"]), r["RD_Value"], number(r["Relative_Sampling_Error"])
        if value is None and raw not in MARKERS:
            skipped.append(f"{label(r['Breakdown_category'])}, {r['Year']}: {raw or 'blank'}")
            continue
        used |= set(re.findall(r"\d+", r["Footnotes"]))
        row = {name_key: label(r["Breakdown_category"]), "year": int(r["Year"]), "value": value}
        if value is None:
            row |= {"marker": raw, "marker_meaning": MARKERS[raw]}
        out.append(row | {"relative_sampling_error_percent": error, "revised": "R" in r["Status"], "provisional": "P" in r["Status"]})
    skipped.extend(f"missing footnote {n}" for n in sorted(used - footnotes.keys(), key=int))
    warnings = []
    missing = sorted({r["year"] for r in out if r.get("marker") == "..."})
    if missing and not any(r["value"] is not None for r in out):
        warnings.append("None of these figures were collected. Odd years survey the business sector only, and questions asked only of businesses "
                        "have figures under --by sector, not --by total.")
    elif missing:
        warnings.append(f"Some or all of these figures were not collected in {', '.join(map(str, missing))}. Odd years survey the business sector only.")
    return result_envelope(out, meta_for(
        about["url"], about["retrieved_at"], about["latest_data"], page=about["page"], skipped=skipped, complete=True, warnings=warnings + extra.pop("warnings", []),
        footnotes={n: footnotes[n] for n in sorted(used, key=int) if n in footnotes}, **extra))


def figures(args: argparse.Namespace) -> dict[str, Any]:
    rows, footnotes, about = load()
    variable = measure(args.measure, rows, about["url"])
    rows = [r for r in rows if r["Variable"] == variable and r["Breakdown"] == BREAKDOWNS[args.by]]
    if not rows:
        raise SourceError(6, f"the R&D file has no {args.by} breakdown for this measure", about["url"])
    if args.name:
        names = choose(args.name, [label(r["Breakdown_category"]) for r in rows], args.by, about["url"])
        rows = [r for r in rows if label(r["Breakdown_category"]) in names]
    years = years_wanted(args, rows, about["url"])
    units = sorted({r["Unit"] for r in rows})
    code, name = split(variable)
    return answer([r for r in rows if int(r["Year"]) in years], args.by, footnotes, about, measure=name, measure_code=code, unit=", ".join(units),
                  warnings=["2016 is not directly comparable: the survey design has been the same since 2018."] if 2016 in years else [],
                  notes=["Not adjusted for inflation. Excludes GST."] if any("Dollar" in u for u in units) else [])


def gdp_share(args: argparse.Namespace) -> dict[str, Any]:
    rows, footnotes, about = load()
    rows = [r for r in rows if split(r["Variable"])[0] == SHARES[args.sector] and r["Breakdown"] == "Country"]
    if not rows or any("GDP" not in r["Variable"] for r in rows):
        raise SourceError(6, "the R&D file no longer has shares of GDP by country", about["url"])
    if args.name:
        names = choose(args.name, [r["Breakdown_category"] for r in rows], "country", about["url"])
        rows = [r for r in rows if r["Breakdown_category"] in names]
    years = years_wanted(args, rows, about["url"])
    named = [r["Breakdown_category"] for r in rows]
    rows = [r for r in rows if int(r["Year"]) in years]
    absent = sorted(set(named) - {r["Breakdown_category"] for r in rows})
    return answer(rows, "country", footnotes, about, measure=split(rows[0]["Variable"])[1], unit="percent of GDP", no_figure_for=absent or None,
                  notes=["Other countries' figures are from the OECD and can be for the financial year ended a year earlier."])


def measures(args: argparse.Namespace) -> dict[str, Any]:
    rows, _, about = load()
    units: dict[str, str] = {}
    for r in rows:
        units.setdefault(r["Variable"], r["Unit"])
    out = [{"code": split(v)[0], "measure": split(v)[1], "unit": unit, "short_name": next((s for s, c in SHORT.items() if c == split(v)[0]), None)}
           for v, unit in units.items() if split(v)[0] not in SHARES.values()]
    if args.match:
        words = fold(args.match).split()
        if not words:
            raise SourceError(2, "supply a word to look for", about["url"])
        out = [m for m in out if all(re.search(rf"(?:^| ){re.escape(w)}", fold(m["measure"])) for w in words)]
    return result_envelope(out, meta_for(about["url"], about["retrieved_at"], about["latest_data"], page=about["page"], skipped=about["skipped"], complete=True))


def show(args: argparse.Namespace, payload: dict[str, Any]):
    meta = payload["meta"]
    if args.command == "measures":
        for m in payload["results"]:
            yield f"{m['code']}  {m['measure']} ({m['unit']})" + (f" [{m['short_name']}]" if m["short_name"] else "")
        return
    yield f"{meta['measure']} ({meta['unit']})"
    for r in payload["results"]:
        name = r.get("country") or r.get(getattr(args, "by", ""))
        said = f"{r['value']:,}" if r["value"] is not None else r["marker_meaning"]
        error = r["relative_sampling_error_percent"]
        yield f"{name}, {r['year']}: {said}" + (f" (sampling error {error}%)" if error else "") + (" revised" if r["revised"] else "")
    if meta.get("no_figure_for"):
        yield f"No figure for these years: {', '.join(meta['no_figure_for'])}"
    for n, text in meta["footnotes"].items():
        yield f"Footnote {n}: {text}"


def build() -> argparse.ArgumentParser:
    parser = ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    main_ = sub.add_parser("figures", help="one measure by industry, size, sector or in total")
    main_.add_argument("--measure", required=True, help=f"{', '.join(SHORT)}, or a code or words from the measures command")
    main_.add_argument("--by", choices=list(BREAKDOWNS), required=True)
    main_.add_argument("--name", help="words from the industry, size or sector")
    main_.set_defaults(run=figures)
    share = sub.add_parser("gdp-share", help="R&D spending as a percentage of GDP, by country")
    share.add_argument("--sector", choices=list(SHARES), default="total")
    share.add_argument("--name", help="words from the country, or OECD")
    share.set_defaults(run=gdp_share)
    for command in (main_, share):
        when = command.add_mutually_exclusive_group()
        when.add_argument("--year", type=positive)
        when.add_argument("--from", dest="since", type=positive, metavar="YEAR", help="this year onwards")
    names = sub.add_parser("measures", help="list the measures and their codes")
    names.add_argument("--match", help="words from the measure's name")
    names.set_defaults(run=measures)
    for command in (main_, share, names):
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(sys.argv[1:] if argv is None else argv, build, LIST_URL, show)


if __name__ == "__main__":
    raise SystemExit(main())
