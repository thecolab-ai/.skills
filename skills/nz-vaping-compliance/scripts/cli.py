#!/usr/bin/env python3
"""Read the Ministry of Health's quarterly vaping and tobacco compliance counts."""
import calendar
from datetime import date
import re
import sys

import reader as r

HOST = "www.health.govt.nz"
BASE = "https://" + HOST
URL = BASE + "/regulation-legislation/vaping-herbal-smoking-and-smokeless-tobacco/compliance-monitoring"
OWNER = "Ministry of Health"
LICENCE = "CC BY 4.0 unless otherwise specified"
MEASURES = {
    "visits": ["compliance visits", "compliance visit", "checks"],
    "controlled-purchases": ["controlled purchase operations", "controlled purchases", "cpo", "cpos"],
    "infringements": ["infringement", "fines"],
}
TITLES = {"visits": ("compliance visit",), "controlled-purchases": ("cpo", "controlled purchase"), "infringements": ("infringement",)}
UNITS = {"visits": "compliance visits", "controlled-purchases": "controlled purchase operations",
         "infringements": "infringements issued under the Smokefree Act"}
QUARTERS = {"Jan-Mar": ["q1", "march quarter", "january to march"], "Apr-Jun": ["q2", "apr-june", "june quarter", "april to june"],
            "Jul-Sep": ["q3", "jul-sept", "september quarter", "july to september"],
            "Oct-Dec": ["q4", "december quarter", "october to december"]}
NOTE = ("National counts of tobacco and vaping enforcement activity by Health New Zealand and the Ministry of Health. Calendar "
        "quarters. The Ministry says earlier numbers can change as records are reconciled. The three measures count different "
        "things, so dividing one by another does not give a compliance rate. A null value is a blank cell: not published, not zero.")


def charts(page):
    """Each measure's download link and printed yearly totals, found by chart title."""
    found, problems = {}, []
    for chart in r.html_tree(page).all("article", cls="chart"):
        title = chart.first(cls="chart__title")
        link = chart.first("a", cls="chart__download-link")
        name = title.text() if title else ""
        keys = [k for k, words in TITLES.items() if any(w in r.plain(name) for w in words)]
        if len(keys) != 1:
            continue
        key = keys[0]
        href = (link.attrs.get("href", "") if link else "").removeprefix(BASE)
        if key in found:  # two charts for one measure: neither can be trusted
            found[key].update(csv=None, totals=[], fault=f"the chart {name!r} is on the page twice")
            continue
        totals = []
        for item in chart.all("li"):
            match = re.fullmatch(r"(20\d\d)( year to date)? ?= ?([\d,]+)", item.text())
            if match:
                totals.append((int(match[1]), bool(match[2]), r.number(match[3])))
            else:
                problems.append(f"{key} yearly total {item.text()!r}")
        good = re.fullmatch(r"/system/files/[\w./%()-]+\.csv", href)
        found[key] = {"csv": BASE + href if good else None, "totals": totals, "fault": f"the chart {name!r} has no CSV download"}
    if not found:
        raise ValueError("No compliance charts were found on the page.")
    return found, problems


def quarters(key, rows):
    """Every quarter in one download. A blank stays unknown and one bad cell does not lose the others."""
    head = rows[0] if rows else []
    if len(head) < 2 or not all(re.fullmatch(r"20\d\d", y) for y in head[1:]) or len(set(head)) != len(head):
        raise ValueError(f"The {key} download no longer has one column per year.")
    out, bad, seen = [], [], set()
    for row in rows[1:]:
        if not any(row):
            continue
        months = [m for m, q in ((1, "jan"), (4, "apr"), (7, "jul"), (10, "oct")) if r.plain(row[0]).startswith(q)]
        if len(months) != 1 or months[0] in seen or len(row) != len(head):
            bad.append((None, None, f"{key} row {row[0]!r}"))
            continue
        seen.add(months[0])
        name = list(QUARTERS)[months[0] // 3]
        for year, cell in zip(map(int, head[1:]), row[1:]):
            try:
                value = r.number(cell) if cell else None
                if isinstance(value, float):
                    raise ValueError("not a count")
            except ValueError:
                bad.append((year, name, f"{key} {name} {year} {cell!r}"))
                continue
            end = date(year, months[0] + 2, calendar.monthrange(year, months[0] + 2)[1])
            out.append({"measure": key, "unit": UNITS[key], "year": year, "quarter": name,
                        "period_start": date(year, months[0], 1).isoformat(), "period_end": end.isoformat(), "value": value})
    bad += [(None, name, f"{key} row {name} is missing") for i, name in enumerate(QUARTERS) if 3 * i + 1 not in seen]
    out.sort(key=lambda x: x["period_start"])
    return out, bad


def answer(args, meta):
    wanted = [r.choose(args.measure, MEASURES, "measure")] if args.measure else list(MEASURES)
    term = r.choose(args.quarter, QUARTERS, "quarter") if getattr(args, "quarter", None) else None
    page = r.fetch_page(URL, HOST)
    found, problems = charts(page)
    changed = r.html_tree(page).first(cls="block--moh-last-changed-date")
    stamp = changed.first("time") if changed else None
    if stamp:
        try:
            meta["page_updated"] = r.long_date(stamp.text()).isoformat()
        except ValueError:  # a detail only: the figures do not depend on it
            pass
    skipped = [f"{key}: chart not on the page" for key in wanted if key not in found]
    if args.command == "totals":
        skipped += [p for p in problems if p.split()[0] in wanted]
        skipped += [f"{k}: " + (found[k]["fault"] if "twice" in found[k]["fault"] else "no yearly totals are printed")
                    for k in wanted if k in found and not found[k]["totals"] and not any(p.split()[0] == k for p in problems)]
        rows = [{"measure": k, "unit": UNITS[k], "year": y, "year_to_date": part, "value": v, "source_url": URL}
                for k in wanted if k in found for y, part, v in found[k]["totals"]]
        years = sorted({x["year"] for x in rows})
        rows = [x for x in rows if args.year in (None, x["year"])]
        if not rows and not skipped:
            raise r.Invalid(f"No totals for {args.year}. Published years: {', '.join(map(str, years))}.") if years else ValueError(
                "No yearly totals are printed on the page.")
        if rows:
            meta["latest_data"] = str(max(x["year"] for x in rows)) + (" year to date" if any(x["year_to_date"] for x in rows) else "")
        return r.finish(meta, rows, skipped, NOTE)
    rows, failure = [], None
    for key in wanted:
        if key not in found:
            continue
        if not found[key]["csv"]:
            skipped.append(f"{key}: {found[key]['fault']}")
            continue
        try:
            got, bad = quarters(key, r.fetch_csv(found[key]["csv"], HOST))
        except (r.nzfetch.FetchError, ValueError) as exc:
            failure = exc
            skipped.append(f"{key}: {exc}")
            continue
        for row in got:
            row["source_url"] = found[key]["csv"]
        rows += got
        skipped += [text for year, name, text in bad if (getattr(args, "year", None) in (None, year) or year is None)
                    and (term in (None, name) or name is None)]
    if not rows and failure:
        raise failure
    known = [x for x in rows if x["value"] is not None]
    if known:
        meta["latest_data"] = max(x["period_end"] for x in known)
        old = (r.nztime.now().date() - date.fromisoformat(meta["latest_data"])).days
        if old > 200:
            meta["stale"] = f"The newest published quarter ended {old} days ago."
    note = NOTE + (" STALE: " + meta["stale"] if "stale" in meta else "")
    if args.command == "latest":
        picked = [max((x for x in known if x["measure"] == key), key=lambda x: x["period_end"], default=None) for key in wanted]
        skipped += [f"{key}: no figure in any quarter" for key, x in zip(wanted, picked)
                    if not x and any(row["measure"] == key for row in rows)]
        return r.finish(meta, [x for x in picked if x], skipped, note)
    years = sorted({x["year"] for x in rows})
    if args.year and years and args.year not in years:
        raise r.Invalid(f"No data for {args.year}. Published years: {', '.join(map(str, years))}.")
    picked = [x for x in rows if args.year in (None, x["year"]) and term in (None, x["quarter"])]
    return r.finish(meta, picked, skipped, note, listed=len(rows))


def parser():
    top = r.Parser(description=__doc__)
    commands = top.add_subparsers(dest="command", required=True)
    for name, text in (("latest", "newest published quarter for each measure"), ("quarters", "every published quarter, with filters"),
                       ("totals", "calendar-year totals as printed on the page")):
        sub = commands.add_parser(name, help=text, description=text)
        sub.add_argument("--measure", help="visits, controlled-purchases or infringements")
        if name != "latest":
            sub.add_argument("--year", type=int, help="calendar year, such as 2026")
        if name == "quarters":
            sub.add_argument("--quarter", help="Jan-Mar, Apr-Jun, Jul-Sep, Oct-Dec or Q1 to Q4 (calendar quarters)")
        sub.add_argument("--json", action="store_true", help="machine-readable output")
    return top


def line(row):
    value = "no figure published for" if row["value"] is None else f"{row['value']:,}"
    if "quarter" in row:
        return f"{row['quarter']} {row['year']}: {value} {row['unit']}"
    return f"{row['year']}{' year to date' if row['year_to_date'] else ''}: {value} {row['unit']}"


def run(argv):
    return r.run(argv, parser, answer, url=URL, publisher=OWNER, licence=LICENCE)


def main(argv):
    return r.show(run(argv), line, "--json" in argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
