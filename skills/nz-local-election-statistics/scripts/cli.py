#!/usr/bin/env python3
"""Turnout, candidates and voters at New Zealand local elections, council by council, 2013 to 2025."""
from __future__ import annotations

import math
import re
from collections import Counter
from urllib.parse import urljoin

import common
import nzfetch
import workbook
from common import InputError, Parser, SourceError, Unsupported, matches, plain

HOME = "https://www.mcert.govt.nz/our-work/local-government/local-elections-and-voting/local-authority-election-statistics/"
PUBLISHER = "Department of Internal Affairs, published by the Ministry for Cities, Environment, Regions and Transport"
LICENCE = "CC BY 4.0, attribute the Department of Internal Affairs"
SOURCE = common.Source(HOME, ("www.mcert.govt.nz",))

MAYOR, WARD, TOTAL, COMMUNITY, LOCAL, REGION, REGION_TOTAL = (
    "mayor", "council ward", "council total", "community board", "local board", "regional constituency", "regional council total")
# --type names: the kinds of contest that each one covers
TYPES = {"mayor": (MAYOR,), "council": (TOTAL, REGION_TOTAL), "ward": (WARD, REGION), "board": (COMMUNITY, LOCAL)}
MODERN = {"Mayor": MAYOR, "TA Wards": WARD, "TA Summary": TOTAL, "Community Boards": COMMUNITY, "Local Boards": LOCAL}
CODES = {"MAYOR": MAYOR, "CC": WARD, "DC": WARD, "TA": WARD, "CB": COMMUNITY, "LB": LOCAL, "RC": REGION}
# year: election day, edition page, sheets
EDITIONS = {
    2025: ("2025-10-11", "local-authority-election-statistics-2025/",
           {**MODERN, "Regional Council": REGION, "Regional Councils Summary": REGION_TOTAL}),
    2022: ("2022-10-08", "local-authority-election-statistics-2022/",
           {**MODERN, "Regional Council": REGION, "Regional Councils Summary": REGION_TOTAL}),
    2019: ("2019-10-12", "local-authority-election-statistics-2019/",
           {**MODERN, "Regional Councils": REGION, "Regional Councils Summary": REGION_TOTAL}),
    2016: ("2016-10-08", "local-authority-election-statistics-2/", {"Election Results 2016": None, "Council Totals 2016": TOTAL}),
    2013: ("2013-10-12", "local-authority-election-statistics-2013/", {"2013 Election Stats": None, "Council totals 2013": TOTAL}),
}
LATEST = max(EDITIONS)
VOTE_FIGURES = ("electors", "electors_in_contested_areas", "voters", "turnout_percent", "blank_votes", "informal_votes",
                "special_votes_cast", "special_votes_allowed")
CITY = ("Christchurch", "Dunedin", "Hamilton", "Hutt", "Invercargill", "Napier", "Nelson", "Palmerston North", "Porirua", "Tauranga",
        "Upper Hutt", "Wellington")
DISTRICT = ("Ashburton", "Buller", "Carterton", "Central Hawke's Bay", "Central Otago", "Clutha", "Far North", "Gisborne", "Gore", "Grey",
            "Hastings", "Hauraki", "Horowhenua", "Hurunui", "Kaik\u014dura", "Kaipara", "K\u0101piti Coast", "Kawerau", "Mackenzie",
            "Manawat\u016b", "Marlborough", "Masterton", "Matamata-Piako", "New Plymouth", "\u014cp\u014dtiki", "\u014ctorohanga",
            "Queenstown-Lakes", "Rangit\u012bkei", "Rotorua", "Ruapehu", "Selwyn", "South Taranaki", "South Waikato", "South Wairarapa",
            "Southland", "Stratford", "Tararua", "Tasman", "Taup\u014d", "Thames-Coromandel", "Timaru", "Waikato", "Waimakariri", "Waimate",
            "Waip\u0101", "Wairoa", "Waitaki", "Waitomo", "Western Bay of Plenty", "Westland", "Whakat\u0101ne", "Whanganui", "Whang\u0101rei")
REGIONAL = ("Bay of Plenty", "Canterbury", "Hawke's Bay", "Manawat\u016b-Whanganui", "Northland", "Otago", "Southland", "Taranaki", "Waikato",
            "Wellington", "West Coast")
COUNCILS = ("Auckland Council", "Chatham Islands Council", *(f"{name} City Council" for name in CITY),
            *(f"{name} District Council" for name in DISTRICT), *(f"{name} Regional Council" for name in REGIONAL))
# Other names in the files or in use
ALSO = {"tauranga district": "Tauranga City Council", "palmerston north district": "Palmerston North City Council",
        "south waiararapa district": "South Wairarapa District Council", "matamata paiko district": "Matamata-Piako District Council",
        "chatham islands territory": "Chatham Islands Council",
        "manawatu wanganui regional": "Manawat\u016b-Whanganui Regional Council", "wanganui district": "Whanganui District Council",
        "greater wellington regional": "Wellington Regional Council", "greater wellington": "Wellington Regional Council",
        "environment canterbury": "Canterbury Regional Council", "ecan": "Canterbury Regional Council",
        "horizons regional": "Manawat\u016b-Whanganui Regional Council", "horizons": "Manawat\u016b-Whanganui Regional Council",
        "lower hutt": "Hutt City Council", "lower hutt city": "Hutt City Council", "rotorua lakes": "Rotorua District Council",
        "queenstown": "Queenstown-Lakes District Council", "kapiti": "K\u0101piti Coast District Council",
        "thames": "Thames-Coromandel District Council"}
KEYS = {plain(name).replace(" council", ""): name for name in COUNCILS} | {plain(name): full for name, full in ALSO.items()}


def council_named(text: str) -> str:
    """The one council that the user means."""
    wanted = re.sub(r"\s+councils?$", "", plain(text)).strip()
    if not wanted:
        raise InputError("Give a council, such as Hamilton or 'Wellington Regional'")
    if wanted in KEYS:
        return KEYS[wanted]
    same = [name for key, name in KEYS.items() if re.sub(r" (city|district|regional)$", "", key) == wanted]
    near = list(dict.fromkeys(same)) or [name for name in COUNCILS if matches(wanted, name)]
    if len(near) == 1:
        return near[0]
    problem = "matches more than one council" if near else "is not one of the 78 councils"
    raise InputError(f"{text!r} {problem}. Choose from: {'; '.join(near or COUNCILS)}")


def council_in_file(text: str) -> str | None:
    key = re.sub(r" (councils?|region)$", lambda found: " regional" if found[1] == "region" else "", plain(text))
    return KEYS.get(key)


def number(text: str) -> int | float | None:
    try:
        value = float(text.replace(",", ""))
    except ValueError:
        return None
    if not math.isfinite(value):
        return None
    return int(value) if value.is_integer() else value


def record(year: int, kind: str, council: str, header: dict[str, int], row: list[str]) -> dict:
    """One contest or total, with the published figures under one set of names for all years."""
    def cell(*names: str) -> str:
        return next((row[header[name]] for name in names if header.get(name, len(row)) < len(row) and row[header[name]]), "")

    def value(*names: str) -> int | float | None:
        return number(cell(*names))

    state = cell("contested or uncontested", "contested wards").casefold()
    unopposed = value("elected uncontested", "elected unopposed")
    contested, idle = (value(*names) for names in (
        ("contested wards", "contested subdivisions", "contested local boards", "number of contested constituencies"),
        ("uncontested wards", "uncontested subdivisions", "uncontested local boards", "number of uncontested constituencies")))
    share = re.fullmatch(r"(\d+)/(\d+)", state)  # contested wards of all wards
    if share:
        contested, idle = int(share[1]), int(share[2]) - int(share[1])
    voters, turnout = value("total voters"), value("overall turnout %")
    if state in ("contested", "uncontested", "unopposed", "not contested"):
        held = state == "contested"
    elif contested or idle:
        held = bool(contested)
    elif kind == MAYOR and unopposed and unopposed == value("positions"):
        held = False
    else:
        held = True if kind == MAYOR and (voters or turnout is not None) else None
    if held is False:
        voters = turnout = None  # nobody voted here: not a turnout of zero
    roll = value("total electors (contested wards only)") or None if held is not False else None
    percent = round(turnout * 100, 1) if turnout is not None else None
    problem = None
    if percent is not None and (not 0 <= percent <= 100 or roll and voters and voters > roll):
        counts = f" ({voters:,} voters, {roll:,} electors)" if voters is not None and roll is not None else ""
        problem, percent = f"the file gives a turnout of {percent}%{counts}, which is impossible", None
    elif percent is not None and roll and voters and abs(voters / roll * 100 - percent) > 0.3:
        problem = "the turnout given does not fit the voters and the electors in contested areas given beside it"
    sitting = cell("sitting mayor")
    return {
        "year": year, "election_day": EDITIONS[year][0], "contest": kind, "council": council,
        "place": None, "subdivision": None, "voting_system": cell("electoral system") or None, "contested": held,
        "areas_contested": contested if kind in (TOTAL, REGION_TOTAL) else None,
        "areas_uncontested": idle if kind in (TOTAL, REGION_TOTAL) else None,
        "positions": value("positions"), "elected_unopposed": unopposed, "candidates": value("candidates"),
        "women_candidates": value("female candidates", "women candidates"),
        "women_elected": value(*(f"{who} {what}" for who in ("female", "women") for what in ("mayors", "councillors", "cb members", "members", "elected"))),
        "sitting_mayor": sitting.rstrip(".") if kind == MAYOR and number(sitting) is None and sitting else None,
        "electors": value("total electors", "electors - total", "electors"),
        "electors_in_contested_areas": roll, "voters": voters, "turnout_percent": percent, "source_problem": problem,
        "blank_votes": value("blank votes") if held is not False else None, "informal_votes": value("informal votes") if held is not False else None,
        "special_votes_cast": value("total special votes cast") if held is not False else None,
        "special_votes_allowed": value("total special votes allowed") if held is not False else None,
        "unfilled_positions": value("unfilled positions"),
    }


def header_of(rows: list[list[str]], sheet: str) -> tuple[int, dict[str, int]]:
    for place, row in enumerate(rows[:5]):
        if "Authority" in row[:3]:
            names = [re.sub(r"\s*\(n\)$", "", re.sub(r"\s*\(%\)", " %", text.casefold())) for text in row]
            names = [re.sub(r"\s+", " ", name.replace("mayor /", "mayor/")).strip() for name in names]
            header = {name: spot for spot, name in reversed(list(enumerate(names))) if name}
            needed = {"electoral system", "positions", "candidates", "total voters", "overall turnout %", "total electors (contested wards only)"}
            if needed <= set(header):
                return place, header
            raise SourceError(f"the sheet {sheet!r} lacks columns: {', '.join(sorted(needed - set(header)))}")
    raise SourceError(f"the sheet {sheet!r} has no header row")


def check_council_totals(contests: list[dict]) -> None:
    """Check council totals against the mayoral contest in the same authority and year."""
    mayors = {item["council"]: item for item in contests if item["contest"] == MAYOR}
    for item in contests:
        if item["contest"] != TOTAL or item["council"] not in mayors:
            continue
        mayor = mayors[item["council"]]
        comparisons = [(item["electors"], mayor["electors"]),
                       (item["electors_in_contested_areas"], mayor["electors"])]
        if mayor["contested"] and not mayor["source_problem"]:
            comparisons.append((item["voters"], mayor["voters"]))
        # Some wards run unopposed. The total can cover fewer electors and voters.
        if any(total is not None and benchmark and total > 1.02 * benchmark for total, benchmark in comparisons):
            item.update(dict.fromkeys(VOTE_FIGURES), source_problem="the council total exceeds the comparable mayoral "
                        "figures, so the council vote figures are left out")


def check_wards(contests: list[dict]) -> None:
    """Blank the votes of council ward rows that hold another council's figures, as some at-large rows of 2013 do."""
    mayors = {item["council"]: item["electors"] for item in contests if item["contest"] == MAYOR}
    totals = {item["council"]: item for item in contests if item["contest"] == TOTAL}
    wards = Counter(item["council"] for item in contests if item["contest"] == WARD)

    def differ(one, other) -> bool:
        return bool(one and other) and abs(one - other) > 0.02 * other
    for item in contests:
        if item["contest"] != WARD:
            continue
        council, total = item["council"], totals.get(item["council"], {})
        wrong = (item["electors"] or 0) > 1.05 * (mayors.get(council) or float("inf"))
        if plain(item["place"] or "") == "at large":
            wrong = wrong or differ(item["electors"], mayors.get(council))
            if wards[council] == 1:  # then the ward is the whole council
                wrong = wrong or any(differ(item[name], total.get(name)) for name in ("electors", "electors_in_contested_areas", "voters"))
        if wrong:
            item.update(dict.fromkeys(VOTE_FIGURES), source_problem="the file's votes and electors for this ward do not fit this "
                        "council, so they are left out")


def edition(year: int) -> dict:
    """All contests, the national totals and the notes of one election."""
    day, path, sheets = EDITIONS[year]
    page_url = urljoin(HOME, path)
    page = SOURCE.page(page_url)
    files = [urljoin(page_url, node.get("href")) for node in page.find("a") if re.search(r"\.xlsx$", node.get("href") or "")]
    files = [url for url in dict.fromkeys(files) if f"/{year}/" in url]
    if len(files) != 1:
        raise SourceError(f"the page of the {year} election links {len(files)} workbooks, not one")
    book = workbook.read(SOURCE.data(files[0]), tuple(sheets))
    contests, totals, skipped = [], [], []
    for sheet, kind in sheets.items():
        start, header = header_of(book[sheet], sheet)
        area, authority = header.get("area"), header["authority"]
        place = next((header[name] for name in ("ward", "community board", "local board", "constituency",
                                                "ward, subdivision, constituency") if name in header), None)
        if start and book[sheet][0] and book[sheet][0][0].casefold() == "total" and kind not in (WARD, REGION):
            totals.append(record(year, kind, "New Zealand", header, book[sheet][0]))
        for row in book[sheet][start + 1:]:
            row = row + [""] * (max(header.values()) + 1 - len(row))
            if not row[authority]:
                continue
            this, body = kind, None
            if kind is None:
                code = row[header.get("election type", header.get("type", 0))].upper()
                if code in ("LT", "DHB", "OTHER"):
                    continue  # trusts and health boards are not covered
                this = CODES.get(code)
                body = row[authority] if this in (COMMUNITY, LOCAL) else None
            elif kind == TOTAL and row[authority].upper().endswith("REGIONAL COUNCIL"):
                this = REGION_TOTAL
            council = council_in_file(row[area] if body else row[authority])
            if not this or not council:
                skipped.append({"year": year, "text": " | ".join(row[:4])[:120], "reason": "unknown council or kind of election"})
                continue
            item = record(year, this, council, header, row)
            if this not in (MAYOR, TOTAL, REGION_TOTAL) and place is not None:
                item["place"] = body or row[place] or None
                item["subdivision"] = (row[place] if body else row[header["subdivision"]] if "subdivision" in header else "") or None
            contests.append(item)
    check_council_totals(contests)
    check_wards(contests)
    if sum(item["contest"] == MAYOR for item in contests) < 60:
        raise SourceError(f"the {year} workbook has too few mayoral elections to be complete")
    notes = [text for paragraph in map(common.words, page.find("p"))
             for text in re.split(r"(?<=\.)\s+(?=[A-Z])", paragraph) if re.search(r"\bnot include\b.*\bCouncil\b", text)]
    return {"year": year, "election_day": day, "page": page_url, "file": files[0], "contests": contests, "totals": totals,
            "skipped": skipped, "notes": notes}


def years_of(text: str) -> list[int]:
    if text == "all":
        return sorted(EDITIONS, reverse=True)
    parts = [part.strip() for part in text.split(",")]
    wrong = [part for part in parts if not part.isdigit() or int(part) not in EDITIONS]
    if wrong:
        raise InputError(f"--year {wrong[0]!r} is not available. Choose from {', '.join(map(str, EDITIONS))} or all")
    return list(dict.fromkeys(map(int, parts)))


def answer(args) -> tuple[list[dict], dict]:
    if args.command == "councils":
        return [{"council": name} for name in COUNCILS], {"source_url": HOME, "fixed_list": True}
    years = years_of(args.year)
    council = council_named(" ".join(args.council)) if args.command == "council" else None
    if args.command == "national":
        early = [year for year in years if year < 2019]
        if early:
            raise Unsupported(f"The files for {early[-1]} have no national totals. Use 2019, 2022 or 2025, or open {HOME}")
    editions, skipped = [], []
    for year in years:
        try:
            editions.append(edition(year))
        except nzfetch.Blocked:
            raise
        except (nzfetch.FetchError, SourceError) as error:
            if len(years) == 1:
                raise
            skipped.append({"year": year, "text": f"the whole {year} election", "reason": str(error)})
    if not editions:
        raise SourceError("none of the elections could be read: " + skipped[0]["reason"])
    lost = len(skipped)
    results, missing = [], []
    for one in editions:
        skipped += one["skipped"]
        if args.command == "national":
            missing_totals = {MAYOR, TOTAL, COMMUNITY, LOCAL, REGION_TOTAL} - {row["contest"] for row in one["totals"]}
            for kind in sorted(missing_totals):
                skipped.append({"year": one["year"], "text": kind, "reason": "missing national total"})
            results += one["totals"]
            continue
        found = [item for item in one["contests"] if (not council or item["council"] == council)
                 and (not args.type or item["contest"] in TYPES[args.type])]
        if args.command == "place":
            found = [item for item in found if item["place"] and matches(" ".join(args.words), item["place"], item["subdivision"] or "")]
        elif not args.type:
            found = [item for item in found if item["contest"] in (MAYOR, TOTAL, REGION_TOTAL)]
        if not found and council:
            told = next((text for text in one["notes"] if council in text), None)
            missing.append({"year": one["year"], "reason": told or f"the {one['year']} file has no such election for {council}"})
        results += found
    if args.command == "national" and not results:
        raise SourceError("no national totals found in the workbooks")
    return results, {
        "source_url": editions[0]["file"], "other_source_urls": [one["file"] for one in editions[1:]],
        "pages": [one["page"] for one in editions], "latest_data": max(one["election_day"] for one in editions), "council": council,
        "years_read": [one["year"] for one in editions], "not_in_data": missing, "matches": len(results),
        "publisher_notes": list(dict.fromkeys(text for one in editions for text in one["notes"])),
        "partial": bool(skipped), "skipped": skipped, "skipped_count": len(skipped), "elections_lost": lost,
    }


def show(results: list[dict], meta: dict) -> None:
    if meta.get("fixed_list"):
        print("\n".join(item["council"] for item in results))
        return
    for gap in meta["not_in_data"]:
        print(f"{gap['year']}: nothing. {gap['reason']}")
    if not results and not meta["not_in_data"]:
        print("No ward, constituency or board matches those words")

    def text(value) -> str:
        return "not given" if value is None else f"{value:,}" if isinstance(value, (int, float)) else str(value)
    for item in results:
        where = ", ".join(part for part in (item["place"], item["subdivision"]) if part)
        print(f"\n{item['election_day']}  {item['council']}, {item['contest']}{': ' + where if where else ''} ({item['voting_system'] or 'voting system not given'})")
        print(f"  Positions {text(item['positions'])}, candidates {text(item['candidates'])}, women elected {text(item['women_elected'])}")
        if item["contested"] is False:
            print(f"  No vote was held here. Electors {text(item['electors'])}")
        else:
            turnout = "not given" if item["turnout_percent"] is None else f"{item['turnout_percent']}%"
            print(f"  Voters {text(item['voters'])} of {text(item['electors_in_contested_areas'])} electors in contested areas, turnout {turnout}")
        if item["source_problem"]:
            print(f"  Problem in the source: {item['source_problem']}")
        if item["sitting_mayor"]:
            print(f"  Sitting mayor: {item['sitting_mayor']}")
    for note in meta["publisher_notes"]:
        print(f"\nPublisher's note: {note}")


def main(argv: list[str] | None = None) -> int:
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("council", help="mayor and council election figures of one council")
    one.add_argument("council", nargs="+", help="for example Hamilton, 'Wellington City' or Otago")
    area = sub.add_parser("place", help="find a ward, constituency, community board or local board by name")
    area.add_argument("words", nargs="+", help="for example Albert-Eden")
    country = sub.add_parser("national", help="national totals for each kind of election (2019 on)")
    names = sub.add_parser("councils", help="the council names that can be used")
    for command in (one, area):
        command.add_argument("--type", choices=TYPES, help="mayor, council (totals), ward (or regional constituency) or board")
    for command in (one, area, country):
        command.add_argument("--year", default=str(LATEST), help=f"{', '.join(map(str, EDITIONS))}, several with commas, or all (default {LATEST})")
    for command in (one, area, country, names):
        command.add_argument("--json", action="store_true", help="print machine-readable JSON")
    return common.run(parser, argv, SOURCE, PUBLISHER, LICENCE, answer, show)


if __name__ == "__main__":
    raise SystemExit(main())
