#!/usr/bin/env python3
"""Commercial fish catch, catch limits, quota areas and mapped commercial fishing rules."""
from __future__ import annotations

import html
import json
import math
import re
import urllib.parse
from datetime import date, datetime, timedelta, timezone

from source import Answer, Page, Parser, SkillError, fetch, run

SITE = "https://fs.fish.govt.nz/Page.aspx"
MAPS = "https://geospatial.mpi.govt.nz/portal/rest/services/MARINE"
HOSTS = ("fs.fish.govt.nz", "geospatial.mpi.govt.nz")
PUBLISHER = "Ministry for Primary Industries"
LICENCE = "CC BY 4.0 unless stated otherwise (terms: www.mpi.govt.nz/about-this-site/mpi-copyright)"
MAP_LICENCE = "Copyright Ministry for Primary Industries. The map layers state no reuse licence; MPI's website terms are CC BY 4.0 unless stated otherwise."
FIRST_YEAR = 2002  # Earlier years list limits but no catch.
MAX_HISTORY = 15
COLUMNS = ["Reported comm. catch (kg)", "TACC (kg)", "Cust. allow. (kg)", "Rec. allow. (kg)"]
NOTES = (
    "TACC is the total allowable commercial catch set at the start of the fishing year. Increases made during a year are not shown.",
    "Unused entitlement can be carried forward, so catch above the TACC is not proof of overfishing. This source has no stock-health verdict.",
    "The site gives the period but not the date the catch figures were last updated.",
)
RULE_NOTES = (
    "These are COMMERCIAL rules only. Recreational and customary limits are separate: use MPI's fishing rules pages or app.",
    "An empty or short list never means fishing is allowed. The map may lag the law, so check the linked legislation.",
)


def text_of(fragment: str) -> str:
    fragment = re.sub(r"<select.*?</select>", " ", fragment, flags=re.S)
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragment)).split())


def number(value: str) -> int | None:
    """Blank and 'Unknown' stay missing. They are never zero."""
    if value in ("", "Unknown"):
        return None
    if not re.fullmatch(r"\d{1,3}(?:,\d{3})*|\d+", value):
        raise SkillError(6, f"source format changed: unexpected figure {value!r}")
    return int(value.replace(",", ""))


def nz_today() -> date:
    return (datetime.now(timezone.utc) + timedelta(hours=12)).date()


def table(page: str, marker: str) -> list:
    start = page.find(marker)
    end = page.find("</table>", start)
    if start < 0 or end < 0:
        raise SkillError(6, "source format changed: the catch table is missing")
    return [[(text_of(cell), cell) for cell in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", row, re.S)]
            for row in re.findall(r"<tr[^>]*>(.*?)</tr>", page[start:end], re.S)]


def period(page: str) -> tuple:
    match = re.search(r"for the 12 month period to\s*(\d{2})/(\d{2})/(\d{4})", page)
    if not match:
        raise SkillError(6, "source format changed: the page has no fishing year period")
    years = re.findall(r"[?&]ey=(\d{4})'>\d{4}</a>", page) + re.findall(r"<b>(\d{4})</b>", page)
    return date(int(match[3]), int(match[2]), int(match[1])), max(map(int, years), default=int(match[3]))


def when(end: date, *stocks: dict) -> dict:
    """The period of one stock, or of a total over several. A total that mixes fishing years has no single end date."""
    if any(stock["own_fishing_year_starts"] for stock in stocks):
        return {"fishing_year_ends": None, "year_complete": None}  # the site does not give this stock's end date
    return {"fishing_year_ends": end.isoformat(), "year_complete": end < nz_today()}


def covers(end: date) -> str:
    return f"fishing year ending {end.isoformat()}" + (" (part year)" if end >= nz_today() else "")


def period_of_stock(end: date, stock: dict) -> str:
    return f"year labelled {end.year} on the site" if stock["own_fishing_year_starts"] else covers(end)


def parse_species_list(page: str) -> tuple:
    end, latest = period(page)
    rows = table(page, 'id="ContentPlaceHolder2_ctl00_gv"')
    if not rows or [t for t, _ in rows[0]][:6] != ["Species Code", "Name", *COLUMNS]:
        raise SkillError(6, "source format changed: unexpected species columns")
    out = []
    for row in rows[1:]:
        code = re.search(r"[?&;]sc=([A-Z]{3})", row[0][1]) if row else None
        if code and len(row) >= 6:
            out.append({"species_code": code[1], "name": row[1][0], **figures([t for t, _ in row[2:6]], "kg"),
                        "separate_fishing_year": row[0][0] != code[1]})
    stated = re.search(r">\s*(\d+)(?:\s|<[^>]*>)+items?\s*<", page)
    if not out or not stated or int(stated[1]) != len(out):
        raise SkillError(6, f"source format changed: read {len(out)} species, but the page says {stated[1] if stated else 'nothing'}")
    return end, latest, out


def figures(values: list, unit: str) -> dict:
    catch, limit, customary, recreational = (number(v) for v in values)
    return {"reported_commercial_catch": catch, "commercial_limit_tacc": limit, "customary_allowance": customary,
            "recreational_allowance": recreational, "unit": unit}


def parse_species(page: str, code: str) -> dict:
    title = re.search(r'_lblTitle"[^>]*>(.*?)</span>', page, re.S)
    if not title or f"({code})" not in text_of(title[1]):
        raise SkillError(2, f"unknown species code {code!r}. Find codes with `species NAME`.")
    end, latest = period(page)
    rows = table(page, 'uxFishStockUse_gv"')
    if not rows or [t for t, _ in rows[0]] != ["Fishstock Code", "Name", *COLUMNS, "Target", "In QMS"]:
        raise SkillError(6, "source format changed: unexpected fish stock columns")
    note = re.search(r"All amounts are shown in thousands of ([a-z]+)", page)
    if not note:
        raise SkillError(6, "source format changed: the page no longer states its unit")
    unit = {"kgs": "kg", "oysters": "number of oysters"}.get(note[1])
    if unit is None:
        raise SkillError(6, f"source format changed: unknown unit {note[1]!r}")
    if code == "SCA":
        unit = "kg meat weight"
    stocks, total = [], None
    for row in rows[1:]:
        cells = [t for t, _ in row]
        if len(cells) != 8:
            raise SkillError(6, "source format changed: a fish stock row has the wrong number of columns")
        if not cells[0]:
            total = figures(cells[2:6], unit)
        elif re.fullmatch(rf"{code}[A-Z0-9]*(?: !)?", cells[0]):
            month = re.search(r"fishing year start month of (\w+)", row[0][1])
            if cells[0].endswith("!") and not month:
                raise SkillError(6, f"source format changed: {cells[0]} has an unexplained marker")
            stocks.append({"stock_code": cells[0].split()[0], "own_fishing_year_starts": month[1] if month else None, "name": cells[1], **figures(cells[2:6], unit), "in_quota_system": {"Yes": True, "No": False}.get(cells[7])})
        else:
            raise SkillError(6, f"source format changed: unexpected stock code {cells[0]!r}")
    if not stocks or total is None:
        raise SkillError(6, "source format changed: the fish stock table has no rows or total")
    for key in ("reported_commercial_catch", "commercial_limit_tacc"):
        known = [s[key] for s in stocks if s[key] is not None]
        if sum(known) != (total[key] or 0):
            raise SkillError(6, f"the stocks do not add up to the page's own {key.replace('_', ' ')} total, so the table was not read reliably")
        total[key] = total[key] if known else None  # the site prints 0 when nothing is reported
    for key in ("customary_allowance", "recreational_allowance"):
        total[key] = total[key] if any(s[key] is not None for s in stocks) else None
    stated = re.search(r'_uxSpecieExceptNote"[^>]*>(.*?)</span>', page, re.S)
    return {"site_note": text_of(stated[1]) if stated else "", "code": code, "name": text_of(title[1]), "end": end, "latest": latest, "stocks": stocks, "total": total}


def species_url(code: str, year: int | None) -> str:
    return f"{SITE}?pk=7&sc={code}" + (f"&ey={year}" if year else "")


def load(code: str, year: int | None) -> tuple:
    if year is not None and year < FIRST_YEAR:
        raise SkillError(2, f"catch figures start with the fishing year ending {FIRST_YEAR}")
    url = species_url(code, year)
    page = fetch(url, hosts=HOSTS, accept="text/html")
    data = parse_species(page.body.decode("utf-8", "replace"), code)
    if year is not None and (year > data["latest"] or data["end"].year != year):
        raise SkillError(2, f"no fishing year ending {year}. The latest listed is {data['latest']}.")
    return data, url, page.retrieved_at


def year_notes(data: dict, stocks: list) -> tuple:
    """What to know about the year of the stocks shown."""
    notes = NOTES
    if data["end"] >= nz_today() and not all(stock["own_fishing_year_starts"] for stock in stocks):
        notes = (f"PART YEAR: the fishing year runs to {data['end'].isoformat()}, so catch is only what is reported so far.",) + notes
    # A year that starts in another month can still be running for up to a year after the page's own has ended.
    running = " The site does not say when that year ends, so the catch may be only what is reported so far." if data["end"] >= nz_today() - timedelta(days=366) else ""
    for stock in stocks:
        if stock["own_fishing_year_starts"]:
            notes += (f"{stock['stock_code']} has its own fishing year starting in {stock['own_fishing_year_starts']}, so the page's period does not apply to it.{running}",)
    if data["site_note"]:
        notes += (f"The site says: {data['site_note']}",)
    if data["code"] == "OYU":
        notes += ("Foveaux Strait oysters are counted as individual oysters, although the site heads the column 'kg'.",)
    return notes


def catch_notes(stocks: list) -> tuple:
    """What a catch figure leaves out. A fishing year can be over while its catch is still not fully known."""
    notes = ()
    codes = sorted({s["stock_code"] for s in stocks if high_seas(s)})
    if codes:
        notes += (f"INCOMPLETE CATCH: MPI says its records of catch outside New Zealand waters are incomplete. That covers {', '.join(codes)}.",)
    blank = sorted({s["stock_code"] for s in stocks if s["reported_commercial_catch"] is None})
    if blank:
        notes += (f"The site gives no catch figure for {', '.join(blank)}. It is not known, which is not zero, and any total leaves it out.",)
    return notes


def high_seas(stock: dict) -> bool:
    return len(stock["stock_code"]) > 3 and stock["stock_code"].endswith("ET")


def cmd_species(args) -> Answer:
    url = f"{SITE}?pk=6&tk=97"
    page = fetch(url, hosts=HOSTS, accept="text/html")
    end, _, species = parse_species_list(page.body.decode("utf-8", "replace"))
    query = " ".join((args.query or "").lower().split())
    found = [s for s in species if query in s["name"].lower() or query == s["species_code"].lower()]
    if not found:
        raise SkillError(2, f"no species name or code matches {args.query!r}. Try a shorter name, or run `species` for all {len(species)}.")
    # Units and years differ by species here, so only names and codes are given.
    results = [{"species_code": s["species_code"], "name": s["name"], "fishing_year_differs": s["separate_fishing_year"]} for s in found]
    return Answer(results, url, page.retrieved_at, None, ("Use `catch CODE` for figures with the right unit and fishing year.",),
                  {"total_matches": len(found), "species_listed": len(species), "complete": True})


def code_of(value: str, pattern: str, example: str) -> str:
    value = value.strip().upper()
    if not re.fullmatch(pattern, value):
        raise SkillError(2, f"{value!r} is not a valid code. Use something like {example}.")
    return value


def cmd_catch(args) -> Answer:
    code = code_of(args.species, r"[A-Z]{3}", "SNA (find codes with `species snapper`)")
    data, url, retrieved = load(code, args.year)
    period_of_total = when(data["end"], *data["stocks"])
    record = {"species": data["name"], **period_of_total, "total": data["total"],
              "stocks_without_a_catch_figure": [s["stock_code"] for s in data["stocks"] if s["reported_commercial_catch"] is None],
              "stocks_with_incomplete_catch_records": [s["stock_code"] for s in data["stocks"] if high_seas(s)],
              "stocks": [{**s, **when(data["end"], s)} for s in data["stocks"]]}
    notes, latest = catch_notes(data["stocks"]) + year_notes(data, data["stocks"]), covers(data["end"])
    if period_of_total["fishing_year_ends"] is None:
        notes = ("The total adds stocks whose fishing years start in different months, so it has no single end date. Use each stock's own figures.",) + notes
        latest = f"year labelled {data['end'].year} on the site"
    return Answer([record], url, retrieved, latest, notes)


def pick(data: dict, stock: str) -> dict:
    found = [s for s in data["stocks"] if s["stock_code"] == stock]
    if not found:
        raise SkillError(2, f"no stock {stock}. {data['name']} has: {', '.join(s['stock_code'] for s in data['stocks'])}")
    return found[0]


def cmd_stock(args) -> Answer:
    stock = code_of(args.stock, r"[A-Z]{3}[A-Z0-9]+", "SNA1")
    data, url, retrieved = load(stock[:3], args.year)
    found = pick(data, stock)
    latest = period_of_stock(data["end"], found)
    return Answer([{**found, **when(data["end"], found)}], url, retrieved, latest, catch_notes([found]) + year_notes(data, [found]))


def cmd_history(args) -> Answer:
    stock = code_of(args.stock, r"[A-Z]{3}[A-Z0-9]+", "SNA1")
    if args.end < args.start:
        raise SkillError(2, "--to must not be before --from")
    if args.end - args.start + 1 > MAX_HISTORY:
        raise SkillError(2, f"ask for at most {MAX_HISTORY} years at a time")
    results, missing, notes, retrieved = [], [], (), None
    for year in range(args.start, args.end + 1):
        data, url, got = load(stock[:3], year)
        retrieved = retrieved or got
        row = [s for s in data["stocks"] if s["stock_code"] == stock]
        if row:
            latest, notes = period_of_stock(data["end"], row[0]), year_notes(data, row)
            results.append({"fishing_year": year, **row[0], **when(data["end"], row[0]), "source_url": url, "retrieved_at": got})
        else:
            missing.append(year)
    if not results:
        raise SkillError(2, f"no stock {stock} in any of those years")
    blank = [r["fishing_year"] for r in results if r["reported_commercial_catch"] is None]
    if high_seas(results[0]):
        notes = catch_notes([{**results[0], "reported_commercial_catch": 0}]) + notes
    if blank:
        notes = (f"PARTIAL: the site gives no {stock} catch figure for the year(s) ending {', '.join(map(str, blank))}. That is not a catch of zero.",) + notes
    if missing:
        notes = (f"PARTIAL: {stock} is not listed for the year(s) ending {', '.join(map(str, missing))}.",) + notes
    return Answer(results, species_url(stock[:3], args.end), retrieved, latest, notes,
                  {"years_requested": args.end - args.start + 1, "years_without_a_catch_figure": blank, "complete": not missing and not blank and not high_seas(results[0])})


def query_map(service: str, layer: int, args, fields: list) -> tuple:
    if not (math.isfinite(args.lat) and math.isfinite(args.lon) and -90 <= args.lat <= 90 and -180 <= args.lon <= 180):
        raise SkillError(2, "--lat must be between -90 and 90 and --lon between -180 and 180")
    where = "1=1"
    if args.species and service == "Quota_Management_Areas":
        where = f"SpeciesCode='{code_of(args.species, r'[A-Z]{3}', 'SNA')}'"
    url = f"{MAPS}/{service}/FeatureServer/{layer}/query?" + urllib.parse.urlencode({
        "where": where, "geometry": f"{args.lon},{args.lat}", "geometryType": "esriGeometryPoint", "inSR": 4326,
        "spatialRel": "esriSpatialRelIntersects", "outFields": ",".join(fields), "returnGeometry": "false", "f": "json"})
    page: Page = fetch(url, hosts=HOSTS, accept="application/json", expect_json=True)
    try:
        data = json.loads(page.body)
        rows = [f["attributes"] for f in data["features"]]
    except (ValueError, KeyError, TypeError) as exc:
        raise SkillError(6, "source format changed: the map service did not return features") from exc
    if data.get("exceededTransferLimit"):
        raise SkillError(6, "the map service returned only part of the answer")
    if any(set(fields) - set(row) for row in rows):
        raise SkillError(6, "source format changed: the map layer has lost a field")
    return rows, url, page.retrieved_at


def web(value: str | None) -> str | None:
    return value if value and value.startswith(("http://", "https://")) else None


def cmd_areas(args) -> Answer:
    rows, url, retrieved = query_map("Quota_Management_Areas", 99, args, [
        "FishstockCode", "SpeciesCode", "SpeciesCommonName", "QmaName", "Accuracy", "Instrument", "RegulationURL"])
    results = sorted(({"stock_code": r["FishstockCode"], "species_code": r["SpeciesCode"], "species": r["SpeciesCommonName"], "area_name": r["QmaName"],
                       "map_accuracy": r["Accuracy"], "instrument": r["Instrument"], "instrument_url": web(r["RegulationURL"])} for r in rows),
                     key=lambda r: str(r["stock_code"]))
    if not results:
        raise SkillError(2, "no quota area found here. The point may be outside New Zealand waters, or the species code may be wrong.")
    return Answer(results, url, retrieved, None, ("A species can have more than one stock at a point, for example by fishing method.",
                  "Areas are drawn across land too, so a result does not mean the point is at sea."),
                  {"point": {"lat": args.lat, "lon": args.lon}, "total_matches": len(results), "complete": True}, MAP_LICENCE)


def may_apply(rule: dict, species: str) -> bool:
    """Whether a rule could apply to a species. MPI's species code names either what a rule covers or what it exempts."""
    if rule["AllProhibited"] or not (rule["SpeciesCode"] or "").strip() or species in rule["SpeciesCode"]:
        return True
    words = " ".join(str(rule[k] or "") for k in ("ShortDescription", "LegalDescription", "SpecialConditions"))
    return bool(re.search(r"\b(except|excluding|exclude[sd]?|other than|exempt|any fish|all fish|all species)", words, re.I))


def cmd_rules(args) -> Answer:
    rows, url, retrieved = query_map("CommercialFishing", 0, args, [
        "Identifier", "ShortDescription", "LegalDescription", "FeatureType", "Location", "SpeciesCode", "AllProhibited", "Seasonal", "SeasonStart",
        "SeasonEnd", "SpecialConditions", "Instrument", "SectionRule", "RegulationURL", "Status", "Temporary_", "EffectiveStartDate", "ExpiryDate", "UpdatedDate"])

    def day(value: int | None) -> str | None:
        return None if value is None else (datetime(1970, 1, 1) + timedelta(milliseconds=value, hours=12)).date().isoformat()

    flag = {0: False, 1: True}
    species = code_of(args.species, r"[A-Z]{3}", "SNA") if args.species else None
    left_out = [r for r in rows if species and not may_apply(r, species)]
    results = [{"rule_id": r["Identifier"], "summary": r["ShortDescription"], "legal_description": r["LegalDescription"], "type": r["FeatureType"],
                "location": r["Location"], "species_codes": r["SpeciesCode"], "all_fishing_prohibited": flag.get(r["AllProhibited"]),
                "seasonal": flag.get(r["Seasonal"]), "season_start": r["SeasonStart"], "season_end": r["SeasonEnd"], "special_conditions": r["SpecialConditions"],
                "instrument": r["Instrument"], "section": r["SectionRule"], "legislation_url": web(r["RegulationURL"]),
                "status": {0: "inactive", 1: "active"}.get(r["Status"], "not stated"), "temporary": flag.get(r["Temporary_"]),
                "effective_from": day(r["EffectiveStartDate"]), "expires": day(r["ExpiryDate"]), "map_record_updated": day(r["UpdatedDate"])}
               for r in rows if r not in left_out]
    results.sort(key=lambda r: (not r["all_fishing_prohibited"], str(r["rule_id"])))
    extra = {"point": {"lat": args.lat, "lon": args.lon}, "rules_at_point": len(rows), "returned": len(results), "complete": True}
    notes = RULE_NOTES
    if species:
        notes += ("The species filter also keeps rules with no species code, full closures and rules with exceptions, because MPI's code can name what is exempt. Read the text of each.",)
    if left_out:
        named = "; ".join(sorted(f"{r['Identifier']} {' '.join((r['ShortDescription'] or 'no summary').split())[:90]} ({r['SpeciesCode'].strip()})" for r in left_out))
        notes += (f"Left out {len(left_out)} rules here that MPI codes for other species. A group such as shellfish or flatfish can still include yours: {named}",)
    return Answer(results, url, retrieved, None, notes, extra, MAP_LICENCE)


def build() -> Parser:
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    def add(name: str, handler, text: str) -> Parser:
        command = sub.add_parser(name, help=text, description=text)
        command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
        command.set_defaults(run=handler)
        return command

    add("species", cmd_species, "find a species code by name").add_argument("query", nargs="?")
    command = add("catch", cmd_catch, "catch and limits for every stock of a species")
    command.add_argument("species", help="three-letter code, such as SNA")
    command.add_argument("--year", type=int, help="calendar year the fishing year ends in (default: current)")
    command = add("stock", cmd_stock, "catch and limits for one stock")
    command.add_argument("stock", help="stock code, such as SNA1")
    command.add_argument("--year", type=int, help="calendar year the fishing year ends in (default: current)")
    command = add("history", cmd_history, "one stock over several fishing years")
    command.add_argument("stock")
    command.add_argument("--from", dest="start", type=int, required=True)
    command.add_argument("--to", dest="end", type=int, required=True)
    for name, handler, text in (("areas", cmd_areas, "quota stocks that cover a point"),
                                ("rules", cmd_rules, "mapped commercial fishing rules at a point, with legislation links")):
        command = add(name, handler, text)
        command.add_argument("--lat", type=float, required=True)
        command.add_argument("--lon", type=float, required=True)
        command.add_argument("--species", help="three-letter species code")
    return parser


def main(argv: list | None = None) -> int:
    return run(build(), SITE, PUBLISHER, LICENCE, argv)


if __name__ == "__main__":
    raise SystemExit(main())
