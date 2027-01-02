#!/usr/bin/env python3
"""Sentences of adults convicted in New Zealand courts, by their most serious offence."""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
from datetime import date
from pathlib import Path
from typing import Any

import figurenz
import tablekit as kit
from figurenz import SITE, Table
from tablekit import InputError, SourceChanged

PUBLISHER = "Stats NZ, republished by Figure.NZ"
ALL = "all offences"
TABLE = Table(search="convicted", slug="H1VoRYQpm4kKVU7S", provider="Stats NZ", year="Calendar Year", dims=[], due=18,
              title=r"Crime - Adults convicted in court by offence, gender, age and sentence type \d{4}\D\d{4}",
              notes=["Each person is counted once a year, under the offence that got their most severe sentence and under that sentence. "
                     "Their other offences and sentences are not shown.",
                     "Provisional: Stats NZ says that appeals can still change the figures for the latest two years."])
CHARTS = Path(__file__).resolve().parents[1] / "references" / "charts.json"  # the chart addresses of the edition checked by hand
CHART = re.compile(r"/chart/([A-Za-z0-9]{10,24}(?:-[A-Za-z0-9]{10,24})?)")
NAMED = re.compile(r"Adults convicted in court(?: for (.+))? in New Zealand")
KINDS = {"Main offence, by sentence type": "sentence", "By sentence type and gender": "sentence",
         "All sentence types, by age group and gender": "age"}
LEAST = 40  # offences with a sentence chart; 60 were listed when checked
ALIASES = {"total": ALL, "all": ALL, "every offence": ALL, "drink driving": "drink or drug driving", "drunk driving": "drink or drug driving",
           "drug driving": "drink or drug driving", "shoplifting": "theft from retail premises", "car theft": "motor vehicle theft and related offences",
           "drugs": "drug offences", "fraud": "fraud and related offences", "murder and manslaughter": "homicide", "guns": "weapons and explosives offences",
           "drug dealing": "distributing or dealing drugs", "rape": "sexual assault of an adult", "vandalism": "damaging or destroying property",
           "stalking": "acts that threaten, harass, or control", "traffic offences": "traffic and vehicle offences"}


def chart_list(body: bytes) -> dict[str, dict[str, str]]:
    """The charts on one page of a table's related charts: kind, then offence, then address."""
    text = body.decode("utf-8", "replace")
    start = text.find("app.render_search_results(")
    found = re.compile(r"\bresults:\s*(?=\[)").search(text, start) if start >= 0 else None
    if not found:
        raise SourceChanged("the Figure.NZ table page no longer lists its charts as JSON")
    try:
        rows, _ = json.JSONDecoder().raw_decode(text, found.end())
    except ValueError as exc:
        raise SourceChanged(f"the list of charts cannot be read: {exc}") from exc
    out: dict[str, dict[str, str]] = {"sentence": {}, "age": {}}
    for row in rows:
        name = NAMED.fullmatch(str(row.get("title", "")).strip())
        kind = KINDS.get(re.sub(r", (?:19|20)\d\d, number of adults$", "", str(row.get("subtitle", "")).strip()))
        link = CHART.fullmatch(str(row.get("url", "")))
        if name and kind and link:
            out[kind][name[1] or ALL] = link[1]
    return out


def charts(slug: str) -> dict[str, dict[str, str]]:
    """Chart addresses for this edition: from the saved list, or read page by page for a newer edition."""
    saved = json.loads(CHARTS.read_text(encoding="utf-8"))
    if saved["table"] == slug:
        return saved["charts"]
    out: dict[str, dict[str, str]] = {"sentence": {}, "age": {}}
    for number in range(1, 16):
        copy = kit.fetch(f"{SITE}/table/{slug}?types=g&page={number}", figurenz.HOST, chart_list, gap=figurenz.GAP,
                         slow_down=figurenz.SLOW_DOWN, max_bytes=8_000_000)
        found = chart_list(copy.body)
        if not found["sentence"] and not found["age"]:
            break
        for kind, links in found.items():
            out[kind].update(links)
    if len(out["sentence"]) < LEAST or ALL not in out["sentence"]:
        raise SourceChanged(f"the newest table lists charts for only {len(out['sentence'])} offences")
    return out


def cell(text: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", text)).split())


def chart_table(body: bytes) -> tuple[dict[str, str], str, list[str], list[list[str]]]:
    """The data table on a chart page: what holds for every row, the title, the headings and the rows."""
    text = body.decode("utf-8", "replace")
    table = re.search(r'<table class="data-table">(.*?)</table>', text, re.S)
    title = re.search(r"<title>(.*?)</title>", text, re.S)
    if not table or not title:
        raise SourceChanged("the chart page has no data table")
    caption = re.search(r"<caption>(.*?)</caption>", table[1], re.S)
    fixed = dict(re.findall(r"(Calendar Year|Main offence|Sentence|Age group|Gender|Measure): (.+?)(?=, (?:Main offence|Sentence|Age group|Gender|Measure): |$)",
                            cell(caption[1]) if caption else ""))
    rows = [[cell(c) for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row, re.S)] for row in re.findall(r"<tr[^>]*>(.*?)</tr>", table[1], re.S)]
    if len(rows) < 2 or fixed.get("Measure") != "Adults convicted in court" or not re.fullmatch(r"(?:19|20)\d\d", fixed.get("Calendar Year", "")):
        raise SourceChanged("the data table on the chart page is not in the known form")
    if rows[0][-1] != "Number of people":
        raise SourceChanged(f"the chart counts {rows[0][-1]!r}, not people")
    return fixed, cell(title[1]).removesuffix(" - Figure.NZ"), rows[0], rows[1:]


def sentences(args: argparse.Namespace) -> tuple[list[dict], dict]:
    edition = figurenz.current_edition(TABLE)
    known = charts(edition.slug)
    offence = kit.choose(args.offence, {name: set() for name in (*known["sentence"], *known["age"])}, "OFFENCE", ALIASES, loose=True)
    kind = "age" if args.by == "age" else "sentence"
    if offence not in known[kind]:
        raise InputError(f"Figure.NZ has no page for {offence} by {kind}, only by {'sentence' if kind == 'age' else 'age'}. "
                         f"The full table has it: {edition.page}/download")
    link = f"{SITE}/chart/{known[kind][offence]}"
    copy = kit.fetch(link, figurenz.HOST, chart_table, gap=figurenz.GAP, slow_down=figurenz.SLOW_DOWN, max_bytes=8_000_000)
    fixed, title, heads, lines = chart_table(copy.body)
    name = NAMED.fullmatch(title)
    if not name or (name[1] or ALL) != offence:
        raise SourceChanged(f"the page for {offence!r} now has the title {title!r}")
    if f"/table/{edition.slug}/download" not in copy.body.decode("utf-8", "replace"):
        raise SourceChanged("the chart is no longer drawn from the table it was listed under")
    wanted = {"sentence": ["Sentence", "Gender"] if offence == ALL else ["Sentence"], "age": ["Age group", "Gender"]}[kind]
    if sorted(heads[:-1]) != sorted(wanted):
        raise SourceChanged(f"the chart is broken down by {', '.join(heads[:-1])}, not by {' and '.join(wanted)}")
    year = int(fixed["Calendar Year"])
    rows, skipped = [], []
    for line in lines:
        part = dict(zip(heads, line))
        value = kit.number(line[-1]) if len(line) == len(heads) else None
        if value is None or not all(line):
            skipped.append({"said": ", ".join(line)[:200] or "an empty line"})
            continue
        row: dict[str, Any] = {"year": year, "offence": offence}
        if "Sentence" in part:
            row["sentence"] = part["Sentence"]
        if "Age group" in part:
            row["age_group"] = part["Age group"]
        if "Gender" in part:
            row["gender"] = part["Gender"]
        rows.append({**row, "value": value, "unit": "people"})
    if not rows:
        raise SourceChanged("no line of the chart's table could be read")
    rows.sort(key=lambda row: (row.get("age_group", ""), row.get("gender", ""), -row["value"]))
    meta = figurenz.describe(TABLE, edition, copy, [year], PUBLISHER, last=date(year, 12, 31))
    meta.update(source_url=link, title=f"{title}, {year}", offence_code=fixed.get("Main offence"),
                provider_notes=figurenz.short_notes(edition), query={"offence": offence, "by": args.by, "year": year})
    if "Gender" in heads:
        meta["notes"].append("People whose gender or age is not recorded, and organisations, are not on this page. The rows add up to less than everyone convicted.")
    elif not skipped:
        meta["people_in_all"] = sum(row["value"] for row in rows)
        meta["notes"].append(f"{meta['people_in_all']:,} people in all: the rows added up by this CLI, because the page prints no total.")
    figurenz.report_skipped(meta, skipped, len(skipped))
    return kit.page(rows, args, meta), meta


def offences(args: argparse.Namespace) -> tuple[list[dict], dict]:
    edition = figurenz.current_edition(TABLE)
    known = charts(edition.slug)
    year = figurenz.last_year(edition.title or "") or None
    meta = kit.base_meta(edition.page, PUBLISHER, figurenz.LICENCE.format(owner=TABLE.provider), None, f"{year}-12-31" if year else None)
    meta.update(title=edition.title or None, released=edition.released, download_url=f"{edition.page}/download", provider_notes=edition.provider_notes)
    meta["warnings"] = [*meta.get("warnings", []), *edition.warnings]
    if args.find and not kit.plain(args.find):
        raise InputError("--find needs a word")
    rows = [{"offence": name, "by": [kind for kind in ("sentence", "age") if name in known[kind]],
             "pages": {kind: f"{SITE}/chart/{known[kind][name]}" for kind in ("sentence", "age") if name in known[kind]}}
            for name in sorted({*known["sentence"], *known["age"]}) if not args.find or kit.plain(args.find) in kit.plain(name)]
    if not rows:
        meta["empty_reason"] = f"No published offence name contains {args.find!r}. Run the command without --find for the whole list."
    return kit.page(rows, args, meta), meta


def line(row: dict) -> str:
    if "pages" in row:
        return f"{row['offence']} | by {' or '.join(row['by'])}"
    return " | ".join([str(row["year"]), row["offence"], *(row[k] for k in ("sentence", "age_group", "gender") if k in row), f"{row['value']:,} {'person' if row['value'] == 1 else 'people'}"])


def build() -> argparse.ArgumentParser:
    parser = kit.Parser(description="Sentences of adults convicted in New Zealand courts in the latest year, by most serious offence.", allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True, parser_class=kit.Parser)
    sub = commands.add_parser("sentences", help="how many people got each kind of sentence for an offence", allow_abbrev=False)
    sub.add_argument("offence", metavar="OFFENCE", help='an offence such as theft or "drink driving", or "all offences"')
    sub.add_argument("--by", choices=["sentence", "age"], default="sentence", help="kind of sentence, or age group and gender (default sentence)")
    kit.add_paging(sub, 100)
    sub = commands.add_parser("offences", help="the offences that can be asked for", allow_abbrev=False)
    sub.add_argument("--find", metavar="WORD", help="only names that contain this")
    kit.add_paging(sub, 100)
    for command in commands.choices.values():
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def answer(args: argparse.Namespace) -> tuple[list[dict], dict]:
    return offences(args) if args.command == "offences" else sentences(args)


def main(argv: list[str] | None = None) -> int:
    return kit.run(sys.argv[1:] if argv is None else argv, build, answer,
                   lambda: kit.base_meta(f"{SITE}/table/{TABLE.slug}", PUBLISHER, figurenz.LICENCE.format(owner=TABLE.provider)), line)


if __name__ == "__main__":
    raise SystemExit(main())
