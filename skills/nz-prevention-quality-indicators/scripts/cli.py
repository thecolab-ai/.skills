#!/usr/bin/env python3
"""Read hospital admission rates by district for 14 conditions from the Commission's prevention quality indicators."""
from datetime import date, timedelta
import re
import sys

import reader as r

HOST = "www.hqsc.govt.nz"
URL = "https://" + HOST + "/assets/resources/Health-Quality-Evaluation/HQSI-Data/body.html"
ABOUT = "https://" + HOST + "/our-data/prevention-quality-indicators/"
OWNER = "Te Tāhū Hauora Health Quality & Safety Commission"
LICENCE = "HQSC copyright: may be reproduced accurately with attribution, not sold or used to promote anything. Provided without warranty of accuracy"
DISTRICTS = {"Auckland": [], "Bay of Plenty": [], "Canterbury": [], "Capital & Coast": ["capital and coast"], "Counties Manukau": ["counties manukau health"],
             "Hawke's Bay": [], "Hutt Valley": [], "Lakes": [], "MidCentral": ["mid central"], "Nelson Marlborough": [], "Northland": [],
             "South Canterbury": [], "Southern": [], "Tairāwhiti": ["hauora tairawhiti"], "Taranaki": [], "Waikato": [], "Wairarapa": [],
             "Waitematā": [], "West Coast": [], "Whanganui": []}
KEYS = {r.plain(n): key for key, names in DISTRICTS.items() for n in (key, *names)}
CODES = {f"PQI{n:02d}" for n in (1, 2, 3, 5, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16)}
EXTRA = {"PQI02": "appendicitis burst", "PQI05": "chronic obstructive pulmonary disease emphysema chronic", "PQI07": "high blood pressure",
         "PQI09": "birthweight babies newborns", "PQI11": "pneumonia", "PQI12": "uti kidney bladder", "PQI13": "chest pain",
         "PQI14": "without complications", "PQI16": "amputations leg foot"}
GENERIC = {"admission", "admissions", "rate", "rates", "hospital", "in", "the", "of", "for", "or", "and", "to"}
NOTE = ("Crude rates by the district where the patient lives: not adjusted for age, so districts with older people tend to show higher rates. Each figure "
        "covers the 12 months to the end of that quarter, so quarters overlap and must never be added. The source calls these measures of care that "
        "could prevent admission, and does not rank districts. A null is a dot in the source, which gives no reason. It is not a zero.")
BIRTHS = (" CAUTION: the low birth weight figures in this source look far too low to be the share of all babies born under 2,500 grams. Say so, and use "
          "maternity statistics for that question.")


def quarter_end(label):
    year, quarter = int(label[:4]), int(label[-1])
    return (date(year + quarter // 4, quarter * 3 % 12 + 1, 1) - timedelta(days=1))


def heading(table):
    """Code, name and definition from the title table that sits above each data table."""
    lines = [row[0] for row in r.grid(table) if row and row[0]]
    match = re.fullmatch(r"PQI ?(\d\d) ?- ?(.+)", lines[0]) if lines else None
    if not match:
        return None
    text = " ".join(lines[1:])
    unit = re.search(r"\bper (1,000|100,000) (.+?),? by rolling 12 months ended in the calendar quarter\.?$", text)
    if not unit:
        return None
    return {"code": "PQI" + match[1], "name": re.sub(r" (Admission )?Rate$", "", match[2]), "definition": text,
            "per": r.number(unit[1]), "population": unit[2].replace(" ,", ",")}


def cell(text):
    return None if text == "." else r.number(text)


def district_row(row, head, per):
    """Rates by quarter plus the newest count. The newest rate must agree with its own count, or the columns have moved."""
    if len(row) != len(head):
        raise ValueError(f"{len(row)} cells under {len(head)} headings")
    rates = {q: cell(c) for q, c in zip(head[1:-2], row[1:-2])}
    count, out_of = cell(row[-2]), cell(row[-1])
    newest = rates[head[-3]]
    if newest is not None and (count is None or not out_of or abs(count / out_of * per - newest) > 0.06):
        raise ValueError(f"the rate {newest} does not match {count} out of {out_of}")
    return rates, count, out_of


def parse(body):
    """Every indicator as {code, name, ..., quarters, rows, bad}, and the tables that could not be read."""
    page = body.decode("cp1252", "replace")
    if "</html>" not in page.lower():
        raise ValueError("The data page was cut short.")
    out, bad, title = {}, [], None
    for table in r.html_tree(page).all("table"):
        found = re.fullmatch(r"Procedure Print: Data Set PQIS\.(PQI\d\d)", table.attrs.get("summary", ""))
        if not found:
            title = heading(table) or title
            continue
        code, info, title, rows = found[1], title, None, r.grid(table)
        head = rows[0] if rows else []
        quarters = [m[1] for c in head[1:-2] if (m := re.fullmatch(r"_(20\d\dQ[1-4])", c))]
        if not info or info["code"] != code or code in out or len(quarters) < 1 or len(quarters) != len(head) - 3 \
                or head[-2:] != [f"_{quarters[-1]}_N", f"_{quarters[-1]}_D"] or quarters != sorted(set(quarters)):
            bad.append((code, f"{code}: its table has a new layout"))
            continue
        head = [head[0], *quarters, "N", "D"]
        entry = {**info, "quarters": quarters, "rows": {}, "bad": []}
        for row in rows[1:]:
            name = KEYS.get(r.plain(row[0])) if row else None
            try:
                if name is None or name in entry["rows"]:
                    raise ValueError("unknown or repeated district")
                entry["rows"][name] = district_row(row, head, info["per"])
            except ValueError as exc:
                entry["bad"].append((name, f"{code} {row[:1]}: {exc}"))
        if not any(n is None for n, _ in entry["bad"]):
            entry["bad"] += [(n, f"{code}: no row for {n}") for n in DISTRICTS if n not in entry["rows"] and n not in {b[0] for b in entry["bad"]}]
        out[code] = entry
    if not out:
        raise ValueError("No indicator tables could be read.")
    bad += [(code, f"{code}: table not found") for code in sorted(CODES - set(out) - {b[0] for b in bad})]
    return out, bad


def pick(value, tables):
    """Codes whose name holds every word asked for: "diabetes" gives four indicators, "heart failure" one."""
    words = [w for w in r.plain(value).split() if w not in GENERIC]
    code = re.fullmatch(r"(?:pqi ?)?0?(\d{1,2})", r.plain(value))
    if code:
        found = [c for c in tables if c == f"PQI{int(code[1]):02d}"]
    else:
        found = [c for c, t in tables.items() if words and set(words) <= set(r.plain(t["name"] + " " + EXTRA.get(c, "")).split())]
    if not found:
        raise r.Invalid(f"Unknown indicator {value!r}. Choose from: " + ", ".join(f"{c} {t['name']}" for c, t in tables.items()) + ".")
    return found


def answer(args, meta):
    what = args.command
    district = r.choose(args.district, DISTRICTS, "district") if getattr(args, "district", None) else None
    asked = getattr(args, "indicator", None)
    if what == "rates" and not (asked or district):
        raise r.Invalid("Give --indicator, --district or both.")
    tables, lost = parse(r.fetch(URL, HOST))
    meta["about_url"] = ABOUT
    try:
        codes = pick(asked, tables) if asked else list(tables)
    except r.Invalid:
        if lost:  # the one asked for may be among those that could not be read
            raise ValueError(f"No readable indicator matches {asked!r}. " + "; ".join(t for _, t in lost)) from None
        raise
    newest = max(tables[code]["quarters"][-1] for code in codes)
    meta["latest_data"] = quarter_end(newest).isoformat()
    bad = [text for _, text in lost]  # shown even for one indicator: "diabetes" could have matched it
    rows = []
    for code in codes:
        t = tables[code]
        base = {"indicator": code, "name": t["name"]}
        if what == "indicators":
            rows.append({**base, "definition": t["definition"], "per": t["per"], "population": t["population"], "first_quarter": t["quarters"][0],
                         "newest_quarter": t["quarters"][-1]})
            continue
        bad += [text for name, text in t["bad"] if name is None or district in (None, name)]
        for name, (rates, count, out_of) in t["rows"].items():
            if district not in (None, name):
                continue
            for quarter in (t["quarters"] if what == "trend" else t["quarters"][-1:]):
                end = quarter_end(quarter)
                row = {**base, "district": name, "quarter": quarter, "period_start": date(end.year - (end.month < 12), end.month % 12 + 1, 1).isoformat(),
                       "period_end": end.isoformat(), "rate": rates[quarter], "per": t["per"], "population": t["population"]}
                if quarter == t["quarters"][-1]:
                    row.update(count=count, out_of=out_of)
                rows.append(row)
    if asked:
        meta["indicators_matched"] = [f"{c} {tables[c]['name']}" for c in codes]
    note = "" if what == "indicators" else NOTE + (BIRTHS if "PQI09" in codes else "")
    old = (r.nztime.now().date() - quarter_end(newest)).days
    note += f" The newest period ended {old} days ago. The page does not say when it was published."
    if old > 500:
        meta["stale"] = f"The newest period ended {old} days ago."
        note += " STALE: this source has stopped updating or is very late."
    return r.finish(meta, rows, bad, note.strip())


def parser():
    top = r.Parser(description=__doc__)
    commands = top.add_subparsers(dest="command", required=True)
    for name, text in (("indicators", "the 14 indicators, with what each one counts"), ("rates", "newest 12-month rates, with counts"),
                       ("trend", "every published rolling 12-month rate")):
        sub = commands.add_parser(name, help=text, description=text)
        if name != "indicators":
            sub.add_argument("--indicator", required=name == "trend", help="a code or words, such as PQI08, 'heart failure' or diabetes")
            sub.add_argument("--district", help="one of the 20 districts, such as Waikato")
        sub.add_argument("--json", action="store_true", help="machine-readable output")
    return top


def line(row):
    if "definition" in row:
        return f"{row['indicator']} {row['name']}: {row['definition']} ({row['first_quarter']} to {row['newest_quarter']})"
    rate = "no figure (dot in the source)" if row["rate"] is None else f"{row['rate']} per {row['per']:,} {row['population']}"
    count = ""
    if row.get("count") is not None:
        denominator = f"out of {row['out_of']:,}" if row["out_of"] is not None else "with denominator unavailable"
        count = f" ({row['count']:,} {denominator})"
    return f"{row['name']}, {row['district']}, 12 months to {row['period_end']}: {rate}{count}"


def run(argv):
    return r.run(argv, parser, answer, url=URL, publisher=OWNER, licence=LICENCE)


def main(argv):
    return r.show(run(argv), line, "--json" in argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
