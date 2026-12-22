#!/usr/bin/env python3
"""Look up staff numbers, contractor spend and pay at New Zealand government agencies."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from urllib.parse import urljoin

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))

import nzfetch  # noqa: E402
import workforce  # noqa: E402
from provenance import error_envelope, provenance, result_envelope  # noqa: E402

HOSTS = {"www.publicservice.govt.nz"}
SIZE_PAGE = "https://www.publicservice.govt.nz/data/workforce-data/public-sector-composition/workforce-size"
DRILL_PAGE = "https://www.publicservice.govt.nz/data/workforce-data/data-drilldown"
PUBLISHER = "Public Service Commission Te Kawa Mataaho"
LICENCE = "CC BY 4.0"
MACRONS = "The source file has '?' where some macron letters were lost."
SPEND_NOTE = ("Each figure is the total since 1 July, not the quarter alone: a 30 September figure covers 3 months and a 30 June "
              "figure covers 12. Compare only periods of the same length.")
TOTAL_NOTE = ("The source's 'Total all Agencies' and 'Total Baseline Agencies' rows leave out Public Service departments.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def build_parser() -> argparse.ArgumentParser:
    root = Parser(description=__doc__)
    commands = root.add_subparsers(dest="command", required=True, parser_class=Parser)
    command = commands.add_parser("headcount", help="full-time equivalent staff at the latest quarter, and the change since")
    command.add_argument("agency", nargs="?", help="agency name or initials (default: the totals)")
    command.add_argument("--all", action="store_true", help="every agency")
    command.add_argument("--history", action="store_true", help="each 30 June since 2000 (departments only)")
    command = commands.add_parser("contractors", help="spending on contractors and consultants")
    command.add_argument("agency", nargs="?", help="agency name or initials (default: every agency, latest period)")
    command.add_argument("--from", dest="start", type=int, metavar="YEAR", help="first year to show, 2018 on")
    command = commands.add_parser("pay", help="average salary, gender pay gap and staff turnover by department")
    command.add_argument("agency", nargs="?", help="department name or initials (default: every department)")
    command.add_argument("--year", type=int, help="June year (default latest)")
    command.add_argument("--all-years", action="store_true", help="every year published")
    command = commands.add_parser("occupations", help="average salary and staff numbers by occupation group")
    command.add_argument("--year", type=int, help="June year (default latest)")
    for command in commands.choices.values():
        command.add_argument("--json", action="store_true")
    return root


def links(page_url: str) -> dict[str, str]:
    page = nzfetch.fetch_text(page_url, timeout=20, allowed_hosts=HOSTS)
    return {url.rsplit("/", 1)[-1]: urljoin(page_url, url) for url in re.findall(r'href="([^"]+\.csv)"', page)}


def fetch(page_url: str, *names: str) -> list[tuple[str, bytes]]:
    """Download files by name through the page that lists them, because the folder changes every quarter."""
    found = links(page_url)
    missing = [name for name in names if name not in found]
    if missing:
        raise ValueError(f"the page no longer links {', '.join(missing)}")
    return [(found[name], nzfetch.fetch_bytes(found[name], timeout=30, allowed_hosts=HOSTS)[0]) for name in names]


def meta_for(url: str, page: str, latest: str, **extra) -> dict:
    return {**provenance(url, PUBLISHER, licence=LICENCE, latest_data=latest), "source_page": page, **extra}


def choose(rows: list[dict], query: str, field: str = "agency") -> list[dict]:
    found = [row for row in rows if workforce.matches(query, row[field], row.get("acronym", ""))]
    if not found:
        names = sorted({row[field] for row in rows}, key=str.casefold)
        raise InputError(f"no agency matches {query!r} in this file. It lists: {'; '.join(names)}")
    return found


def headcount(args) -> tuple[list[dict], dict]:
    if args.all and args.agency:
        raise InputError("give an agency or --all, not both")
    if args.history:
        if args.all:
            raise InputError("--history needs one agency, not --all")
        (url, body), = fetch(SIZE_PAGE, "Five-year-trend.csv")
        rows = choose(workforce.history(body), args.agency or "Public Service")
        if not args.agency:
            rows = [row for row in rows if row["agency"] == "Public Service"]
        return rows, meta_for(url, SIZE_PAGE, max(row["date"] for row in rows), unit="full-time equivalent staff",
                              note="Departments only. Mergers and name changes break some series.")
    (dept_url, dept), (crown_url, crown) = fetch(SIZE_PAGE, "Departmental-FTE-changes.csv", "Crown-entity-FTE-changes.csv")
    departments, dates = workforce.headcount(dept, "Agency")
    others, other_dates = workforce.headcount(crown, "Org Name")
    rows = [{"group": "Public Service department", **r, "source_url": dept_url} for r in departments]
    rows += [{"group": "Crown entity or other agency", **r, "source_url": crown_url} for r in others]
    if args.agency:
        rows = choose(rows, args.agency)
    elif not args.all:
        rows = [row for row in rows if row["agency"].upper().startswith("TOTAL")]
    note = "Changes since June can be seasonal. " + MACRONS
    if dates != other_dates:
        note = f"The two files have different dates: departments {dates[0]}, others {other_dates[0]}. " + note
    return rows, meta_for(dept_url, SIZE_PAGE, dates[0], other_sources=[crown_url], unit="full-time equivalent staff", note=note)


def contractors(args) -> tuple[list[dict], dict]:
    (url, body), = fetch(SIZE_PAGE, "CC-agency-quarterly.csv")
    rows = workforce.contractors(body)
    latest = rows[-1]["period_end"]
    if args.agency:
        rows = choose(rows, args.agency)
        if args.start is None and len({row["agency"] for row in rows}) > 5:
            rows = [row for row in rows if row["period_end"] == latest]
    elif args.start is None:
        rows = [row for row in rows if row["period_end"] == latest]
    if args.start is not None:
        rows = [row for row in rows if int(row["period_end"][:4]) >= args.start]
        if not rows:
            raise InputError(f"no figures from {args.start}; the file runs from 2018 to {latest}")
    gaps = {}
    if args.start is not None:
        for row in rows:
            gaps[row["agency"]] = min(row["period_end"], gaps.get(row["agency"], "9"))
        gaps = {agency: first for agency, first in gaps.items() if int(first[:4]) > args.start}
    totals = [row for row in rows if row["group"] == workforce.TOTAL_GROUPS]
    rows = [row for row in rows if row["group"] != workforce.TOTAL_GROUPS] + totals
    return rows, meta_for(url, SIZE_PAGE, latest, unit="NZD", note=" ".join(
        [*([f"The file has no {args.start} figures for {len(gaps)} of these; the first are: "
            + ", ".join(f"{agency} {first}" for agency, first in list(gaps.items())[:5]) + "."] if gaps else []), SPEND_NOTE, *([TOTAL_NOTE] if totals else []), MACRONS]))


def pay(args, kind: str) -> tuple[list[dict], dict]:
    (url, body), = fetch(DRILL_PAGE, "Data-Drilldown.csv" if kind == "agency" else "Data-Drilldown-Occupation.csv")
    rows = workforce.pay(body, kind)
    years = sorted({row["as_at"][:4] for row in rows})
    if args.year and str(args.year) not in years:
        raise InputError(f"no figures for {args.year}; the file covers {years[0]} to {years[-1]}")
    if getattr(args, "agency", None):
        rows = choose(rows, args.agency)
    if getattr(args, "all_years", False):
        if args.year:
            raise InputError("use --year or --all-years, not both")
    else:
        rows = [row for row in rows if row["as_at"][:4] == str(args.year or years[-1])]
        if not rows:
            raise InputError(f"{args.agency!r} has no figures for {args.year or years[-1]}; try --all-years")
    note = ("Average (mean) salaries at 30 June, for employees only. An empty value was withheld for privacy or is zero; the source does "
            "not say which. A positive gender pay gap means women's average pay is lower than men's.")
    if kind == "occupation":
        note += " Occupation groups were redefined in 2026, so compare with earlier years carefully."
    return rows, meta_for(url, DRILL_PAGE, f"{years[-1]}-06-30", note=note)


def show(rows: list[dict], meta: dict) -> None:
    for row in rows:
        title = row.get("agency") or row.get("occupation")
        parts = []
        for key, value in row.items():
            if key in {"agency", "occupation", "acronym", "source_url", "period_start"}:
                continue
            if key == "fte" and isinstance(value, dict):
                value = "; ".join(f"{day}: {'not published' if v is None else format(v, ',')}" for day, v in value.items())
            elif key == "changes":
                value = "; ".join(f"{c['from']} to {c['to']}: {c['fte']:+,} ({'n/a' if c['percent'] is None else format(c['percent'], '+')}%)" for c in value)
            elif value is None:
                value = "not published"
            elif isinstance(value, (int, float)) and key != "months":
                value = format(value, ",")
            parts.append(f"{key.replace('_', ' ')}: {value}")
        print(f"{title}\n  " + "\n  ".join(parts))
    print(f"\n{len(rows)} rows. Unit: {meta.get('unit', 'as named')}. {meta['note']}")
    print(f"Source: {PUBLISHER}, {meta['source_page']}; data to {meta['latest_data']}; retrieved {meta['retrieved_at']}")


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    retry_after = None
    try:
        args = build_parser().parse_args(argv)
        rows, meta = {"headcount": headcount, "contractors": contractors, "pay": lambda a: pay(a, "agency"),
                      "occupations": lambda a: pay(a, "occupation")}[args.command](args)
        meta["returned"] = len(rows)
        if args.json:
            print(json.dumps(result_envelope(rows, meta), indent=2, ensure_ascii=False))
        else:
            show(rows, meta)
        return 0
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.RateLimited as exc:
        code, message, retry_after = 4, f"network error: rate limited: {exc}", exc.retry_after
    except nzfetch.Blocked as exc:
        code, message = 4, f"network error: blocked: {exc}"
    except nzfetch.FetchError as exc:
        code, message = 5, f"network error: {exc}"
    except ValueError as exc:
        code, message = 6, f"source schema changed: {exc}"
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(SIZE_PAGE, PUBLISHER, licence=LICENCE), retry_after=retry_after),
                         indent=2, ensure_ascii=False))
    else:
        print(f"nz-public-service-workforce: {message}", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
