#!/usr/bin/env python3
"""Look up New Zealand's official greenhouse gas emission factors by activity."""
from __future__ import annotations

import csv
import html
import io
import re
from collections import OrderedDict

from source import Answer, Parser, SkillError, fetch, positive, remember, run

SITE = "https://measuringemissionsguide.environment.govt.nz"
FILES = f"{SITE}/files_download.html"
HOSTS = ("measuringemissionsguide.environment.govt.nz",)
PUBLISHER = "Ministry for the Environment"
LICENCE = ("CC BY 4.0 unless indicated otherwise, third-party material excepted. From the copyright statement the guide links to "
           "(environment.govt.nz/about-this-site/copyright). Some travel and freight factors come from the UK government.")
COLUMNS = ["Page", "Section", "SubSection", "EmissionsFactorLabel", "Unit", "UUID", "Type", "Assumptions", "GHG", "EmissionFactor", "Uncertainties"]
GASES = {"GHG_CO2_KGCO2_e": "carbon_dioxide", "GHG_CH4_KGCO2_e": "methane", "GHG_N2O_KGCO2_e": "nitrous_oxide", "GHG_BCO2_KGCO2_e": "biogenic_carbon_dioxide"}
TOTAL = "GHG_TOTAL_KGCO2_e"
DAY = 86400
NOTES = (
    "National average factors for organisations measuring their emissions. The guide says they are not appropriate for an emissions trading scheme, a life-cycle assessment or a product carbon footprint.",
    "The total already includes the separate gases. Do not add them to it.",
)
FARM_NOTE = "Livestock factors are per animal per year, and split over three sections: enteric fermentation, manure management and agricultural soils. The guide says actual emissions for an individual farm will differ with liveweight, productivity and feed, and points to Ag Matters for farm tools."


def words(fragment: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragment)).split())


def parse_files(page: str) -> dict:
    """Find the current file, its version and date, because the file name changes with each release."""
    current = page.split("Historical downloads", 1)[0]
    found = []
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", current, re.S):
        cells = [words(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
        link = re.search(r'href="(files/emission_factors_\d{4}_v\d+_long\.csv)"', row)
        if link and len(cells) == 5 and re.fullmatch(r"\d{4}-\d{2}-\d{2}", cells[0]) and re.fullmatch(r"\d{4}\.\d+", cells[1]):
            found.append({"published": cells[0], "version": cells[1], "url": f"{SITE}/{link[1]}"})
    if "Historical downloads" not in page or len(found) != 1:
        raise SkillError(6, "source format changed: the files page does not list one current emission factor file")
    return found[0]


def parse_factors(body: bytes) -> list:
    """Group the rows, one for each gas, into one record for each factor."""
    try:
        rows = list(csv.reader(io.StringIO(body.decode("utf-8-sig")), strict=True))
    except (UnicodeDecodeError, csv.Error) as exc:
        raise SkillError(6, "source format changed or truncated: the emission factor file is not a valid CSV") from exc
    if not rows or rows[0] != COLUMNS:
        raise SkillError(6, f"source format changed: unexpected columns {rows[0][:12] if rows else 'none'}")
    grouped: OrderedDict = OrderedDict()
    for number, row in enumerate(rows[1:], 2):
        if len(row) != len(COLUMNS):
            raise SkillError(6, f"source format changed: row {number} has {len(row)} columns, expected {len(COLUMNS)}")
        category, section, subsection, label, unit, factor_id, _, assumptions, gas, value, uncertainty = (" ".join(c.split()) for c in row)
        if not (category and label and unit and factor_id) or gas not in (*GASES, TOTAL):
            raise SkillError(6, f"source format changed: row {number} has no label, unit or known gas")
        if value and not re.fullmatch(r"-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?", value):
            raise SkillError(6, f"source format changed: row {number} has the value {value!r}")
        # A few factors are listed under two sections with the same ID.
        item = grouped.setdefault((factor_id, section), {
            "id": factor_id, "category": category, "section": section, "subsection": subsection, "activity": label, "assumptions": assumptions if assumptions not in ("", "Unknown") else None,
            "total": None, "unit": f"kg CO2-e per {unit.removeprefix('per ').replace('$', 'NZ dollar')}", "by_gas": {}, "uncertainty": None, "_seen": set()})
        if gas in item["_seen"] or item["activity"] != label:
            raise SkillError(6, f"source format changed: factor {factor_id} is repeated")
        item["_seen"].add(gas)
        number_value = float(value) if value else None
        if gas == TOTAL:
            item["total"], item["uncertainty"] = number_value, uncertainty if uncertainty not in ("", "Unknown") else None
        else:
            item["by_gas"][GASES[gas]] = number_value
    for item in grouped.values():
        seen = item.pop("_seen")
        if TOTAL not in seen:
            raise SkillError(6, f"source format changed: factor {item['id']} has no total")
        item["by_gas"] = {gas: item["by_gas"][gas] for gas in GASES.values() if gas in item["by_gas"]}
        parts = [item["by_gas"].get(g) for g in ("carbon_dioxide", "methane", "nitrous_oxide")]
        if None not in parts and item["total"] is not None and abs(sum(parts) - item["total"]) > max(0.01, abs(item["total"]) * 0.01):
            raise SkillError(6, f"the gases do not add up to the total for factor {item['id']}, so the file was not read reliably")
    if not grouped:
        raise SkillError(6, "the emission factor file is empty")
    return list(grouped.values())


def load() -> tuple:
    page = fetch(FILES, hosts=HOSTS, accept="text/html", cache_key=FILES, max_age=DAY)
    info = parse_files(page.body.decode("utf-8", "replace"))
    remember(FILES, page)
    data = fetch(info["url"], hosts=HOSTS, cache_key=info["url"] + info["version"], timeout=60)
    factors = parse_factors(data.body)
    if len(factors) < 500:
        raise SkillError(6, f"the emission factor file holds only {len(factors)} factors, so it looks incomplete")
    remember(info["url"] + info["version"], data)
    return info, factors, data.retrieved_at


def answer(results: list, info: dict, retrieved: str, extra: dict, notes: tuple = ()) -> Answer:
    if any(r.get("unit", "").endswith("per head") for r in results):
        notes += (FARM_NOTE,)
    if any(r.get("unit", "").endswith("kg N") for r in results):
        notes += ("Nitrogen fertiliser factors are per kilogram of nitrogen, not per kilogram of product.",)
    blank = [r["activity"] for r in results if "total" in r and r["total"] is None]
    if blank:
        notes = (f"PARTIAL: the file gives no total for {'; '.join(blank)}. That is not a factor of zero.",) + notes
        extra = {**extra, "complete": False}
    if any((r.get("total") or 0) < 0 for r in results):
        notes += ("A negative factor is carbon removed from the air. It is not a carbon credit.",)
    if any("radiative forcing" in f"{r.get('section')} {r.get('subsection')} {r.get('activity')}".lower() for r in results):
        notes += ("Air travel and freight have versions with and without radiative forcing. Say which one you used.",)
    return Answer(results, info["url"], retrieved, f"version {info['version']}, published {info['published']}", NOTES + notes, extra)


def cmd_search(args) -> Answer:
    info, factors, retrieved = load()
    terms = args.text.lower().split()
    if not terms:
        raise SkillError(2, "give some text to search for")
    pool = factors
    if args.category:
        names = sorted({f["category"] for f in factors})
        chosen = [n for n in names if args.category.lower() in n.lower()]
        if not chosen:
            raise SkillError(2, f"unknown category {args.category!r}. Categories: {'; '.join(names)}")
        pool = [f for f in factors if f["category"] in chosen]
    found = [f for f in pool if all(t in f"{f['category']} {f['section']} {f['subsection']} {f['activity']}".lower() for t in terms)]
    if not found:
        raise SkillError(2, f"no factor matches {args.text!r}. Try fewer or simpler words, or run `categories`.")
    # Put factors whose own name matches ahead of those matched by their section.
    found.sort(key=lambda f: not all(t in f["activity"].lower() for t in terms))
    shown = found[:args.limit]
    return answer(shown, info, retrieved, {"total_matches": len(found), "returned": len(shown), "complete": len(shown) == len(found)},
                  ("Several factors can share a name. Check the category, section and unit.",) if len(found) > 1 else ())


def cmd_factor(args) -> Answer:
    info, factors, retrieved = load()
    found = [f for f in factors if f["id"].lower() == args.id.strip().lower()]
    if not found:
        raise SkillError(2, f"no factor has the ID {args.id!r} in version {info['version']}. Use `search` to find one.")
    return answer(found, info, retrieved, {"complete": True})


def cmd_categories(args) -> Answer:
    info, factors, retrieved = load()
    groups: OrderedDict = OrderedDict()
    for f in factors:
        entry = groups.setdefault(f["category"], {"category": f["category"], "factors": 0, "sections": []})
        entry["factors"] += 1
        if f["section"] not in entry["sections"]:
            entry["sections"].append(f["section"])
    return answer(list(groups.values()), info, retrieved, {"factors_in_file": len(factors), "complete": True})


def build() -> Parser:
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    def add(name: str, handler, text: str) -> Parser:
        command = sub.add_parser(name, help=text, description=text)
        command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
        command.set_defaults(run=handler)
        return command

    command = add("search", cmd_search, "find factors whose name or section holds every word")
    command.add_argument("text", help="such as 'dairy cattle', 'regular petrol' or 'electricity 2025'")
    command.add_argument("--category", help="part of a category name, such as Fuel or Agriculture")
    command.add_argument("--limit", type=positive, default=20)
    add("factor", cmd_factor, "one factor by its ID").add_argument("id")
    add("categories", cmd_categories, "list categories and sections")
    return parser


def main(argv: list | None = None) -> int:
    return run(build(), FILES, PUBLISHER, LICENCE, argv)


if __name__ == "__main__":
    raise SystemExit(main())
