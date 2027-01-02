#!/usr/bin/env python3
"""New Zealand's quarterly exports and imports of services, by service and partner country, from Stats NZ."""
from __future__ import annotations

import argparse
import csv
import io
import re
import sys
import zipfile
import zlib
from calendar import monthrange
from collections import Counter
from typing import Any

from statsnz import (
    RELEASES_URL, ArgumentParser, Page, SourceError, choose, clean, cut, editions, fold, load_file, load_page, meta_for, number, positive, read_csv,
    result_envelope, run,
)

COLLECTION = 3528
LIST_URL = f"{RELEASES_URL}?dateFiltersID={COLLECTION}"
TITLE = r"International trade: (March|June|September|December) 20\d\d quarter"
COLUMNS = ["time_ref", "account", "code", "country_code", "product_type", "value", "status"]
FLAGS = {"F": "final", "R": "revised", "C": "confidential"}
TOTAL_SERVICE, TOTAL_COUNTRY = "A12", "TOT"
ALIASES = {"uk": "GB", "britain": "GB", "usa": "US", "america": "US", "uae": "AE"}
NOTES = ["NZ dollars for one quarter, not adjusted for season or inflation. Services overlap: do not add a service to its parent."]


class Archive:
    """The release's ZIP download, with its two code lists read."""

    def __init__(self) -> None:
        self.page: Page = load_page(editions(COLLECTION, TITLE)[0].url)
        _, self.url = self.page.document(r"\.zip")
        item = load_file(self.url)
        self.retrieved_at = item.retrieved_at
        self.skipped: list[str] = []
        try:
            self.zip = zipfile.ZipFile(io.BytesIO(item.body))
        except zipfile.BadZipFile as exc:
            raise SourceError(6, f"Stats NZ download is not a readable ZIP file: {exc}", self.url) from exc
        raw = {r["code"]: r["service_label"] for r in self.codes("services_classification.csv", ["code", "service_label"])}
        repeats = Counter(raw.values())
        self.parents = {c: max((p for p in raw if p != c and c.startswith(p)), key=len, default=None) for c in raw}
        self.services = {c: f"{raw[self.parents[c]]}: {n}" if repeats[n] > 1 and self.parents[c] else n for c, n in raw.items()}
        self.countries = {r["country_code"]: r["country_label"] for r in self.codes("country_classification.csv", ["country_code", "country_label"])
                          if len(r["country_code"]) == 2 or r["country_code"] == TOTAL_COUNTRY}
        if TOTAL_SERVICE not in self.services or TOTAL_COUNTRY not in self.countries or len(self.services) < 40 or len(self.countries) < 100:
            raise SourceError(6, "the code lists in the Stats NZ download have changed", self.url)

    def open(self, name: str):
        if name not in self.zip.namelist():
            raise SourceError(6, f"the Stats NZ download no longer has {name}; its layout has changed", self.url)
        return self.zip.open(name)

    def codes(self, name: str, need: list[str]) -> list[dict[str, str]]:
        try:
            with self.open(name) as handle:
                body = handle.read()
        except (zipfile.BadZipFile, zlib.error, EOFError) as exc:
            raise SourceError(6, f"Stats NZ classification file is damaged: {exc}", self.url) from exc
        try:
            text = body.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = body.decode("cp1252", "replace")
        return read_csv(text, self.url, need, self.skipped)

    def rows(self):
        """Services rows as lists, streamed. The ZIP checksum at the end proves the file is whole."""
        try:
            with self.open("output_csv_full.csv") as handle:
                head = [clean(c) for c in next(csv.reader([handle.readline().decode("utf-8-sig")]), [])]
                if head != COLUMNS:
                    raise SourceError(6, "columns of the Stats NZ trade file have changed", self.url)
                for line in handle:
                    if b"Services" in line:
                        row = next(csv.reader([line.decode("utf-8", "replace").strip()]))
                        if len(row) == 7 and row[4] == "Services":
                            yield row
                        else:
                            self.skipped.append(" ".join(row)[:80])
        except (zipfile.BadZipFile, zlib.error, EOFError) as exc:
            raise SourceError(6, f"Stats NZ trade file is damaged: {exc}", self.url) from exc


def pick(wanted: list[str], known: dict[str, str], what: str, total: str, url: str) -> list[str]:
    """Codes for each asked name. An exact code wins, then an exact name, then names holding all the words."""
    out: list[str] = []
    for text in wanted:
        if fold(text) == "all":
            out += [c for c in known if c != total]
        elif fold(text) == "total":
            out.append(total)
        elif text.upper() in known:
            out.append(text.upper())
        elif what == "country" and fold(text) in ALIASES:
            out.append(ALIASES[fold(text)])
        else:
            names = choose(text, known.values(), what, url)
            out += [c for c, n in known.items() if n in names]
    return list(dict.fromkeys(out))


def quarter(text: str) -> str:
    found = re.fullmatch(r"(20\d\d)-?Q([1-4])", text.strip(), re.I)
    if found:
        return f"{found[1]}{int(found[2]) * 3:02d}"
    found = re.fullmatch(r"(20\d\d)-?(03|06|09|12)", text.strip())
    if found:
        return found[1] + found[2]
    raise argparse.ArgumentTypeError("use a quarter such as 2026Q3 or its last month, 2026-09")


def ended(ref: str) -> str:
    year, month = int(ref[:4]), int(ref[4:])
    return f"{year}-{month:02d}-{monthrange(year, month)[1]}"


def name_of(ref: str) -> str:
    return f"{ref[:4]}Q{int(ref[4:]) // 3}"


def trade(args: argparse.Namespace) -> dict[str, Any]:
    if args.quarter and args.quarters:
        raise SourceError(2, "use --quarter or --quarters, not both", LIST_URL)
    data = Archive()
    services = pick(args.service, data.services, "service", TOTAL_SERVICE, data.url)
    countries = pick(args.country, data.countries, "country", TOTAL_COUNTRY, data.url)
    flows = ["Exports", "Imports"] if args.flow == "both" else [args.flow.capitalize()]
    want_services, want_countries = set(services), set(countries)
    periods: set[str] = set()
    kept: list[list[str]] = []
    for row in data.rows():
        if not re.fullmatch(r"20\d\d(03|06|09|12)", row[0]) or row[1] not in ("Exports", "Imports"):
            data.skipped.append(" ".join(row)[:80])
            continue
        periods.add(row[0])
        if row[2] in want_services and row[3] in want_countries and row[1] in flows:
            kept.append(row)
    if len(periods) < 4:
        raise SourceError(6, "the Stats NZ trade file holds too few quarters of services; it has changed", data.url)
    listed = sorted(periods, reverse=True)
    if args.quarter and args.quarter not in periods:
        raise SourceError(2, f"no services data for that quarter. Published: {name_of(listed[-1])} to {name_of(listed[0])}", data.url)
    if (args.quarters or 1) > len(listed):
        raise SourceError(2, f"--quarters can be at most {len(listed)}", data.url)
    chosen = [args.quarter] if args.quarter else listed[:args.quarters or 1]
    out, seen = [], set()
    for ref, flow, code, country, _, raw, flag in kept:
        if ref not in chosen:
            continue
        value = number(raw)
        if flag not in FLAGS or (value is None) != (flag == "C") or (ref, flow, code, country) in seen:
            data.skipped.append(f"{ref} {flow} {code} {country} {raw!r} {flag}")
            continue
        seen.add((ref, flow, code, country))
        out.append({"quarter": name_of(ref), "quarter_ended": ended(ref), "flow": flow.lower(), "service": data.services[code], "service_code": code,
                    "parent": data.parents[code], "country": data.countries[country], "country_code": country,
                    "value_nzd": value, "flag": FLAGS[flag]})
    out.sort(key=lambda r: (-int(r["quarter"][:4]), -int(r["quarter"][5]), r["flow"], r["value_nzd"] is None, -(r["value_nzd"] or 0), r["service_code"]))
    hidden = sum(r["value_nzd"] is None for r in out)
    warnings, absent = [], None
    if hidden:
        warnings.append(f"{hidden} of {len(out)} matching rows are confidential. Their values exist but are withheld, and they are not zero.")
    if not data.skipped and len(services) * len(countries) <= 60:
        have = {(r["service_code"], r["country_code"], r["flow"], r["quarter"]) for r in out}
        absent = [{"service": data.services[s], "country": data.countries[c], "flow": f.lower(), "quarter": name_of(q)}
                  for q in chosen for f in flows for s in services for c in countries if (s, c, f.lower(), name_of(q)) not in have]
        if absent:
            warnings.append(f"{len(absent)} asked-for combinations have no row in the file and are listed in no_rows_for. That does not show the trade was zero.")
    shown, counts = cut(out, args.limit)
    return result_envelope(shown, meta_for(
        data.url, data.retrieved_at, ended(listed[0]), page=data.page, skipped=data.skipped, **counts, currency="NZD", confidential_rows=hidden,
        no_rows_for=absent or None, quarters=[name_of(c) for c in chosen], warnings=warnings, notes=NOTES))


def lookup(args: argparse.Namespace) -> dict[str, Any]:
    data = Archive()
    known = data.services if args.command == "services" else data.countries
    names = set(choose(args.match, known.values(), args.command, data.url)) if args.match else set(known.values())
    rows = [{"code": c, "name": n, **({"parent": data.parents[c]} if args.command == "services" else {})} for c, n in known.items() if n in names]
    return result_envelope(rows, meta_for(data.url, data.retrieved_at, data.page.title.split(": ")[-1], page=data.page, skipped=data.skipped, complete=True))


def show(args: argparse.Namespace, payload: dict[str, Any]):
    for r in payload["results"]:
        if args.command == "trade":
            value = "confidential (withheld, not zero)" if r["value_nzd"] is None else f"NZ${r['value_nzd']:,.0f}" + (" (revised)" if r["flag"] == "revised" else "")
            yield f"{r['quarter']} {r['flow']}, {r['service']} [{r['service_code']}], {r['country']}: {value}"
        else:
            yield f"{r['code']} {r['name']}" + (f" (part of {r['parent']})" if r.get("parent") else "")
    for gap in payload["meta"].get("no_rows_for", [])[:10]:
        yield f"No row: {gap['quarter']} {gap['flow']}, {gap['service']}, {gap['country']}"


def build() -> argparse.ArgumentParser:
    parser = ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    main_command = sub.add_parser("trade", help="value by service, country, flow and quarter")
    main_command.add_argument("--service", action="append", required=True, help="name, code, total or all; repeatable")
    main_command.add_argument("--country", action="append", required=True, help="name, code, total or all; repeatable")
    main_command.add_argument("--flow", choices=["exports", "imports", "both"], default="both")
    main_command.add_argument("--quarter", type=quarter, help="such as 2026Q3")
    main_command.add_argument("--quarters", type=positive, help="the last N quarters (default 1)")
    main_command.add_argument("--limit", type=positive, default=50, help="most rows to return (default 50)")
    main_command.set_defaults(run=trade)
    commands = [main_command]
    for name in ("services", "countries"):
        command = sub.add_parser(name, help=f"codes and names of {name}")
        command.add_argument("--match", help="words in the name")
        command.set_defaults(run=lookup)
        commands.append(command)
    for command in commands:
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(sys.argv[1:] if argv is None else argv, build, LIST_URL, show)


if __name__ == "__main__":
    raise SystemExit(main())
