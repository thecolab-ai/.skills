#!/usr/bin/env python3
"""Read estimated diabetes rates by district, age group and ethnic group from the newest Health and Independence Report."""
import re
import sys

import reader as r
import report

HOST = report.HOST
OWNER = "Ministry of Health"
LICENCE = "CC BY 4.0 unless otherwise specified. Data: Health New Zealand, Virtual Diabetes Register"
NAMES = ["Auckland", "Bay of Plenty", "Canterbury", "Capital & Coast", "Counties Manukau", "Hawke's Bay", "Hutt Valley", "Lakes",
         "MidCentral", "Nelson Marlborough", "Northland", "South Canterbury", "Southern", "Tairāwhiti", "Taranaki", "Waikato",
         "Wairarapa", "Waitematā", "West Coast", "Whanganui"]
DISTRICTS = {n: [n.replace(" & ", " and "), n.replace("MidC", "Mid C"), n + " District"] for n in NAMES}
DISTRICTS["National"] = ["new zealand", "nz", "total"]
KEYS = {r.plain(n): n for n in DISTRICTS}
AGES = {a: [a + " years", a.replace("-", " to ")] for a in ("15-24", "25-34", "35-44", "45-54", "55-64", "65-74")}
AGES["75+"] = ["75 and over", "over 75", "75 plus", "75+ years"]
ETHNIC = {"Māori": [], "Pacific peoples": ["pacific", "pasifika"], "Indian": [], "European/Other": ["european", "other", "pakeha", "european other"]}
TITLES = {"district": r".*diabetes prevalence by district (20\d\d) age standardised", "age": r"estimated rates of diabetes per 1 ?000 people by age group .*",
          "ethnicity": r"estimated rates of diabetes age standardised by ethnic group .*"}
UNIT = "estimated people with diabetes per 1,000 people"
BASIS = ("Estimates from Health New Zealand's Virtual Diabetes Register, type 1 and type 2 together, worked out from health "
         "system records. People with undiagnosed diabetes are not actively included, and gestational diabetes is left out. The report comes out "
         "long after the year it covers, so give the data year. ")
NOTES = {
    "district": "Age-standardised, so districts with older or younger people can be compared. Districts are the 20 former district health board areas. "
                "The report gives one year only: do not build a district trend by joining it to other reports.",
    "age": "Rates within each age group, not age-standardised. Do not compare them with the district or ethnicity rates.",
    "ethnicity": "Age-standardised, by prioritised ethnicity. The source shows Indian peoples as their own group, and European/Other holds everyone "
                 "not in the other three, other Asian peoples included."}


def rate(cell):
    value = r.number(cell)
    if not 0 < value < 1000:
        raise ValueError(f"not a rate per 1,000: {cell!r}")
    return float(value)


def districts(rows, year, wanted):
    head = [r.plain(c) for c in rows[0]] if rows else []
    if len(head) != 2 or "district" not in head[0] or head[1] != "rate":
        raise ValueError(f"The district download has new columns: {rows[:1]}.")
    out, bad, seen = [], [], set()
    for row in rows[1:]:
        if not any(row):
            continue  # the source has a blank line before the national row
        name = KEYS.get(r.plain(row[0]))
        try:
            if name is None or name in seen or len(row) != 2:
                raise ValueError("unknown or repeated district")
            value = rate(row[1])
        except ValueError as exc:
            if wanted is None or name in (None, wanted):
                bad.append(f"district row {row}: {exc}")
            seen.add(name)
            continue
        seen.add(name)
        if wanted in (None, name):
            out.append({"year": year, "district": name, "rate_per_1000": value, "age_standardised": True})
    if None not in seen:
        bad += [f"{name}: no row in the download" for name in DISTRICTS if name not in seen and wanted in (None, name)]
    return out, bad


def series(kind, rows, options, year, wanted):
    head = [r.tidy(c) for c in rows[0]] if rows else []
    names = {r.plain(k): k for k in options}
    groups = [names.get(r.plain(c)) for c in head[1:]]
    if not head or head[0] != "Year" or not any(groups) or len(set(groups)) != len(groups):
        raise ValueError(f"The {kind} download has new columns: {head}.")
    out, bad, seen = [], [], []
    bad += [f"unknown {kind} column {c!r}" for c, g in zip(head[1:], groups) if g is None]
    bad += [f"no {g} column" for g in options if g not in groups and wanted in (None, g) and None not in groups]
    for row in rows[1:]:
        if not any(row):
            continue
        if len(row) != len(head) or not re.fullmatch(r"20\d\d", row[0]) or int(row[0]) in seen:
            bad.append(f"{kind} row {row}")
            continue
        seen.append(int(row[0]))
        if year not in (None, seen[-1]):
            continue
        for group, cell in zip(groups, row[1:]):
            if group is None or wanted not in (None, group):
                continue
            try:
                out.append({"year": seen[-1], kind.replace("age", "age_group"): group, "rate_per_1000": rate(cell), "age_standardised": kind != "age"})
            except ValueError as exc:
                bad.append(f"{kind} {seen[-1]} {group}: {exc}")
    if not seen:
        raise ValueError(f"The {kind} download has no yearly rows.")
    if year is not None and year not in seen and not (bad and year > max(seen)):
        raise r.Invalid(f"No figures for {year}. Published: {min(seen)} to {max(seen)}.")
    return out, bad, max(seen)


def answer(args, meta):
    kind = args.command
    options = {"district": DISTRICTS, "age": AGES, "ethnicity": ETHNIC}[kind]
    given = args.district if kind == "district" else args.group
    wanted = r.choose(given, options, "district" if kind == "district" else f"{kind} group") if given else None
    figures = report.newest(meta)
    found = [(f, m) for f in figures if (m := re.fullmatch(TITLES[kind], r.plain(f["title"]))) and len(f["csv"]) == 1]
    if len(found) != 1:
        raise ValueError(f"The {meta['report']} has no single figure of diabetes by {kind}.")
    figure, match = found[0]
    rows = r.fetch_csv(figure["csv"][0], HOST)
    if kind == "district":
        newest = int(match[1])
        results, bad = districts(rows, newest, wanted)
    else:
        results, bad, newest = series(kind, rows, options, args.year, wanted)
    meta.update(latest_data=f"{newest}-12-31", unit=UNIT, figure=f"Figure {figure['figure']}: {figure['title']}", figure_source=figure["source"],
                data_url=figure["csv"][0])
    text = [p for f in figures if "diabetes" in f["title"].lower() for p in f["before"]]
    meta["report_says"] = report.sentences(text, "people in new zealand were living with diabetes", "were living with diabetes in new zealand") or None
    note = BASIS + NOTES[kind] + (" " + meta["edition_warning"] if "edition_warning" in meta else "")
    if r.nztime.now().year - newest > 3:
        meta["stale"] = f"The newest figures are for {newest}."
        note += " STALE: " + meta["stale"]
    return r.finish(meta, results, bad, note)


def parser():
    top = r.Parser(description=__doc__)
    commands = top.add_subparsers(dest="command", required=True)
    for name, text in (("district", "newest age-standardised rate for each district and New Zealand"),
                       ("age", "national rate for each age group, every year from 2014"),
                       ("ethnicity", "national age-standardised rate for each ethnic group, every year from 2014")):
        sub = commands.add_parser(name, help=text, description=text)
        if name == "district":
            sub.add_argument("--district", help="one district, such as Waikato, or National")
        else:
            sub.add_argument("--group", help="one of: " + ", ".join(AGES if name == "age" else ETHNIC))
            sub.add_argument("--year", type=int)
        sub.add_argument("--json", action="store_true", help="machine-readable output")
    return top


def line(row):
    who = row.get("district") or row.get("ethnicity") or f"aged {row['age_group']}"
    return f"{row['year']} {who}: {row['rate_per_1000']} per 1,000 people" + (" (age-standardised)" if row["age_standardised"] else "")


def run(argv):
    return r.run(argv, parser, answer, url=report.INDEX, publisher=OWNER, licence=LICENCE)


def main(argv):
    return r.show(run(argv), line, "--json" in argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
