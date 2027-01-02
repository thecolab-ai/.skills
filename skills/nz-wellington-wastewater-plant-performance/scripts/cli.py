#!/usr/bin/env python3
"""Read the operator's latest monthly report for each metropolitan Wellington wastewater treatment plant."""
import re
import sys
from datetime import date, datetime

from answer import Changed, Invalid, Parser, fold, main as run, need, nzfetch, skips
from dom import blocks, inside, one, read, text
from nztime import NZ

HOST = "www.tiakiwai.co.nz"
INDEX = "https://www.tiakiwai.co.nz/water-networks/topic/wastewater-2/wastewater-treatment-plants"
SOURCE = {
    "source_url": INDEX,
    "publisher": "Tiaki Wai (formerly Wellington Water)",
    "licence": "© Tiaki Wai. Personal, informational or non-commercial use, with source and copyright acknowledged: "
               "https://www.tiakiwai.co.nz/about-us/who-we-are/terms-and-conditions",
}
PLANTS = {"Moa Point": "moa-point", "Porirua": "porirua", "Seaview": "seaview", "Western": "western"}
OTHER_NAMES = {"karori": "Western", "hutt": "Seaview", "lower hutt": "Seaview", "hutt valley": "Seaview", "titahi bay": "Porirua", "wellington": None}
FIELDS = {"commentary": "commentary", "discharges": "discharges", "odour complaints": "odour_complaints",
          "items of significance": "items_of_significance"}
SCOPE = ("The operator's own monthly statements, copied word for word. The rating and the discharge statement are separate: a plant can be "
         "rated compliant and still report an unauthorised discharge. Sewer network overflows are reported elsewhere.")


def link(plant):
    return f"{INDEX}/{PLANTS[plant]}-wastewater-treatment-plant"


def report(markup, plant, today):
    page = read(markup, title=f"{plant} Wastewater Treatment Plant")
    items = [item for item in page.find(".e-accordion__item")
             if [fold(text(head)) for head in inside(item, cls="e-accordion__item-title")] == ["plant performance"]]
    body = one(inside(one(items, "Plant performance section"), cls="e-accordion__item-content"), "Plant performance text")
    bold = {fold(line).rstrip(":").strip() for node in inside(body) if node.tag in ("strong", "b", "h4", "h5") for line in blocks(node)}
    row = {"plant": f"{plant} Wastewater Treatment Plant", "reporting_month": None, "published_rating": None,
           **{field: [] for field in FIELDS.values()}, "other_sections": {}, "report_url": link(plant)}
    section = None
    for line in blocks(body):
        rating = re.fullmatch(r"current status\s*:\s*(.+)", line, re.I)
        period = re.fullmatch(r"period\s*:\s*(.+)", line, re.I)
        name = fold(line).rstrip(":").strip()
        if rating:
            need(row["published_rating"] is None, "two ratings are given")
            row["published_rating"] = rating[1]
        elif period:
            need(row["reporting_month"] is None, "two reporting months are given")
            row["reporting_month"] = datetime.strptime(period[1], "%B %Y").strftime("%Y-%m")
        elif name in FIELDS:
            section = row[FIELDS[name]]
        elif name in bold and len(line) < 60:
            section = row["other_sections"].setdefault(line.rstrip(":").strip(), [])
        elif not fold(line).startswith("read all the"):
            need(section is not None, f"text stands outside any heading: {line[:60]!r}")
            section.append(line)
    need(row["reporting_month"], "no reporting month is given")
    need(row["reporting_month"] <= today.isoformat()[:7], "the reporting month is in the future")
    need(row["published_rating"], "no rating is given")
    missing = [field for field in FIELDS.values() if not row[field]]
    need(len(missing) < len(FIELDS), "the report has no text")
    row["not_stated"] = missing
    return row


def pick(name):
    wanted = re.sub(r"\s*(wastewater treatment plant|wwtp|treatment plant|plant)$", "", fold(name))
    found = [plant for plant in PLANTS if fold(plant) == wanted] or [OTHER_NAMES.get(wanted)]
    if not found[0]:
        raise Invalid(f"No plant is called {name!r} here. Choose from: {'; '.join(PLANTS)}")
    return found


def work(args):
    today = datetime.now(NZ).date()
    chosen = pick(args.plant) if args.plant else list(PLANTS)
    rows, skipped, failures = [], [], []
    for plant in chosen:
        try:
            rows.append(report(nzfetch.fetch_text(link(plant), allowed_hosts={HOST}, timeout=30, same_page=True), plant, today))
        except (nzfetch.FetchError, ValueError) as exc:
            skipped.append({"record": f"{plant} ({link(plant)})", "reason": str(exc)})
            failures.append(exc)
    if not rows:
        blocked = [exc for exc in failures if isinstance(exc, nzfetch.FetchError)]
        raise blocked[0] if blocked else Changed("; ".join(f"{item['record']}: {item['reason']}" for item in skipped))
    newest = max(row["reporting_month"] for row in rows)
    meta = {"latest_data": newest, "scope": SCOPE, **skips(skipped),
            "notes": [f"These statements are for {', '.join(sorted({row['reporting_month'] for row in rows}))}, not today."]}
    if len(chosen) == 1:
        meta["source_url"] = link(chosen[0])
    for row in rows:
        year, month = map(int, row["reporting_month"].split("-"))
        if (today - date(year, month, 1)).days > 153:
            meta["notes"].append(f"The {row['plant']} report is over four months old. The page may not have been updated.")
        if row["not_stated"]:
            meta["notes"].append(f"The {row['plant']} report gives no text for: {', '.join(row['not_stated']).replace('_', ' ')}.")
    return rows, meta


def line(row):
    parts = [f"{row['plant']}, {row['reporting_month']}: {row['published_rating']}"]
    for field in FIELDS.values():
        parts.append(f"  {field.replace('_', ' ').capitalize()}: {' '.join(row[field]) or 'nothing stated'}")
    parts += [f"  {name}: {' '.join(lines)}" for name, lines in row["other_sections"].items()]
    return "\n".join([*parts, f"  {row['report_url']}"])


def parser():
    top = Parser(description=__doc__)
    sub = top.add_subparsers(dest="command", required=True)
    one_command = sub.add_parser("report", help="the latest published monthly report for one plant or all four")
    one_command.add_argument("--plant", help="Moa Point, Porirua, Seaview or Western (Karori). Leave out for all four")
    one_command.add_argument("--json", action="store_true", help="machine-readable output")
    return top


def main(argv):
    return run(argv, parser(), work, line, SOURCE)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
