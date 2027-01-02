#!/usr/bin/env python3
"""Read national breast, bowel and cervical screening coverage from the newest Health and Independence Report."""
from datetime import datetime
from decimal import Decimal, InvalidOperation
import re
import sys

import reader as r
import report

HOST = report.HOST
OWNER = "Ministry of Health"
LICENCE = "CC BY 4.0 unless otherwise specified"
PROGRAMMES = {"breast": ["breast screening", "breastscreen", "mammogram", "mammograms"],
              "bowel": ["bowel screening", "colorectal"],
              "cervical": ["cervical screening", "cervix", "smear", "smears", "hpv"]}
GROUPS = {"Total": ["all", "everyone", "national", "overall"], "Māori": [], "Pacific peoples": ["pacific", "pasifika"],
          "Asian peoples": ["asian"], "European/Other": ["european", "other", "pakeha", "european other"]}
NOTE = ("National figures only, by prioritised ethnicity. The three programmes measure different things over different periods, so do not "
        "rank them against each other. Earlier years are revised between reports, so take a trend from one report only.")


def as_at(text, year):
    """The month the report gives for its newest figure, or None when it does not say."""
    found = {m for m in re.findall(rf"(?:As of|In) ((?:{report.MONTHS}) {year}),", text)}
    return datetime.strptime(found.pop(), "%B %Y").strftime("%Y-%m") if len(found) == 1 else None


def series(key, figure, rows):
    """One programme's rows. Fractions become percentages exactly. A bad cell is named and left out."""
    head = [r.tidy(c) for c in rows[0]] if rows else []
    if len(head) < 2 or head[0] != "Year" or len(set(head)) != len(head) or "Total" not in head:
        raise ValueError(f"The {key} download no longer has a Year and a Total column.")
    out, bad, seen = [], [], set()
    for cells in rows[1:]:
        if not any(cells):
            continue
        if len(cells) != len(head) or not re.fullmatch(r"20\d\d", cells[0]) or cells[0] in seen:
            bad.append((None, None, f"{key} row {' '.join(cells)!r}"))
            continue
        seen.add(cells[0])
        for group, cell in zip(head[1:], cells[1:]):
            try:
                share = Decimal(cell)
                if not re.fullmatch(r"[01](\.\d+)?", cell) or share > 1:
                    raise ValueError(cell)
            except (InvalidOperation, ValueError):
                bad.append((int(cells[0]), group, f"{key} {cells[0]} {group} {cell!r}"))
                continue
            out.append({"programme": key, "year": int(cells[0]), "as_at": None, "group": group, "percent": float(share * 100),
                        "measure": figure["title"], "data_from": figure["source"], "source_url": figure["csv"][0]})
    if not out:
        raise ValueError(f"The {key} download has no readable figures.")
    return out, bad


def answer(args, meta):
    wanted = [r.choose(args.programme, PROGRAMMES, "programme")] if args.programme else list(PROGRAMMES)
    group = None if not args.group else r.choose(args.group, GROUPS, "group")
    figures = report.newest(meta)
    rows, skipped, failure, meta["programmes"] = [], [], None, []
    for key in wanted:
        match = [f for f in figures if re.match(rf"{key} screening (coverage|participation)\b", r.plain(f["title"]))]
        if len(match) != 1 or len(match[0]["csv"]) != 1:
            skipped.append(f"{key}: no single coverage figure in the {meta['report']}")
            continue
        figure = match[0]
        try:
            got, bad = series(key, figure, r.fetch_csv(figure["csv"][0], HOST))
        except (r.nzfetch.FetchError, ValueError) as exc:
            failure = exc
            skipped.append(f"{key}: {exc}")
            continue
        if group and group not in {x["group"] for x in got} | {n for _, n, _ in bad}:
            skipped.append(f"{key}: the download has no {group} column")
            continue
        newest = max(x["year"] for x in got)
        month = as_at(" ".join(figure["before"]), newest)
        for row in got:
            row["as_at"] = month if row["year"] == newest else None
        meta["programmes"].append({"programme": key, "newest_year": newest, "as_at": month, "first_year": min(x["year"] for x in got),
                                   "report_says": report.sentences(figure["before"], "defined as", "target", "eligib", "aged", "every two years", "interval")})
        chosen = [newest] if args.command == "latest" else [y for y in range(2000, 2100) if args.year in (None, y)]
        rows += [x for x in got if x["year"] in chosen and group in (None, x["group"])]
        skipped += [text for year, name, text in bad if (year is None or year in chosen or year > newest) and (name is None or group in (None, name))]
    if failure and not meta["programmes"]:
        raise failure
    if not rows and not skipped:
        spans = "; ".join(f"{p['programme']} {p['first_year']} to {p['newest_year']}" for p in meta["programmes"])
        raise r.Invalid(f"No figures for {args.year}. Published: {spans}.")
    ends = [p["as_at"] or str(p["newest_year"]) for p in meta["programmes"]]
    if ends:
        meta["latest_data"] = max(ends)
        if len(set(ends)) > 1:
            meta["latest_data_varies"] = True
    note = NOTE + (" " + meta["edition_warning"] if "edition_warning" in meta else "")
    if args.command == "history" and args.year:
        absent = [f"{p['programme']} ({p['first_year']} to {p['newest_year']})" for p in meta["programmes"]
                  if args.year not in range(p["first_year"], p["newest_year"] + 1)]
        note += f" No {args.year} figure is published for: {'; '.join(absent)}." if absent else ""
    if ends and r.nztime.now().year - int(max(ends)[:4]) > 2:
        note += f" STALE: the newest figures are from {max(ends)}."
    return r.finish(meta, rows, skipped, note)


def parser():
    top = r.Parser(description=__doc__)
    commands = top.add_subparsers(dest="command", required=True)
    for name, text in (("latest", "newest figure for each programme and population group"),
                       ("history", "every year in the newest report")):
        sub = commands.add_parser(name, help=text, description=text)
        sub.add_argument("--programme", help="breast, bowel or cervical (default: all three)")
        sub.add_argument("--group", help="Total, Māori, Pacific peoples, Asian peoples or European/Other (default: all)")
        if name == "history":
            sub.add_argument("--year", type=int)
        sub.add_argument("--json", action="store_true", help="machine-readable output")
    return top


def line(row):
    return f"{row['programme']} {row['as_at'] or row['year']} {row['group']}: {row['percent']:.1f}% ({row['measure']})"


def run(argv):
    return r.run(argv, parser, answer, url=report.INDEX, publisher=OWNER, licence=LICENCE)


def main(argv):
    return r.show(run(argv), line, "--json" in argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
