#!/usr/bin/env python3
"""Read yearly New Zealand abortion service counts from the Ministry of Health's annual reports."""
from datetime import date
import re
import sys

import reader as r
import word

HOST = "www.health.govt.nz"
BASE = "https://" + HOST
SITEMAP = BASE + "/sitemap.xml"
OWNER = "Ministry of Health"
LICENCE = "CC BY 4.0, Ministry of Health"
EARLIEST = 2023  # data year of the first report with these Word tables
NAMES = ["Auckland", "Bay of Plenty", "Canterbury", "Capital and Coast", "Counties Manukau", "Hawke's Bay", "Hutt Valley", "Lakes",
         "MidCentral", "Nelson Marlborough", "Northland", "South Canterbury", "Southern", "Tairāwhiti", "Taranaki", "Waikato",
         "Wairarapa", "Waitematā", "West Coast", "Whanganui"]
DISTRICTS = {n: [n.replace(" and ", " & "), n.replace("MidC", "Mid C"), n + " District"] for n in NAMES}
KEYS = {r.plain(n): n for n in NAMES}
CAPTIONS = {"national": r"number of abortion procedures by (weeks gestation|gestation in weeks) and procedure( type)? (20\d\d)",
            "service": r"number of abortion procedures by district of service 20\d\d (20\d\d)",
            "home": r"number of abortion procedures by procedure type and district of domicile (20\d\d)",
            "channels": r"number and percentage of total (emas|early medical abortions) .* 20\d\d (20\d\d)"}
SHAPES = {"national": [("surgical", "surgical"), ("medical", "medical"), ("total", "total")],
          "home": [("early_medical", "ema"), ("surgical", "surgical"), ("medical_over_10_weeks", r"(later )?medical 10 weeks")]}
CHANNELS = [("national_telehealth", "national telehealth decide"), ("regional_telehealth", "regional telehealth"), ("in_person", "in person")]
BASIS = "Calendar-year counts of abortion procedures. A null with `suppressed` is an S in the report: fewer than 10, hidden for privacy, and not a zero."
NOTES = {
    "national": "All procedures in New Zealand, including telehealth. `medical` includes early medical abortions.",
    "service": "Counted by the district where the service was provided. The national telehealth service (DECIDE) is NOT in these rows: it is in "
               "`national_telehealth_not_in_districts`. The rows and that figure can fall a little short of the national total.",
    "home": "Counted by the district where the person lived (domicile), all services including telehealth. Not the same as where the service was provided.",
    "channels": "Early medical abortions only (up to 10 weeks), by how they were accessed. DECIDE national telehealth began on 1 November 2022, so 2022 is a part year for it."}


def editions(body):
    """Report addresses by the year of the data, newest first. The title year is one later."""
    text = body.decode("utf-8", "replace")
    if "</urlset>" not in text:
        raise ValueError("The sitemap was cut short or is not a sitemap.")
    found = {int(y) - 1: url for url, y in re.findall(
        r"<loc>(" + re.escape(BASE) + r"/publications/abortion-services-[a-z-]*annual-report-(20\d\d))</loc>", text)}
    if not found:
        raise ValueError("No abortion services annual report is listed in the sitemap.")
    return dict(sorted(found.items(), reverse=True))


def report(url, year, meta):
    """The Word tables of one report as {caption: rows}, or None when the page has no Word file."""
    tree = r.html_tree(r.fetch_page(url, HOST))
    title, when = tree.first("h1"), re.search(r"Publication date:? (\d{1,2} \w+ 20\d\d)", tree.text())
    if not title or not re.search(rf"Annual Report {year + 1}\b", title.text()):
        raise ValueError(f"The page at {url} is not the {year + 1} annual report.")
    link = next((a.attrs["href"] for a in tree.all("a") if re.fullmatch(r"/system/files/[\w./%-]+\.docx", a.attrs.get("href", ""))), None)
    if not link:
        return None
    meta.update(source_url=url, document_url=BASE + link, report=title.text())
    try:
        if when:
            meta["published"] = r.long_date(when[1]).isoformat()
    except ValueError:  # a detail only: the counts do not depend on it
        pass
    parts = word.blocks(r.fetch(BASE + link, HOST, most=15_000_000))
    return {text: after for (kind, text), (shape, after) in zip(parts, parts[1:]) if kind == "text" and shape == "table"}


def table(tables, kind, year):
    for caption, rows in tables.items():
        found = re.fullmatch(r"table [\d ]+" + CAPTIONS[kind], r.plain(caption))
        if found and int(found.groups()[-1]) == year and len(rows) > 1:
            return re.match(r"Table \S+?(?=:)", caption)[0], rows
    raise ValueError(f"The report has no readable {kind!r} table for {year}.")


def count(cell):
    """(value, suppressed)"""
    if cell.strip().upper() == "S":
        return None, True
    value = r.number(cell)
    if isinstance(value, float):
        raise ValueError(f"not a count: {cell!r}")
    return value, False


def columns(head, shape):
    """Where each expected column is, by its heading."""
    out = {}
    for key, pattern in shape:
        spots = [i for i, c in enumerate(head) if i and re.fullmatch(pattern, r.plain(c))]
        if len(spots) != 1:
            raise ValueError(f"The {key} column was not found in {head}.")
        out[key] = spots[0]
    return out


def counted(row, places):
    values, hidden = {}, []
    for key, spot in places.items():
        values[key], covered = count(row[spot])
        if covered:
            hidden.append(key)
    return {**values, "suppressed": hidden}


def place(name):
    """The district as listed here, or None when it is not one."""
    return KEYS.get(r.plain(name))


def national(rows, year, _):
    head, last = rows[0], rows[-1]
    if r.plain(last[0]) != "total":
        raise ValueError("The gestation table has no total row.")
    return [{"year": year, "area": "New Zealand", **counted(last, columns(head, SHAPES["national"]))}], []


def home(rows, year, wanted):
    places, out, bad, seen = columns(rows[0], SHAPES["home"]), [], [], set()
    for row in rows[1:]:
        label = r.plain(row[0])
        name = place(row[0]) or {"total": "Total", "not reported": "Not reported"}.get(label)
        try:
            if name is None or name in seen:
                raise ValueError("unknown or repeated district")
            entry = {"year": year, "district_of_domicile": name, "row": "district" if name in NAMES else label.replace(" ", "_"), **counted(row, places)}
        except (ValueError, IndexError) as exc:
            if wanted is None or name in (None, wanted):
                bad.append(f"{row[:1]}: {exc}")
            continue
        seen.add(name)
        if wanted in (None, name):
            out.append(entry)
    return out, bad


def service(rows, year, wanted):
    head = [r.plain(c) for c in rows[0]]
    if head[0] != "district" or head.count(str(year)) != 1:
        raise r.Invalid(f"No district of service figures for {year}. Published: {', '.join(c for c in head[1:])}.")
    spot, out, bad, seen = head.index(str(year)), [], [], set()
    for row in rows[1:]:
        name = place(row[0])
        try:
            if name is None or name in seen:
                raise ValueError("unknown or repeated district")
            value, covered = count(row[spot])
        except (ValueError, IndexError) as exc:
            if wanted is None or name in (None, wanted):
                bad.append(f"{row[:1]} {year}: {exc}")
            continue
        seen.add(name)
        if wanted in (None, name):
            out.append({"year": year, "district_of_service": name, "procedures": value, "suppressed": covered})
    return out, bad


def channels(rows, year, _):
    """Each channel has a number column and a percentage column, under a merged heading."""
    heads = [[r.plain(c) for c in line] for line in rows[:2]]
    out, bad = [], []
    for row in rows[2:]:
        if not re.fullmatch(r"20\d\d", row[0]):
            bad.append(f"{row[0]!r}: not a year")
            continue
        if year is not None and int(row[0]) != year:
            continue
        try:
            entry = {"year": int(row[0])}
            for key, label in (*CHANNELS, ("total", "total")):
                spots = [i for i, c in enumerate(heads[0]) if c == label and heads[1][i] in ("number", "")]
                if len(spots) != 1:
                    raise ValueError(f"column {label!r} not found")
                entry[key] = count(row[spots[0]])[0]
                if key != "total":
                    entry[key + "_percent"] = r.number(row[spots[0] + 1].strip("()% "))
            out.append(entry)
        except (ValueError, IndexError) as exc:
            bad.append(f"{row[0]}: {exc}")
    return out, bad


READ = {"national": national, "service": service, "home": home, "channels": channels}


def answer(args, meta):
    what, district = args.command, None
    if getattr(args, "district", None):
        district = r.choose(args.district, DISTRICTS, "district")
    year = args.year
    listed = editions(r.fetch(SITEMAP, HOST, most=8_000_000))
    newest = next(iter(listed))
    if year is not None and year > newest:
        raise r.Invalid(f"No report covers {year} yet. The newest year is {newest}.")
    own = what in ("national", "home")  # one year per report; the other two tables carry earlier years
    if year is not None and own and (year < EARLIEST or year not in listed):
        raise r.Invalid(f"No figures for {year}. Published: {', '.join(str(y) for y in listed if y >= EARLIEST)}.")
    choices = [year] if year is not None and own else [y for y in listed if y >= EARLIEST][:2]
    for data_year in choices:
        tables = report(listed[data_year], data_year, meta)
        if tables is not None:
            break
        meta["edition_warning"] = f"The report on {data_year} has no Word file, so this skill cannot read it."
    else:
        raise ValueError(meta.get("edition_warning", "No report could be read."))
    if year is not None and year > data_year:
        raise ValueError(meta["edition_warning"])
    label, rows = table(tables, what, data_year)
    meta.update(table=label, latest_data=f"{data_year}-12-31", listed_reports=len(listed))
    pick = year or data_year
    note = BASIS + " " + NOTES[what]
    results, bad = READ[what](rows, year if what == "channels" else pick, district)
    if what == "channels" and year is not None and not results and not bad:
        raise r.Invalid(f"No figures by channel for {year}. Published: {rows[2][0]} to {rows[-1][0]}.")
    if what == "service":
        try:
            by_year = {x["year"]: x["national_telehealth"] for x in channels(table(tables, "channels", data_year)[1], None, None)[0]}
            if pick not in by_year and pick >= 2022:
                raise ValueError(f"no telehealth figure for {pick}")
            meta["national_telehealth_not_in_districts"] = by_year.get(pick)
        except ValueError as exc:
            meta["national_telehealth_not_in_districts"] = None
            bad.append(f"national telehealth total: {exc}")
        if pick < 2022:
            note += " DECIDE had not started in this year."
    if district and not results and not bad:
        note += f" The {what} table for {pick} does not list {district}. The report gives no figure, which is not a zero."
    if year is None and (r.nztime.now().date() - date(data_year, 12, 31)).days > 775:
        meta["stale"] = f"The newest readable report covers {data_year}. A newer one was due."
        note += " STALE: " + meta["stale"]
    if "edition_warning" in meta:
        note += " " + meta["edition_warning"]
    return r.finish(meta, results, bad, note)


def parser():
    top = r.Parser(description=__doc__)
    commands = top.add_subparsers(dest="command", required=True)
    for name, text in (("national", "total procedures for a year, surgical and medical"),
                       ("service", "procedures by the district where the service was provided"),
                       ("home", "procedures by the district where the person lived, by procedure type"),
                       ("channels", "early medical abortions by national telehealth (DECIDE), regional telehealth and in person")):
        sub = commands.add_parser(name, help=text, description=text)
        if name in ("service", "home"):
            sub.add_argument("--district", help="one district, such as Waikato")
        sub.add_argument("--year", type=int, help="calendar year of the data (default: " + ("every year" if name == "channels" else "newest") + ")")
        sub.add_argument("--json", action="store_true", help="machine-readable output")
    return top


def shown(value):
    return "fewer than 10 (suppressed)" if value is None else f"{value:,}"


def line(row):
    if "procedures" in row:
        return f"{row['year']} {row['district_of_service']}: {shown(row['procedures'])} procedures provided"
    if "national_telehealth" in row:
        return f"{row['year']} early medical abortions: " + ", ".join(
            f"{key.replace('_', ' ')} {shown(row[key])} ({row[key + '_percent']}%)" for key, _ in CHANNELS) + f", total {shown(row['total'])}"
    head = row.get("district_of_domicile") or row["area"]
    return f"{row['year']} {head}: " + ", ".join(f"{k.replace('_', ' ')} {shown(v)}" for k, v in row.items()
                                                 if k in {x for s in SHAPES.values() for x, _ in s})


def run(argv):
    return r.run(argv, parser, answer, url=SITEMAP, publisher=OWNER, licence=LICENCE)


def main(argv):
    out = run(argv)
    code = r.show(out, line, "--json" in argv)
    extra = out["meta"].get("national_telehealth_not_in_districts")
    if extra is not None and "--json" not in argv:
        print(f"National telehealth (DECIDE), not in the rows above: {extra:,}")
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
