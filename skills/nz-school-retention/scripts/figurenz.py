#!/usr/bin/env python3
"""Find the current edition of a Figure.NZ table and answer questions from its CSV or workbook.

Figure.NZ gives each yearly edition a new address, so a fixed address goes stale without an error.
Its own table search lists the current edition, with the release date and the provider's notes.
"""
from __future__ import annotations

import argparse
import calendar
import json
import re
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Callable
from urllib.parse import urlencode

import tablekit as kit
from tablekit import InputError, SourceChanged

HOST = "figure.nz"
SITE = "https://figure.nz"
GAP = 5  # robots.txt: Crawl-Delay: 5
SLOW_DOWN = 20  # its CSV export answers 503 when asked again within a few seconds
SLUG = re.compile(r"[A-Za-z0-9]{10,24}")
LICENCE = ("CC BY 4.0 (creativecommons.org/licenses/by/4.0). Credit {owner} and Figure.NZ. "
           "Site terms: https://figure.nz/get-involved/our-terms")


@dataclass
class Dim:
    """One thing to filter by. `default` is the published total used when the question does not name a value."""

    field: str
    column: str
    code: str | None = None
    default: str | None = None
    aliases: dict[str, str] = field(default_factory=dict)
    loose: bool = False
    help: str = ""

    @property
    def flag(self) -> str:
        return "--" + self.field.replace("_", "-")


@dataclass
class Table:
    """One published table: how to find its current edition, and what its columns mean."""

    search: str  # words for the Figure.NZ table search
    title: str  # regular expression for the title without its years
    slug: str  # last edition checked by hand, used if the search cannot be read
    provider: str
    year: str  # column with the year
    dims: list[Dim]
    period: Callable[[str], str] = lambda year: year
    ends: tuple[int, int, int] = (12, 31, 0)  # month and last day of the labelled year, and 1 if that falls in the next one
    due: int = 18  # months after that by which the next edition is normally out
    min_rows: int = 100
    notes: list[str] = field(default_factory=list)
    max_bytes: int = 32_000_000
    licence: str = ""  # only if this table is an exception to the site's usual licence

    def end_of(self, year: int) -> date:
        month, day, later = self.ends
        return date(year + later, month, min(day, calendar.monthrange(year + later, month)[1]))


@dataclass
class Edition:
    slug: str
    title: str
    released: str | None = None
    dataset: str | None = None
    source_page: str | None = None
    provider_notes: dict[str, str] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)

    @property
    def page(self) -> str:
        return f"{SITE}/table/{self.slug}"


def search_results(body: bytes) -> list[dict]:
    """The tables listed on a Figure.NZ search page, which carries them as JSON."""
    text = body.decode("utf-8", "replace")
    start = text.find("app.render_search_results(")
    found = re.compile(r"\bresults:\s*(?=\[)").search(text, start) if start >= 0 else None
    if not found:
        raise SourceChanged("the Figure.NZ search page no longer lists its results as JSON")
    try:
        rows, _ = json.JSONDecoder().raw_decode(text, found.end())
    except ValueError as exc:
        raise SourceChanged(f"the Figure.NZ search results cannot be read: {exc}") from exc
    return [row for row in rows if isinstance(row, dict) and row.get("type") == "table"]


def last_year(title: str) -> int:
    years = re.findall(r"(?:19|20)\d\d", title)
    return int(years[-1]) if years else 0


def edition_date(title: str) -> tuple[int, int]:
    """Year and month at the end of a title: 'to July 2026' is (2026, 7) and '2013\u20132025' is (2025, 0)."""
    month = re.search(r"\b([A-Z][a-z]+) (?:19|20)\d\d$", title.strip())
    names = list(calendar.month_name)
    return last_year(title), names.index(month[1]) if month and month[1] in names else 0


def newest(rows: list[dict], table: Table) -> dict | None:
    fits = [row for row in rows
            if re.fullmatch(table.title, str(row.get("title", "")).strip())
            and SLUG.fullmatch(str(row.get("url_slug", "")))
            and (row.get("provider") or {}).get("name") == table.provider]
    if not fits:
        return None
    top = max(edition_date(row["title"]) for row in fits)
    fits = [row for row in fits if edition_date(row["title"]) == top]
    return next((row for row in fits if row["url_slug"] == table.slug), fits[0])


def current_edition(table: Table) -> Edition:
    url = f"{SITE}/search/?" + urlencode({"query": table.search, "types": "t"})
    unknown = "It may not be the newest edition: "
    try:
        copy = kit.fetch(url, HOST, search_results, gap=GAP, slow_down=SLOW_DOWN, max_bytes=8_000_000)
        row = newest(search_results(copy.body), table)
    except (kit.nzfetch.FetchError, kit.nzfetch.WrongPage, SourceChanged) as exc:
        return Edition(table.slug, "", warnings=[f"{unknown}the Figure.NZ search could not be read ({str(exc)[:140]})."])
    if row is None:
        return Edition(table.slug, "", warnings=[f"{unknown}the Figure.NZ search no longer lists this table under its known title."])
    dataset = row.get("dataset") or {}
    said = dataset.get("metadata") or {}
    keep = {"exclusions": "specified_exclusions", "limitations": "limitations_of_data", "treatment": "data_treatment",
            "changes": "data_collection_changes", "inclusions": "specified_inclusions", "definitions": "definition_of_terms"}
    return Edition(row["url_slug"], row["title"].strip(), dataset.get("date_released"), dataset.get("name"),
                   said.get("source_webpage") or None,
                   {ours: said[theirs].strip() for ours, theirs in keep.items() if (said.get(theirs) or "").strip()},
                   list(copy.warnings))


@dataclass
class Loaded:
    rows: list[dict[str, Any]]
    skipped: list[dict[str, str]]
    edition: Edition
    copy: kit.Copy
    names: dict[str, dict[str, set[str]]]
    years: list[int]


def load(table: Table) -> Loaded:
    """Every readable row of the current edition, with the ones that could not be read named."""
    edition = current_edition(table)
    columns = [table.year, "Measure", "Value", "Value Unit", "Value Label", "Null Reason"]
    columns += [name for dim in table.dims for name in (dim.column, dim.code) if name]

    def read(body: bytes) -> list[dict[str, str]]:
        return kit.read_csv(body, columns, min_rows=table.min_rows)

    copy = kit.fetch(f"{edition.page}/download", HOST, read, gap=GAP, slow_down=SLOW_DOWN, timeout=60,
                     max_bytes=table.max_bytes)
    rows: list[dict[str, Any]] = []
    skipped: list[dict[str, str]] = []
    years: set[int] = set()
    names: dict[str, dict[str, set[str]]] = {dim.field: {} for dim in table.dims}
    for line, raw in enumerate(read(copy.body), 2):
        year = (raw[table.year] or "").strip()
        labels = {dim.field: (raw[dim.column] or "").strip() for dim in table.dims}
        value = kit.number(raw["Value"])
        why = (raw["Null Reason"] or "").strip()
        whole = None not in raw and None not in raw.values() and all(labels.values()) and re.fullmatch(r"(?:19|20)\d\d", year)
        if not whole or (value is None and not why):
            said = f"line {line}: {', '.join([year or 'no year', *filter(None, labels.values())])}: value {raw['Value']!r}"
            skipped.append({"year": year, **labels, "said": said[:200]})
            continue
        years.add(int(year))
        for dim in table.dims:
            others = names[dim.field].setdefault(labels[dim.field], set())
            if dim.code and raw[dim.code]:
                others.add(raw[dim.code].strip())
        rows.append({"year": int(year), "period": table.period(year), **labels, "measure": raw["Measure"].strip(),
                     "value": value, "unit": raw["Value Label"].strip(), **({"not_published": why} if value is None else {})})
    if not rows:
        raise SourceChanged("no row of the table could be read")
    if len(skipped) > max(20, len(rows) // 10):
        raise SourceChanged(f"{len(skipped)} of {len(rows) + len(skipped)} rows could not be read, first {skipped[0]['said']}")
    return Loaded(rows, skipped, edition, copy, names, sorted(years))


def add_years(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--year", help="one year, or latest (default latest)")
    parser.add_argument("--from", dest="start", metavar="YEAR", help="first year of a range")
    parser.add_argument("--to", dest="end", metavar="YEAR", help="last year of a range")


def pick_years(args: argparse.Namespace, years: list[int]) -> tuple[int, int]:
    def one(text: str, flag: str) -> int:
        if text.strip().casefold() == "latest":
            return years[-1]
        if not re.fullmatch(r"\d{4}", text.strip()):
            raise InputError(f"{flag} must be a year such as {years[-1]}, not {text!r}")
        if int(text) not in years:
            raise InputError(f"{flag} {text} is not published here. The table covers {years[0]} to {years[-1]}")
        return int(text)

    if args.year and (args.start or args.end):
        raise InputError("use --year, or --from and --to, not both")
    if args.start or args.end:
        low = one(args.start, "--from") if args.start else years[0]
        high = one(args.end, "--to") if args.end else years[-1]
        if low > high:
            raise InputError(f"--from {low} is after --to {high}")
        return low, high
    year = one(args.year, "--year") if args.year else years[-1]
    return year, year


def describe(table: Table, edition: Edition, copy: kit.Copy, years: list[int], publisher: str, path: str = "/download",
             last: date | None = None) -> dict[str, Any]:
    """Where the answer comes from, how old it is, and what may be out of date about it."""
    last = last or table.end_of(years[-1])
    meta = kit.base_meta(edition.page, publisher, (table.licence or LICENCE).format(owner=table.provider), copy, last.isoformat())
    meta.update(title=edition.title or None, download_url=edition.page + path, released=edition.released,
                original_dataset=edition.dataset, original_source_page=edition.source_page,
                years_available=[years[0], years[-1]], latest_data_means="end of the latest period in the table")
    meta["warnings"] += edition.warnings
    if kit.new_zealand_today() >= kit.months_after(last, table.due):
        meta["warnings"].append(f"The newest figures here are for the period ending {last}. A later release may exist "
                                f"at the original source; Figure.NZ did not list one when checked.")
    meta["notes"] = list(table.notes)
    return meta


def short_notes(edition: Edition) -> dict[str, str]:
    """The provider's own exclusions and limitations, cut to a readable length."""
    return {name: text if len(text) <= 500 else text[:500].rsplit(" ", 1)[0] + " ... (in full: options command)"
            for name, text in edition.provider_notes.items() if name in ("exclusions", "limitations")}


def report_skipped(meta: dict, skipped: list[dict[str, str]], total: int) -> None:
    """Name the unreadable rows that could have been part of this answer; count the others."""
    if skipped:
        kit.partly(meta, f"{len(skipped)} source rows for this question could not be read and are left out")
        meta["skipped_count"], meta["skipped"] = len(skipped), [row["said"] for row in skipped[:20]]
    if total > len(skipped):
        meta["warnings"].append(f"{total - len(skipped)} rows elsewhere in the table could not be read. They are not part of this answer.")


def figures(table: Table, args: argparse.Namespace, publisher: str) -> tuple[list[dict], dict]:
    data = load(table)
    low, high = pick_years(args, data.years)
    chosen: dict[str, str] = {}
    assumed: dict[str, str] = {}
    for dim in table.dims:
        asked = getattr(args, dim.field, None)
        if asked is None:
            if dim.default is None:
                continue
            if dim.default not in data.names[dim.field]:
                raise SourceChanged(f"{dim.column} no longer has the published total {dim.default!r}")
            chosen[dim.field] = assumed[dim.field] = dim.default
        elif asked.strip().casefold() != "all":
            chosen[dim.field] = kit.choose(asked, data.names[dim.field], dim.flag, dim.aliases, loose=dim.loose)
    rows = [row for row in data.rows if low <= row["year"] <= high and all(row[k] == v for k, v in chosen.items())]
    order = {name: place for place, name in enumerate(dim.field for dim in table.dims)}
    rows.sort(key=lambda row: (row["year"], -(row["value"] or 0), *(row[name] for name in order)))
    meta = describe(table, data.edition, data.copy, data.years, publisher)
    meta.update(provider_notes=short_notes(data.edition), query={"years": [low, high], **chosen})
    if assumed:
        meta["defaults_used"] = assumed
    wanted = {str(year) for year in range(low, high + 1)}
    report_skipped(meta, [row for row in data.skipped
                          if (row["year"] in wanted or not re.fullmatch(r"(?:19|20)\d\d", row["year"]))
                          and all(row[k] in ("", v) for k, v in chosen.items())], len(data.skipped))
    if not rows:
        meta["empty_reason"] = ("The source publishes no row for this combination. That is not the same as zero. "
                                "Each value exists in the table, but not together in this period.")
    return kit.page(rows, args, meta), meta


def options(table: Table, args: argparse.Namespace, publisher: str) -> tuple[list[dict], dict]:
    data = load(table)
    rows = [{"option": "--year", "values": [str(year) for year in data.years]}]
    for dim in table.dims:
        rows.append({"option": dim.flag, "values": sorted(data.names[dim.field], key=kit.plain),
                     **({"default": dim.default} if dim.default else {})})
    meta = describe(table, data.edition, data.copy, data.years, publisher)
    meta["provider_notes"] = data.edition.provider_notes
    report_skipped(meta, data.skipped, len(data.skipped))
    return rows, meta


def main(argv: list[str], *, about: str, publisher: str, tables: dict[str, Table], limit: int = 100,
         extra: Callable[[argparse.ArgumentParser, str], None] | None = None,
         route: Callable[[argparse.Namespace], str] | None = None) -> int:
    """`tables` has one entry, or several that `route` chooses between by looking at the question.
    `extra` adds arguments of the skill's own to each command."""
    first = next(iter(tables.values()))
    seen: dict[str, Dim] = {}
    for table in tables.values():
        for dim in table.dims:
            seen.setdefault(dim.field, dim)

    def build() -> argparse.ArgumentParser:
        parser = kit.Parser(description=about, allow_abbrev=False)
        commands = parser.add_subparsers(dest="command", required=True, parser_class=kit.Parser)
        for name, text in (("figures", "published figures for a year or a range of years"),
                           ("options", "every year and label that the filters accept")):
            sub = commands.add_parser(name, help=text, description=text, allow_abbrev=False)
            if extra:
                extra(sub, name)
            if name == "figures":
                add_years(sub)
                for dim in seen.values():
                    total = f" (default {dim.default}, or all)" if dim.default else ""
                    sub.add_argument(dim.flag, help=(dim.help or dim.column).replace("%", "%%") + total)
                kit.add_paging(sub, limit)
            sub.add_argument("--json", action="store_true", help="machine-readable output")
        return parser

    def answer(args: argparse.Namespace) -> tuple[list[dict], dict]:
        table = tables[route(args)] if route else first
        if args.command == "options":
            return options(table, args, publisher)
        return figures(table, args, publisher)

    columns = list(dict.fromkeys(["option", "values", "period", *seen, "measure", "value", "not_published"]))
    if "options" in argv[:1]:
        columns = ["option", "values"]
    return kit.run(argv, build, answer, lambda: kit.base_meta(f"{SITE}/table/{first.slug}", publisher,
                                                             LICENCE.format(owner=first.provider)), columns)
