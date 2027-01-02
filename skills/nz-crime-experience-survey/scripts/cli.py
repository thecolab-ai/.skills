#!/usr/bin/env python3
"""Crime experience, fear of crime, feeling safe and trust in Police, from the 2023 General Social Survey."""
from __future__ import annotations

import csv
import io
import math
import re
import zipfile

import statsnz
from skillbase import Answer, Changed, Fail, Parser, plain, run

PAGE = statsnz.SITE + "/information-releases/wellbeing-statistics-2023/"
LICENCE = "CC BY 4.0, attribute Stats NZ (https://www.stats.govt.nz/about-us/copyright/)"
COLLECTED = "2023 survey, collected 15 May 2023 to 21 April 2024"
# Each topic is found by the variable's name in Stats NZ's own file description.
TOPICS = {"crime": "Crime", "fear": "Fear of crime - effect on life", "worries": "Security - ",
          "safety": "Safety - ", "police-trust": "Trust held for police"}
FLAGS = {"": "relative sampling error under 30%", "*": "relative sampling error 30 to 49.9%, use with caution",
         "**": "relative sampling error 50 to 99.9%, use with great caution", "***": "relative sampling error 100% or more, unreliable"}
SYMBOLS = {"S": "suppressed by Stats NZ for confidentiality", "...": "not applicable", "…": "not applicable"}
NAMES = {"women": "female", "men": "male", "pacific": "pacific peoples", "pasifika": "pacific peoples",
         "hawkes bay": "gisborne/hawkes bay", "gisborne": "gisborne/hawkes bay", "west coast":
         "nelson/tasman/marlborough/west coast", "nelson": "nelson/tasman/marlborough/west coast", "tasman":
         "nelson/tasman/marlborough/west coast", "marlborough": "nelson/tasman/marlborough/west coast"}


def codes(book, sheet: str, letter: str) -> dict[str, tuple[str, str, str]]:
    cells = next((c for name, c in book if name == sheet), None)
    if cells is None:
        raise Changed(f"the file description has no {sheet!r} sheet")
    found = {}
    for (row, column), text in cells.items():
        if column == "A" and re.fullmatch(letter + r"\d\d[A-Z]", text):
            entry = tuple(cells.get((row, c), "") for c in "BCD")
            if found.setdefault(text, entry)[:2] != entry[:2]:
                raise Changed(f"code {text} has two meanings")
    if not found:
        raise Changed(f"no codes on the {sheet!r} sheet")
    return found


def dataset(body: bytes):
    with zipfile.ZipFile(io.BytesIO(body)) as files:
        def one(ending: str) -> bytes:
            names = [n for n in files.namelist() if n.lower().endswith(ending)]
            if len(names) != 1:
                raise Changed(f"expected one {ending} file in the download, found {len(names)}")
            return files.read(names[0])
        rows = list(csv.DictReader(io.StringIO(one(".csv").decode("utf-8-sig"))))
        book = statsnz.workbook(one(".xlsx"))
    if not rows or list(rows[0]) != ["CA_code", "VA_code", "estimate", "ASE", "flag"]:
        raise Changed("the CSV columns are not the documented ones")
    return rows, codes(book, "CA Codes", "C"), codes(book, "VA Codes", "V")


def load():
    page = statsnz.page(PAGE)
    links = [d["DocumentLink"] for d in statsnz.documents(page) if str(d["DocumentLink"]).lower().endswith(".zip")]
    if len(links) != 1:
        raise Changed(f"expected one CSV download on {PAGE}, found {len(links)}")
    link = statsnz.SITE + links[0]
    rows, groups, variables = dataset(statsnz.get(link))
    # Some groups are only used in other topics' tables. Offer the ones that have crime figures.
    crime = {code for code, (name, _, _) in variables.items() if name == TOPICS["crime"]}
    present = {row["CA_code"] for row in rows if row["VA_code"] in crime}
    return link, rows, {code: entry for code, entry in groups.items() if code in present}, variables


def breakdowns(groups: dict) -> dict[str, dict[str, str]]:
    """{breakdown: {code: group}}. Life-satisfaction columns are left out: one of them holds mean ratings, not percentages."""
    found: dict[str, dict[str, str]] = {}
    for code, (breakdown, name, _) in groups.items():
        if code != "C01T" and breakdown != "Overall life satisfaction" and name:
            found.setdefault(breakdown, {})[code] = name
    return found


def pick(groups: dict, by: str | None, wanted: list[str]) -> list[str]:
    known = breakdowns(groups)
    if by:
        if not plain(by):
            raise Fail(2, f"unknown breakdown {by!r}")
        match = [b for b in known if plain(b) == plain(by)] or [b for b in known if plain(b).startswith(plain(by))]
        if not match:
            raise Fail(2, f"unknown breakdown {by!r}. Published: {', '.join(known)}")
        known = {b: known[b] for b in match}
        if not wanted:
            return [code for b in match for code in known[b]]
    if not wanted:
        return ["C01T"]
    chosen = []
    names = {code: plain(name) for entries in known.values() for code, name in entries.items()}
    for asked in wanted:
        key = NAMES.get(plain(asked), plain(asked))
        match = [c for c, n in names.items() if n == key] or [
            c for c, n in names.items() if key in map(plain, re.split(r" – ", groups[c][1]))]
        if not match:
            near = [groups[c][1] for c, n in names.items() if key in n][:12]
            raise Fail(2, f"unknown group {asked!r}. " + (f"Close names: {'; '.join(near)}" if near else
                          "Run 'groups' for the published ones. The survey has no suburb, city or police district figures."))
        chosen += [c for c in match if c not in chosen]
    return chosen


def figures(args) -> Answer:
    link, rows, groups, variables = load()
    topics = args.topic or list(TOPICS)
    wanted = {}
    for topic in dict.fromkeys(topics):
        name = TOPICS[topic]
        found = [v for v, (variable, _, _) in variables.items()
                 if (variable.startswith(name) if name.endswith("- ") else variable == name)]
        if not found:
            raise Changed(f"no survey question named {name!r}")
        wanted.update(dict.fromkeys(found, topic))
    chosen = pick(groups, args.by, args.group)
    table: dict[tuple[str, str], list[dict]] = {}
    for row in rows:
        table.setdefault((row["CA_code"], row["VA_code"]), []).append(row)
    results, skipped = [], []
    for group in chosen:
        breakdown, name, _ = groups[group]
        for code, topic in wanted.items():
            variable, category, about = variables[code]
            label = f"{'All people' if group == 'C01T' else name}: {variable}, {category}"
            mean = code.endswith("M")
            got = table.get((group, code), [])
            try:
                (row,) = got
                if None in row:
                    raise ValueError
                symbol, flag = SYMBOLS.get(row["estimate"]), row["flag"].strip()
                estimate = margin = None
                if not symbol:
                    estimate, margin = float(row["estimate"]), float(row["ASE"])
                    if not 0 <= estimate <= (10 if mean else 100) or not math.isfinite(margin) or margin < 0:
                        raise ValueError
                results.append({
                    "topic": topic, "question": variable, "answer": category,
                    "breakdown": "All people aged 15 and over" if group == "C01T" else breakdown,
                    "group": "New Zealand" if group == "C01T" else name, "estimate": estimate,
                    "unit": "mean rating out of 10" if mean else "% of people in the group", "margin_95": margin,
                    "reliability": symbol or FLAGS[flag], "flag": flag or None, "codes": f"{group}/{code}"})
            except (ValueError, KeyError, TypeError, AttributeError):
                skipped.append(label + (" (not in the file)" if not got else " (unreadable)"))
    if not results:
        raise Changed("none of the requested figures could be read")
    notes = ["Self-reported by people aged 15 and over in private homes. Not Police records, and not a local crime rate.",
             "margin_95 is the 95% margin: percentage points for a percentage, rating points for a mean. "
             "Groups whose ranges overlap may not differ."]
    if "fear" in topics:
        notes.append("Fear of crime: 0 is no effect on life and 10 is a large effect. A high rating means more fear.")
    if "police-trust" in topics:
        notes.append("Trust in Police: 0 is not trusted at all and 10 is trusted completely.")
    return Answer(results, link, latest_data=COLLECTED, notes=notes, skipped=skipped, extra={"release_page": PAGE})


def listing(args) -> Answer:
    link, _, groups, _ = load()
    return Answer([{"breakdown": b, "groups": list(entries.values())} for b, entries in breakdowns(groups).items()],
                  link, latest_data=COLLECTED, extra={"release_page": PAGE})


def show(row: dict) -> str:
    if "groups" in row:
        return f"{row['breakdown']}: {'; '.join(row['groups'])}"
    head = f"{row['group']} ({row['breakdown']}) | {row['question']} | {row['answer']}: "
    if row["estimate"] is None:
        return head + row["reliability"]
    value = f"{row['estimate']:g}/10 ±{row['margin_95']:g}" if row["unit"].startswith("mean") else (
        f"{row['estimate']:g}% ±{row['margin_95']:g} points")
    return head + value + (f"  [{row['flag']} {row['reliability']}]" if row["flag"] else "")


def main(argv: list[str] | None = None) -> int:
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True, parser_class=Parser)
    one = sub.add_parser("figures", help="survey estimates with their margins of error")
    one.add_argument("--topic", action="append", choices=list(TOPICS), help="repeat for several; all when left out")
    one.add_argument("--group", action="append", default=[], help="for example Auckland, Māori, women, 15-24; repeat for several")
    one.add_argument("--by", metavar="BREAKDOWN", help="every group in a breakdown, for example region, ethnicity or 'age group'")
    one.set_defaults(answer=figures)
    many = sub.add_parser("groups", help="list the published breakdowns and groups")
    many.set_defaults(answer=listing)
    for command in (one, many):
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return run(parser, lambda args: args.answer(args), show, publisher="Stats NZ", url=PAGE, licence=LICENCE, argv=argv)


if __name__ == "__main__":
    raise SystemExit(main())
