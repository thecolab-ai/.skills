#!/usr/bin/env python3
"""Forest area, harvest, log and timber exports, and the official default carbon stock tables."""
from __future__ import annotations

import html
import json
import re
import xml.etree.ElementTree as ET
from datetime import date, timedelta
from pathlib import Path

from source import Answer, Parser, SkillError, fetch, positive, remember, run
from workbook import WorkbookError, read_sheet

SITE = "https://www.canopy.govt.nz"
PAGES = f"{SITE}/resources-and-insights/"
REGULATION = "https://www.legislation.govt.nz/secondary-legislation/pco-drafted/2022/266/en/latest.xml/"
HOSTS = ("www.canopy.govt.nz", "www.legislation.govt.nz")
PUBLISHER = "Ministry for Primary Industries"
LICENCE = "CC BY 4.0 unless stated otherwise (terms: www.mpi.govt.nz/about-this-site/mpi-copyright)"
LAW_LICENCE = "No copyright exists in New Zealand regulations (Copyright Act 1994, section 27)"
BUNDLED = Path(__file__).resolve().parents[1] / "references" / "schedule-4.json"
DAY = 86400

SPECIES = {"all": ("Table 10", "all species"), "radiata": ("Table 11", "radiata pine"), "douglas-fir": ("Table 12", "Douglas-fir"),
           "cypress": ("Table 13", "cypress species"), "other-softwoods": ("Table 14", "other softwoods"),
           "eucalypts": ("Table 15", "eucalypts"), "other-hardwoods": ("Table 16", "other hardwoods")}
AGES = ["1-5", "6-10", "11-15", "16-20", "21-25", "26-30", "31-35", "36-40", "41-50", "51-60", "61-80", "Total"]
EXPORTS = {("logs", "country"): ("Logs x COD", "Log Exports by Country"), ("logs", "port"): ("Logs x POL", "Log Exports by NZ Port"),
           ("sawn-timber", "country"): ("Sawn Timber x COD", "Sawn Timber Exports by Country"),
           ("sawn-timber", "port"): ("Sawn Timber x POL", "Sawn Timber Exports by Port")}
HARVEST = {3: "saw_logs", 4: "peeler_logs", 5: "small_logs", 6: "pulp_logs", 7: "export_chips", 8: "export_logs", 9: "total_indigenous",
           10: "saw_logs", 12: "peeler_logs", 13: "small_logs", 14: "pulp_logs", 15: "export_chips", 16: "export_logs", 17: "total_planted", 19: "total"}
HARVEST_HEADINGS = {3: "Saw logs", 4: "Peeler logs", 5: "Small logs", 6: "Pulp logs", 7: "Export chips", 8: "Export logs", 9: "Total indigenous forest removals",
                    10: "Saw logs", 12: "Peeler logs", 13: "Small logs", 14: "Pulp logs", 15: "Export chips", 16: "Export logs",
                    17: "Total planted production forest removals", 19: "Total Removals"}
FORESTS = {"radiata": "Pinus radiata", "douglas-fir": "Douglas fir", "exotic-softwoods": "Exotic softwoods",
           "exotic-hardwoods": "Exotic hardwoods", "indigenous": "Indigenous forest"}
REGIONS = {"Ak": "Auckland", "W/T": "Waikato/Taupo", "BOP": "Bay of Plenty", "Gis": "Gisborne", "H/SNI": "Hawke’s Bay/Southern North Island",
           "N/M": "Nelson/Marlborough", "C/W": "Canterbury/West Coast", "O": "Otago", "S": "Southland"}


def simple(value: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9]+", " ", value.lower().replace("’", "").replace("'", "")).split())


def amount(value, places: int = 3) -> float | int | None:
    """Turn a cell into a number. A dash is the source's symbol for nil; '..' and 'C' are not numbers."""
    if value is None or value in ("..", "C"):
        return None
    if value == "-":
        return 0
    if not isinstance(value, float):
        raise SkillError(6, f"source format changed: expected a number but found {value!r}")
    rounded = round(value, places)
    return int(rounded) if rounded == int(rounded) else rounded


def link(page_name: str, pattern: str, what: str) -> str:
    """Find a download on its Canopy page, because file names change each quarter."""
    page = fetch(PAGES + page_name, hosts=HOSTS, accept="text/html").body.decode("utf-8", "replace")
    found = sorted({html.unescape(u) for u in re.findall(r'href="(/assets/content-blocks/downloads/[^"]+\.xlsx)"', page) if re.search(pattern, u, re.I)})
    if len(found) != 1:
        raise SkillError(6, f"source format changed: expected one {what} file on {PAGES + page_name}, found {len(found)}")
    return SITE + found[0]


def sheet(url: str, name: str) -> tuple:
    page = fetch(url, hosts=HOSTS, cache_key=url, max_age=DAY, timeout=90)
    try:
        rows = read_sheet(page.body, name)
    except WorkbookError as exc:
        raise SkillError(6, f"source format changed: {exc}") from exc
    remember(url, page)
    return rows, page.retrieved_at


def disagrees(parts: list, whole, slack: float) -> bool:
    """Do these parts contradict their total? With one missing, the rest can fall short of it but never pass it."""
    if whole is None:
        return False
    over = sum(p or 0 for p in parts) - whole
    return over > slack or (None not in parts and -over > slack)


def title_of(rows: dict) -> str:
    return next((str(v) for r in sorted(rows)[:3] for v in rows[r].values()), "")


def parse_area(rows: dict, words: str) -> tuple:
    title = title_of(rows)
    match = re.search(r"Area planted in (.+?) by territorial authority, as at 1 April (\d{4})", title)
    head = next((r for r in rows if rows[r].get(2) == "Territorial Authority"), None)
    if not match or match[1].lower() != words.lower() or head is None:
        raise SkillError(6, f"source format changed: unexpected forest area table {title!r}")
    if [rows[head].get(c) for c in range(3, 15)] != AGES:
        raise SkillError(6, "source format changed: unexpected age classes in the forest area table")
    out, region = [], None
    for r in sorted(k for k in rows if k > head):
        label, cells = rows[r].get(2), rows[r]
        if not label:
            if any(cells.get(c) is not None for c in range(3, 15)):
                raise SkillError(6, "source format changed: a row of forest area figures has no name")
            continue
        if len(cells) == 1:
            # A heading is a region, which runs to its own total. A district or total row with no figures looks the same.
            if region is not None or label.endswith((" District", " City", " total")):
                raise SkillError(6, f"source format changed: {label} has no figures")
            region = label
            continue
        values = [cells.get(c) for c in range(3, 15)]
        if None in values:
            raise SkillError(6, f"source format changed: {label} has a blank cell")
        level = {"Region total": "wood supply region", "North Island total": "island", "South Island total": "island", "New Zealand total": "country"}.get(label, "district")
        record = {"area": region if label == "Region total" else label.removesuffix(" total"), "level": level,
                  "wood_supply_region": region if level in ("district", "wood supply region") else None,
                  "total": amount(values[-1]), "by_age_class_years": {age: amount(v) for age, v in zip(AGES[:-1], values)},
                  "withheld_age_classes": [age for age, v in zip(AGES, values) if v == "C"],
                  "missing_age_classes": [age for age, v in zip(AGES, values) if v == ".."], "unit": "hectares"}
        if record["area"] is None or (level == "district" and region is None) or (level in ("island", "country") and region is not None):
            raise SkillError(6, f"source format changed: {label} is not where it was in the forest area table")
        if level == "wood supply region":
            region = None
        out.append(record)
        if level == "country":
            break
    islands, regions = ([r["total"] for r in out if r["level"] == level] for level in ("island", "wood supply region"))
    found = bool(out) and out[-1]["level"] == "country"
    whole = out[-1]["total"] if found else None
    # Any total can be missing or withheld: compare only what is there. The source's own regional totals can be out by several percent for minor species.
    gap = None if whole is None or None in regions else whole - sum(regions)
    wrong = disagrees(islands, whole, 5) or (whole is not None and (sum(r or 0 for r in regions) - whole > 10 or (gap or 0) > whole * 0.1))
    if not found or len(islands) != 2 or len(regions) != 9 or wrong:
        raise SkillError(6, "the regional forest areas do not add up to the New Zealand total, so the table was not read reliably")
    return out, f"{match[2]}-04-01", gap


def cmd_area(args) -> Answer:
    page = "national-exotic-forest-description-report"
    listing = fetch(PAGES + page, hosts=HOSTS, accept="text/html").body.decode("utf-8", "replace")
    editions = {int(y): SITE + u for u, y in re.findall(r'href="(/assets/content-blocks/downloads/(\d{4})-NEFD[^"]*tables[^"]*\.xlsx)"', listing)}
    if not editions:
        raise SkillError(6, "source format changed: no forest description tables are listed")
    year = args.edition or max(editions)
    if year not in editions:
        raise SkillError(2, f"no {year} edition with this layout. Editions: {', '.join(map(str, sorted(editions)))}")
    name, words = SPECIES[args.species]
    rows, retrieved = sheet(editions[year], name)
    records, as_at, gap = parse_area(rows, words)
    if not as_at.startswith(str(year)):
        raise SkillError(6, f"the {year} file is dated {as_at}")
    if args.place:
        wanted = simple(args.place)
        chosen = [r for r in records if wanted in simple(r["area"])]
        if not chosen:
            raise SkillError(2, f"no area matches {args.place!r}. Use a district, such as Gisborne District, or one of: "
                                + ", ".join(r["area"] for r in records if r["level"] == "wood supply region"))
    else:
        chosen = [r for r in records if r["level"] != "district"]
    notes = ("Net stocked area of planted production forest. Native forest and permanent forest are not included.",
             "Wood supply regions are not council regions: Northland includes Auckland Council.",)
    if gap and abs(gap) > len(records) // 10:
        notes += (f"In the source, the regional totals add up to {abs(gap):,} hectares {'less' if gap > 0 else 'more'} than the New Zealand total. The figures are shown as published.",)
    withheld = any(r["withheld_age_classes"] for r in chosen)
    if withheld:
        notes += ("PARTIAL: the source prints 'C' instead of a figure for some age classes, and does not define it. Those figures are withheld, not zero.",)
    missing = any(r["missing_age_classes"] for r in chosen)
    if missing:
        notes += ("PARTIAL: the source prints '..' (no figure) for some age classes, listed in missing_age_classes. Those areas are unknown, not zero.",)
    return Answer([{**r, "species": words, "as_at": as_at} for r in chosen], editions[year], retrieved, f"as at {as_at}", notes,
                  {"total_matches": len(chosen), "complete": not withheld and not missing})


def cmd_harvest(args) -> Answer:
    if args.region:
        url = link("wood-processing", r"/Roundwood-removals-by-region", "regional harvest")
        rows, retrieved = sheet(url, "Removals by Region")
        records, notes = parse_regions(rows)
        wanted = simple(args.region)
        names = sorted({r["area"] for r in records})
        found = [n for n in names if wanted in simple(n)]
        if not found:
            raise SkillError(2, f"unknown region {args.region!r}. Regions: {', '.join(names)}")
        records = [r for r in records if r["area"] in found]
    else:
        url = link("wood-processing", r"/Roundwood-removals-\d{4}", "national harvest")
        rows, retrieved = sheet(url, "Est roundwood removals")
        records, notes = parse_national(rows), ()
    years = {r["year_ended_31_march"] for r in records}
    latest = max(years)
    gaps = sorted(set(range(latest - args.years + 1, latest + 1)) & set(range(min(years), latest + 1)) - years)
    if gaps:
        raise SkillError(6, f"source format changed: the harvest table has no row for {', '.join(map(str, gaps))}")
    short = latest - args.years + 1 < min(years)
    if short:
        notes = (f"PARTIAL: this table runs from {min(years)} to {latest}, so it holds {len(years)} of the {args.years} years asked for.", *notes)
    records = [r for r in records if r["year_ended_31_march"] > latest - args.years]
    blank: dict = {}
    for r in records:
        parts = [("total", r["total"]), *((f"{kind.replace('_', ' ')} {name.replace('_', ' ')}", value)
                                         for kind in ("planted_forest", "indigenous_forest") for name, value in r.get(kind, {}).items())]
        for name, value in parts:
            if value is None:
                blank.setdefault(r["area"] if name == "total" else f"{r['area']} {name}", []).append(r["year_ended_31_march"])
    if blank:
        notes = (*(f"PARTIAL: no figure for {what} in {', '.join(map(str, sorted(when)))}." for what, when in blank.items()), *notes)
    return Answer(records, url, retrieved, f"year ended 31 March {latest}",
                  ("Estimated from wood processing and log exports, not measured at the stump.", *notes),
                  {"first_year": min(years), "years_requested": args.years, "complete": not short and not blank})


def footnoted(value) -> int | None:
    """'2005 5' is the year 2005 with footnote 5."""
    match = re.fullmatch(r"((?:19|20)\d{2})(?:\.0)?(?:\s+\d)?", str(value))
    return int(match[1]) if match else None


def parse_national(rows: dict) -> list:
    heads = {c: " ".join(str(rows.get(r, {}).get(c, "")) for r in (4, 5, 6)).split() for c in HARVEST}
    unit = str(rows.get(7, {}).get(3, ""))
    if {c: " ".join(v) for c, v in heads.items()} != HARVEST_HEADINGS or unit != "(000 cubic metres of roundwood)" or rows.get(7, {}).get(1) != "31 March":
        raise SkillError(6, "source format changed: unexpected harvest columns")
    out = []
    for r in sorted(k for k in rows if k > 7):
        year = footnoted(rows[r].get(1))
        if year is None:
            if any(isinstance(rows[r].get(c), (int, float)) for c in HARVEST):
                raise SkillError(6, f"source format changed: a harvest row has an unreadable year {rows[r].get(1)!r}")
            continue
        cells = {c: amount(rows[r].get(c)) for c in HARVEST}
        # '..' and 'C' are figures the source says it lacks: returned as missing. An empty cell means the table was misread.
        sums = ((range(3, 9), 9), ([c for c in HARVEST if 10 <= c <= 16], 17), ((9, 17), 19))
        if any(rows[r].get(c) is None for c in HARVEST) or any(disagrees([cells[c] for c in parts], cells[total], 2) for parts, total in sums):
            raise SkillError(6, f"the harvest figures for {year} are incomplete or do not add up")
        out.append({"year_ended_31_march": year, "area": "New Zealand", "status": {"R": "revised", "P": "provisional"}.get(rows[r].get(2)),
                    "planted_forest": {HARVEST[c]: cells[c] for c in range(10, 18) if c in cells}, "indigenous_forest": {HARVEST[c]: cells[c] for c in range(3, 10)},
                    "total": cells[19], "unit": "thousand cubic metres of roundwood"})
    if not out:
        raise SkillError(6, "source format changed: no harvest years found")
    return out


def parse_regions(rows: dict) -> tuple:
    years = {c: footnoted(v) for c, v in rows.get(4, {}).items()}
    if rows.get(3, {}).get(3) != "Year ended 31 March" or rows.get(5, {}).get(3) != "(000 cubic metres)" or not years or None in years.values():
        raise SkillError(6, "source format changed: unexpected regional harvest columns")
    out, merged = [], False
    for r in range(6, 18):
        label = re.sub(r"\s*\d$", "", str(rows.get(r, {}).get(1, "")))
        if not label:
            raise SkillError(6, "source format changed: a region name is missing")
        for c, year in years.items():
            value = amount(rows[r].get(c))
            if value is None and rows[r].get(c) not in ("..", "C") and label != "Auckland":
                raise SkillError(6, f"source format changed: {label} has no figure for {year}")
            if label == "Auckland" and value == 0:
                value, merged = None, True
            out.append({"year_ended_31_march": year, "area": label.removeprefix("Total "), "total": value, "unit": "thousand cubic metres of roundwood"})
    if not label.startswith("Total New Zealand"):
        raise SkillError(6, "source format changed: the regional harvest table does not end with New Zealand")
    notes = ("Regional figures are rounded to the nearest 10,000 cubic metres and may not add up to the national total. Logs that cross a regional border are not adjusted for.",)
    if merged:
        notes += ("The source now counts Auckland within Northland and the Central North Island and prints 0 or nothing for it. Those are returned as missing.",)
    return out, notes


def quarter(value, expected: tuple | None) -> tuple:
    """Headings are text such as 'September 2026 p' for recent quarters and spreadsheet dates for older ones.

    Columns run back one quarter at a time, which catches a missing column and
    settles the source's own misspellings, such as 'Mach 2022'.
    """
    months = {"march": 3, "june": 6, "september": 9, "december": 12}
    status = None
    if isinstance(value, float):
        day = date(1899, 12, 30) + timedelta(days=int(value))
        found = (day.year, day.month)
    else:
        match = re.fullmatch(r"([A-Z][a-z]+) (\d{4})(?: ([pr]))?", str(value))
        month = months.get(match[1].lower()) if match else None
        if match and month is None and expected and expected[0] == int(match[2]):
            month = next((m for name, m in months.items() if m == expected[1] and name[:2] == match[1][:2].lower()), None)
        found = (int(match[2]), month) if match else (0, None)
        status = {"p": "provisional", "r": "revised"}.get(match[3]) if match else None
    if found[1] not in months.values() or (expected and found != expected):
        raise SkillError(6, f"source format changed: unexpected quarter {value!r}")
    return found, status


def parse_exports(rows: dict, title: str) -> tuple:
    if not str(rows.get(1, {}).get(1, "")).startswith(title) or rows.get(3, {}).get(1) != "Quarter Ended:":
        raise SkillError(6, "source format changed: unexpected export table title")
    quarters: dict = {}
    expected = None
    for c, value in sorted(rows[3].items())[1:]:
        if (rows.get(4, {}).get(c), rows.get(4, {}).get(c + 1), rows.get(5, {}).get(c), rows.get(5, {}).get(c + 1)) != ("Quantity", "FOB", "(M3)", "(NZ$000)"):
            raise SkillError(6, "source format changed: unexpected export units")
        (year, month), status = quarter(value, expected)
        expected = (year, month - 3) if month > 3 else (year - 1, 12)
        quarters[c] = (f"{year}-{month:02d}", status)
    names: list = []
    figures: dict = {}
    for r in sorted(k for k in rows if k > 5):
        name = rows[r].get(1)
        if not name:
            if any(rows[r].get(c + step) is not None for c in quarters for step in (0, 1)):
                raise SkillError(6, "source format changed: a row of export figures has no name")
            continue
        names.append(name)
        for c, (when, _) in quarters.items():
            figures[name, when] = (amount(rows[r].get(c)), amount(rows[r].get(c + 1)))
        if name == "Grand Total":
            break
    if "Grand Total" not in names or len(set(names)) != len(names) or not quarters:
        raise SkillError(6, "source format changed: the export table has no grand total, or repeats a row")
    return names, sorted(quarters.values(), reverse=True), figures


def cmd_exports(args) -> Answer:
    url = link("forestry-quarterly-trade-statistics", r"Quarterly-Trade-Export", "export")
    name, title = EXPORTS[args.product, args.by]
    rows, retrieved = sheet(url, name)
    names, quarters, figures = parse_exports(rows, title)
    wanted = [n for n in names if simple(args.name) in simple(n)] if args.name else names
    if not wanted:
        raise SkillError(2, f"{args.name!r} is not listed separately. Listed: {', '.join(names)}")
    chosen = quarters[:args.quarters]
    for when, _ in chosen:
        for part in (0, 1):
            if disagrees([figures[n, when][part] for n in names if n != "Grand Total"], figures["Grand Total", when][part], 5):
                raise SkillError(6, f"the {when} export figures do not add up to the published total")
    results = [{"quarter_ended": when, "status": status, args.by: n, "product": args.product, "quantity": figures[n, when][0], "quantity_unit": "cubic metres",
                "value_fob": figures[n, when][1], "value_unit": "thousand NZ dollars, free on board"} for when, status in chosen for n in wanted]
    lacking = [f"{r[args.by]} {r['quarter_ended']}" for r in results if None in (r["quantity"], r["value_fob"])]
    partial = (f"PARTIAL: the source gives no figure for some of: {', '.join(lacking)}. Those are unknown, not zero.",) if lacking else ()
    return Answer(results, url, retrieved, f"quarter ended {quarters[0][0]}", (
        *partial, "Stats NZ overseas trade data compiled by MPI. Free on board (FOB) value is at the New Zealand port, not what a grower is paid.",),
        {"quarters_available": len(quarters), "quarters_returned": len(chosen), "complete": len(chosen) == args.quarters and not lacking})


def parse_schedule(body: bytes) -> dict:
    """Read Schedule 4 from the regulation's own XML."""
    if b"<!ENTITY" in body:
        raise SkillError(6, "source format changed: the regulation declares XML entities")
    try:
        root = ET.fromstring(body)
    except ET.ParseError as exc:
        raise SkillError(6, "source format changed or truncated: the regulation is not valid XML") from exc

    def words(node) -> str:
        return " ".join("".join(node.itertext()).split())

    title = root.findtext("cover/title") or ""
    as_at = root.get("date.as.at") or ""
    schedule = next((s for s in root.iter("schedule") if (s.findtext("label") or "").strip() == "4"), None)
    if title != "Climate Change (Forestry) Regulations 2022" or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", as_at) or schedule is None:
        raise SkillError(6, "source format changed: Schedule 4 of the forestry regulations was not found")
    if root.get("date.terminated") != "nulldate":
        raise SkillError(6, "the regulation is marked as no longer in force")
    text = words(schedule)
    if any(f"{code} means {name}" not in text for code, name in REGIONS.items()):
        raise SkillError(6, "source format changed: the region key in Schedule 4 is different")
    expected = [("Carbon stock per hectare for Pinus radiata by region", list(REGIONS), "radiata"),
                ("Carbon stock per hectare for Douglas fir, exotic softwoods, exotic hardwoods, and indigenous forest", list(FORESTS.values())[1:], "other"),
                ("Carbon stock per hectare in above-ground residual wood and below-ground roots from cleared Pinus radiata by region", list(REGIONS), "residual radiata"),
                ("Carbon stock per hectare in above-ground residual wood and below-ground roots from cleared Douglas fir, exotic softwoods, exotic hardwoods, and indigenous forest",
                 list(FORESTS.values())[1:], "residual other")]
    parts = [h for h in schedule.iter("head1") if h.find(".//table") is not None]
    if len(parts) != 4:
        raise SkillError(6, f"source format changed: Schedule 4 has {len(parts)} tables, expected 4")
    tables = {}
    for part, (heading, columns, key) in zip(parts, expected):
        if words(part.find("heading")) != heading or "(expressed as tonnes of carbon dioxide per hectare)" not in words(part):
            raise SkillError(6, f"source format changed: the heading or unit of {part.findtext('label')} is different")
        # Every second column is an empty spacer.
        rows = [[words(e) for e in row.iter("entry")] for row in part.find(".//table").iter("row")]
        if any(any(row[1::2]) for row in rows) or rows[0][::2] != ["Age (years)", *columns]:
            raise SkillError(6, f"source format changed: the columns of {part.findtext('label')} are different")
        values = {}
        for row in rows[1:]:
            cells = row[::2]
            if len(cells) != len(columns) + 1 or not all(re.fullmatch(r"(?:\d{1,3}(?:,\d{3})*(?:\.\d+)?)?", c) for c in cells):
                raise SkillError(6, f"source format changed: unexpected value in {part.findtext('label')}")
            values[cells[0]] = [None if not c else float(c.replace(",", "")) if "." in c else int(c.replace(",", "")) for c in cells[1:]]
        if list(values) != [str(a) for a in range(51)]:
            raise SkillError(6, f"source format changed: {part.findtext('label')} does not cover ages 0 to 50")
        tables[key] = {"label": part.findtext("label"), "columns": columns, "values": values}
    return {"as_at": as_at, "title": title, "tables": tables}


def schedule() -> tuple:
    """Prefer the live regulation. If the site refuses this network, use the dated copy."""
    try:
        page = fetch(REGULATION, hosts=HOSTS, accept="application/xml,text/xml", cache_key=REGULATION, max_age=DAY)
    except SkillError as exc:
        if exc.code not in (4, 5):
            raise
        saved = json.loads(BUNDLED.read_text(encoding="utf-8"))
        return saved, saved["retrieved_at"], (f"BUNDLED COPY: the legislation website could not be reached, so this is the copy as at {saved['as_at']}, saved {saved['retrieved_at'][:10]}. "
                                             "Check the linked regulation for later changes.",), "bundled copy"
    data = parse_schedule(page.body)
    remember(REGULATION, page)
    return data, page.retrieved_at, (), "live regulation"


def region_code(value: str) -> str:
    wanted = simple(value)
    exact = [c for c in REGIONS if simple(c) == wanted]
    found = exact or [c for c, name in REGIONS.items() if wanted and wanted in simple(name)]
    if len(found) != 1:
        raise SkillError(2, f"{'more than one' if found else 'no'} region matches {value!r}. Codes: " + ", ".join(f"{c} ({n})" for c, n in REGIONS.items()))
    return found[0]


def cmd_carbon(args) -> Answer:
    if args.forest == "radiata":
        if not args.region:
            raise SkillError(2, "radiata figures differ by region, so --region is needed: " + ", ".join(f"{c} ({n})" for c, n in REGIONS.items()))
        column, region = region_code(args.region), region_code(args.region)
    elif args.region:
        raise SkillError(2, f"the schedule has one national table for {args.forest}. Leave out --region.")
    else:
        column, region = FORESTS[args.forest], None
    if args.age is not None and not 0 <= args.age <= 50:
        raise SkillError(2, "the schedule covers ages 0 to 50 years only")
    data, retrieved, notes, origin = schedule()
    table = data["tables"][("residual " if args.residual else "") + ("radiata" if region else "other")]
    index = table["columns"].index(column)
    ages = range(51) if args.age is None else [args.age]
    results = [{"forest_type": FORESTS[args.forest], "region_code": region, "region": REGIONS[region] if region else "all New Zealand", "age_years": age,
                "carbon_stock": table["values"][str(age)][index], "unit": "tonnes of carbon dioxide per hectare",
                "measure": "residual wood and roots after clearing" if args.residual else "carbon stock", "table": f"Schedule 4, {table['label']}", "as_at": data["as_at"]}
               for age in ages]
    if any(r["carbon_stock"] is None for r in results):
        notes += ("The schedule is blank for some ages of this forest type. Blank is not zero.",)
    notes += ("These are total stocks at each age, not yearly credits. This skill does not work out units earned or whether land can enter the Emissions Trading Scheme.",
              "Default tables for post-1989 forest land. Other rules decide who must use their own measured tables.")
    if region:
        notes += ("Regions follow 1989 district boundaries in Schedule 2. For example, Thames-Coromandel and Hauraki districts count as Auckland, and Kaikoura as Canterbury/West Coast.",)
    return Answer(results, REGULATION, retrieved, f"as at {data['as_at']}", notes, {"data_from": origin, "regulation": data["title"]}, LAW_LICENCE, "Parliamentary Counsel Office")


def build() -> Parser:
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    def add(name: str, handler, text: str) -> Parser:
        command = sub.add_parser(name, help=text, description=text)
        command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
        command.set_defaults(run=handler)
        return command

    command = add("area", cmd_area, "planted forest area by district or wood supply region, with age classes")
    command.add_argument("place", nargs="?", help="district or wood supply region (default: all regions)")
    command.add_argument("--species", choices=list(SPECIES), default="all")
    command.add_argument("--edition", type=int, help="year of the forest description (default: latest)")
    command = add("harvest", cmd_harvest, "wood harvested each year, nationally or by wood supply region")
    command.add_argument("--region")
    command.add_argument("--years", type=positive, default=5, help="most recent years to show (default 5)")
    command = add("exports", cmd_exports, "log or sawn timber exports by country or port")
    command.add_argument("--product", choices=["logs", "sawn-timber"], default="logs")
    command.add_argument("--by", choices=["country", "port"], default="country")
    command.add_argument("--name", help="one country or port")
    command.add_argument("--quarters", type=positive, default=1, help="most recent quarters to show (default 1)")
    command = add("carbon", cmd_carbon, "official default carbon stock per hectare by forest age")
    command.add_argument("--forest", choices=list(FORESTS), required=True)
    command.add_argument("--region", help="region code or name, for radiata only")
    command.add_argument("--age", type=int, help="forest age in years, 0 to 50 (default: all)")
    command.add_argument("--residual", action="store_true", help="wood and roots left after clearing")
    return parser


def main(argv: list | None = None) -> int:
    return run(build(), PAGES, PUBLISHER, LICENCE, argv)


if __name__ == "__main__":
    raise SystemExit(main())
