#!/usr/bin/env python3
"""Inland Revenue's livestock values for tax: national average market values and national standard costs."""
from __future__ import annotations

import html
import re
from datetime import datetime, timedelta, timezone

from source import Answer, Parser, SkillError, fetch, remember, run

BASE = "https://www.taxtechnical.ird.govt.nz/determinations/livestock"
HOSTS = ("www.taxtechnical.ird.govt.nz",)
PUBLISHER = "Inland Revenue"
LICENCE = "No copyright in New Zealand secondary legislation (Inland Revenue's copyright page: www.ird.govt.nz/about-this-site/conditions-of-use/copyright)"
FIRST_YEAR = 2012
DAY = 86400
MARKET, COST = "national average market value", "national standard cost"
TYPES = ("sheep", "beef cattle", "dairy cattle", "deer", "goats", "pigs")
# A class with a blank value is a missing figure, not a breed heading.
CLASS = re.compile(r"(?:rising|mixed|breeding|two-tooth|ewe|ram|bucks|does|weaners|growing|purchased|other dairy goats)\b", re.I)
HEADINGS = {
    MARKET: ("Average Market Value per Head $", "National Standard Cost $"),  # Inland Revenue misprinted the 2026 heading
    COST: ("National Standard Cost $",),
}
NOTES = {
    MARKET: ("TAX VALUE, NOT A SALE PRICE. National average value per head at 30 April, set for valuing stock under the herd scheme.",
             "Inland Revenue says it assumes good quality on-farm capital stock, and that values may not match a region or a real sale. Do not use it as a price guide."),
    COST: ("TAX VALUE, NOT A SALE PRICE. An average cost of breeding, rearing and growing stock, set for the national standard cost scheme.",
           "Each figure is for that year of growth only: the rising two-year cost is added to the rising one-year cost.",
           "Do not use it as a price guide or as the cost of production on a real farm."),
}


def words(fragment: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragment)).split())


def simple(value: str) -> str:
    """Compare class names across years, including the source's own misprints."""
    text = " ".join(re.sub(r"[^a-z0-9]+", " ", value.lower()).split())
    for wrong, right in ((r"\bstage\b", "stags"), (r"\bon breeding\b", "non breeding"), (r"\bmixed aged\b", "mixed age"),
                         (r"\b1 year\b", "one year"), (r"\b2 year\b", "two year"), (r"\b3 year\b", "three year")):
        text = re.sub(wrong, right, text)
    return text


def address(measure: str, year: int) -> str:
    if measure == MARKET:
        return f"{BASE}/average-market-value/" + (f"namv-{year}" if year >= 2020 else f"national-average-market-values-of-specified-livestock-determination-{year}")
    return f"{BASE}/standard-costs/" + (f"nsc-{year}" if year >= 2021 else f"national-standard-costs-for-specified-livestock-determination-{year}")


def parse(page: str, measure: str, year: int) -> dict:
    title = words((re.search(r"<h1.*?</h1>", page, re.S) or [""])[0])
    kind = "average market values" if measure == MARKET else "standard costs"
    if kind not in title.lower() or not title.endswith(f"{'Determination' if 'Determination' in title else 'determination'} {year}"):
        raise SkillError(6, f"source format changed: expected the {year} determination, found {title!r}")
    tables = [[[words(c) for c in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", row, re.S)] for row in re.findall(r"<tr.*?</tr>", table, re.S)]
              for table in re.findall(r"<table.*?</table>", page, re.S)]
    found = [t for t in tables if t and len(t[0]) == 3 and t[0][1] in ("Classes of Livestock", "Category of Livestock")]
    if len(found) != 1:
        raise SkillError(6, "source format changed: the livestock table was not found")
    rows = found[0]
    heading = rows[0][2]
    if len(rows) > 1 and rows[1][:2] == ["", ""] and rows[1][2:] == ["$"]:
        heading += " $"
        rows = rows[1:]
    if heading not in HEADINGS[measure]:
        raise SkillError(6, f"source format changed: unexpected value heading {heading!r}")
    out, stock, group = [], None, None
    for row in rows[1:]:
        first, label, value = (row + ["", ""])[:3]
        if len(row) > 3:
            raise SkillError(6, "source format changed: the livestock table has extra columns")
        if first and simple(first).startswith(TYPES):
            stock, group = first, None
        elif first:
            group = first.rstrip(":")  # pages before 2020 put breed groups in the first column
        if not label:
            if value:
                raise SkillError(6, f"source format changed: a value has no class name after {stock}")
            continue
        if not value and not CLASS.match(label):
            group = label.rstrip(":")
            continue
        if (value and not re.fullmatch(r"\d{1,3}(?:,?\d{3})*\.\d{2}", value)) or stock is None:
            raise SkillError(6, f"source format changed: unexpected value {value!r} for {label!r}")
        out.append({"livestock": stock, "group": group, "class": label, "value": float(value.replace(",", "")) if value else None, "unit": "NZ dollars per head",
                    "measure": measure, "determination_year": year})
    missing = [t for t in TYPES if not any(simple(r["livestock"]).startswith(t) for r in out)]
    keys = {(r["livestock"], r["group"], r["class"]) for r in out}
    if missing or len(keys) != len(out):
        raise SkillError(6, f"source format changed: the table repeats a class or has no {', '.join(missing) or 'clear grouping'}")
    income = re.search(r"for the (\d{4})\D{1,3}(?:\d{2})?(\d{2}) income year", words(page))
    if not income or int(income[1]) != year - 1 or int(income[2]) != year % 100:
        raise SkillError(6, f"source format changed: the {year} determination does not state its income year")
    for row in out:
        row["income_year"] = f"{income[1]}-{income[2]}"
    made = re.search(r"Date made</t[dh]>\s*<td[^>]*>(.*?)</td>", page, re.S)
    return {"rows": out, "title": title, "date_made": words(made[1]) if made else None, "misprint": measure == MARKET and heading == HEADINGS[MARKET][1]}


def nz_year() -> int:
    return (datetime.now(timezone.utc) + timedelta(hours=12)).year


def load(measure: str, year: int) -> tuple:
    url = address(measure, year)
    page = fetch(url, hosts=HOSTS, accept="text/html", cache_key=url, max_age=DAY)
    data = parse(page.body.decode("utf-8", "replace"), measure, year)
    remember(url, page)
    return data, url, page.retrieved_at


def unpublished(error: SkillError) -> bool:
    return error.code == 5 and "HTTP 404" in str(error)


def latest(measure: str) -> tuple:
    """This year's determination may not be out yet, so step back one year if needed."""
    year = nz_year()
    try:
        return (*load(measure, year), ())
    except SkillError as error:
        if not unpublished(error):
            raise
    return (*load(measure, year - 1), (f"No {year} determination was found, so these are the {year - 1} figures.",))


def check_year(year: int) -> None:
    if not FIRST_YEAR <= year <= nz_year():
        raise SkillError(2, f"years run from {FIRST_YEAR} to {nz_year()}")


def filtered(rows: list, stock: str | None, text: str | None) -> list:
    if stock:
        rows = [r for r in rows if simple(r["livestock"]).startswith(stock)]
    if text:
        wanted = simple(text)
        rows = [r for r in rows if wanted and wanted in simple(f"{r['group'] or ''} {r['class']}")]
    return rows


def blank_note(rows: list) -> tuple:
    """A class can be listed without a figure."""
    blank = [f"{r['class']} ({r['determination_year']})" for r in rows if r["value"] is None]
    return (f"PARTIAL: Inland Revenue's page lists these with no figure: {'; '.join(blank)}. That is not a value of zero.",) if blank else ()


def cmd_values(args) -> Answer:
    measure = COST if args.command == "costs" else MARKET
    if args.year is None:
        data, url, retrieved, notes = latest(measure)
    else:
        check_year(args.year)
        try:
            data, url, retrieved = load(measure, args.year)
        except SkillError as error:
            raise SkillError(2, f"Inland Revenue has not published a {args.year} determination at {address(measure, args.year)}") if unpublished(error) else error
        notes = ()
    rows = filtered(data["rows"], args.type, args.name)
    if not rows:
        raise SkillError(2, f"no class matches. Classes: {'; '.join(dict.fromkeys(r['class'] for r in filtered(data['rows'], args.type, None)))}")
    blank = blank_note(rows)
    notes = blank + NOTES[measure] + notes
    if data["misprint"]:
        notes += ("Inland Revenue's page heads this column 'National Standard Cost', but the determination sets national average market values.",)
    return Answer(rows, url, retrieved, f"{rows[0]['determination_year']} determination" + (f", made {data['date_made']}" if data["date_made"] else ""), notes,
                  {"determination": data["title"], "total_matches": len(rows), "complete": not blank})


def cmd_history(args) -> Answer:
    measure = COST if args.costs else MARKET
    end = args.end or nz_year()
    start = args.start or max(FIRST_YEAR, end - 4)
    check_year(start)
    check_year(end)
    if end < start:
        raise SkillError(2, "--to must not be before --from")
    results, missing, retrieved, url = [], [], None, address(measure, end)
    for year in range(start, end + 1):
        try:
            data, source, got = load(measure, year)
        except SkillError as error:
            if not unpublished(error):
                raise
            missing.append(year)
            continue
        rows = filtered(data["rows"], args.type, args.name)
        if not rows:
            missing.append(year)
        retrieved, url = min(filter(None, (retrieved, got))), source
        results += [{**r, "source_url": source} for r in rows]
    if not results:
        raise SkillError(2, f"no class matches {args.name!r} in those years. Run `values` or `costs` to see class names.")
    blank = blank_note(results)
    notes = blank + NOTES[measure]
    if missing:
        notes = (f"PARTIAL: no matching figure for {', '.join(map(str, missing))}.",) + notes
    if len({(r["livestock"], r["group"], simple(r["class"])) for r in results}) > 1:
        notes += ("More than one class or breed group matches. Compare like with like, or narrow it with --type.",)
    return Answer(results, url, retrieved, f"{max(r['determination_year'] for r in results)} determination", notes, {"years_requested": end - start + 1, "complete": not missing and not blank})


def build() -> Parser:
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    def add(name: str, handler, text: str) -> Parser:
        command = sub.add_parser(name, help=text, description=text)
        command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
        command.add_argument("--type", choices=TYPES)
        command.set_defaults(run=handler)
        return command

    for name, text in (("values", "national average market values, for the herd scheme"), ("costs", "national standard costs, for the national standard cost scheme")):
        command = add(name, cmd_values, text)
        command.add_argument("--year", type=int, help="determination year (default: latest)")
        command.add_argument("--class", dest="name", help="part of a class or breed name")
    command = add("history", cmd_history, "one class over several years")
    command.add_argument("--class", dest="name", required=True, help="part of a class or breed name, such as 'mixed-age ewes'")
    command.add_argument("--from", dest="start", type=int)
    command.add_argument("--to", dest="end", type=int)
    command.add_argument("--costs", action="store_true", help="use national standard costs instead of market values")
    return parser


def main(argv: list | None = None) -> int:
    return run(build(), BASE, PUBLISHER, LICENCE, argv)


if __name__ == "__main__":
    raise SystemExit(main())
