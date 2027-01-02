#!/usr/bin/env python3
"""Public Service, wider public sector and private sector workforce by New Zealand region."""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import psc  # noqa: E402
import skillbase as base  # noqa: E402

HOSTS = {"www.publicservice.govt.nz"}
PAGE = "https://www.publicservice.govt.nz/data/workforce-data/public-sector-composition/regional-workforce"
PUBLISHER = "Public Service Commission Te Kawa Mataaho"
LICENCE = "CC BY 4.0"
SECTORS = {"SoEs": "State-owned enterprises", "Other Govt Entities": "Other government entities", "Public Service": "Public Service", "Health Sector": "Health sector",
           "Education Sector": "Education sector", "Local Government": "Local government", "Private Sector": "Private sector"}
ORDER = ["Public Service", "Health sector", "Education sector", "Local government", "State-owned enterprises", "Other government entities", "Private sector"]
REGIONS = {"All": "New Zealand", "Area Outside": "Area outside the regions"}
ALIASES = {"manawatu whanganui": "Manawatu-Wanganui", "horizons": "Manawatu-Wanganui", "whanganui": "Manawatu-Wanganui", "all": "New Zealand", "nz": "New Zealand",
           "national": "New Zealand"}
SECTOR_ALIASES = {"soe": "State-owned enterprises", "soes": "State-owned enterprises", "council": "Local government", "councils": "Local government",
                  "public servants": "Public Service"}
NOTE = ("Employees are headcounts for the year shown; the file gives no day or month, and most sectors are rounded to the nearest hundred or ten. "
        "The Public Service is departments only, so it does not include health, education, councils, police or defence.")


def build_parser():
    root = base.Parser(description=__doc__)
    commands = root.add_subparsers(dest="command", required=True, parser_class=base.Parser)
    command = commands.add_parser("region", help="employees by sector in one region")
    command.add_argument("region", nargs="+", help="region, or 'New Zealand'")
    command.add_argument("--year", type=int, help="2000 on (default latest)")
    command = commands.add_parser("sector", help="employees in one sector, by region")
    command.add_argument("sector", nargs="+", help="such as 'health' or 'local government'")
    command.add_argument("--year", type=int, help="2000 on (default latest)")
    command = commands.add_parser("history", help="employees in one region and sector, every year")
    command.add_argument("--region", default="New Zealand", help="region (default New Zealand)")
    command.add_argument("--sector", default="Public Service", help="sector (default Public Service)")
    command = commands.add_parser("fte", help="full-time equivalent Public Service staff at 30 June, by region")
    command.add_argument("--region", help="one region, every year")
    command.add_argument("--year", type=int, help="2000 on (default latest)")
    for command in commands.choices.values():
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return root


def load(name: str, columns: tuple[str, ...], read) -> tuple[dict, dict]:
    """({(year, region, sector or None): value}, meta). `read` turns a row into (year, region, sector, value)."""
    url = psc.link(base.get_text(PAGE, HOSTS), name)
    data, skipped = {}, []
    for number, row in enumerate(psc.table(base.get_bytes(url, HOSTS), *columns), 2):
        year, region, sector, value = read(row)
        if not re.fullmatch(r"20\d\d", year or "") or not region or value is None or value < 0:
            skipped.append({"line": number, "row": " | ".join(row.values()), "reason": "no year, region or number"})
            continue
        key = (int(year), REGIONS.get(region, region), sector)
        if key in data:
            raise base.SourceChanged(f"the file repeats {key}")
        data[key] = value
    if not data:
        raise base.SourceChanged("no figures could be read from the file")
    return data, base.mark_partial({**base.provenance(PAGE, PUBLISHER, licence=LICENCE), "file_url": url}, skipped)


def headcount():
    data, meta = load(r"Public-Sector-Workforce-headcount.*\.csv", ("Year", "Regional Council", "Sector", "Employees"),
                      lambda r: (r["Year"], r["Regional Council"], SECTORS.get(r["Sector"], r["Sector"]), psc.number(r["Employees"])))
    latest = max(year for year, _, _ in data)
    if len({key for key in data if key[0] == latest}) < 100:
        raise base.SourceChanged(f"the file has too few rows for {latest}; it may be cut short")
    return data, {**meta, "latest_data": str(latest), "unit": "employees (headcount)", "note": NOTE}


def pick(query: str, names, what: str) -> str:
    aliases = SECTOR_ALIASES if what == "sector" else ALIASES
    try:
        return psc.choose(aliases.get(psc.fold(query), query), list(dict.fromkeys(names)), what)
    except psc.NoMatch as exc:
        raise base.InputError(str(exc)) from None


def year_of(wanted: int | None, data: dict) -> int:
    years = sorted({key[0] for key in data})
    if wanted is None:
        return years[-1]
    if wanted not in years:
        raise base.InputError(f"no figures for {wanted}; the file covers {years[0]} to {years[-1]}")
    return wanted


def rank(name: str) -> tuple:
    return (ORDER.index(name) if name in ORDER else len(ORDER), name)


def last(name: str) -> tuple:
    """Regions by name, then the leftovers, then the national figure."""
    return (name == "New Zealand", name in {"Overseas", "Unknown", "Area outside the regions"}, name)


def explain(rows: list[dict], meta: dict, asked: str) -> tuple[list[dict], dict]:
    if not rows:
        meta["not_counted"] = f"The file has no figure for {asked}. That means not counted, not zero."
    return rows, meta


def region(args):
    data, meta = headcount()
    name = pick(" ".join(args.region), sorted({r for _, r, _ in data}, key=last), "region")
    year = year_of(args.year, data)
    rows = [{"sector": s, "region": r, "year": y, "employees": v} for (y, r, s), v in data.items() if r == name and y == year]
    if name in {"Overseas", "Unknown"}:
        meta["coverage"] = f"The source counts '{name}' for the Public Service only."
    return explain(sorted(rows, key=lambda row: rank(row["sector"])), meta, f"{name} in {year}")


def sector(args):
    data, meta = headcount()
    name = pick(" ".join(args.sector), sorted({s for _, _, s in data}, key=rank), "sector")
    year = year_of(args.year, data)
    rows = [{"region": r, "sector": s, "year": y, "employees": v} for (y, r, s), v in data.items() if s == name and y == year]
    return sorted(rows, key=lambda row: last(row["region"])), meta


def history(args):
    data, meta = headcount()
    place = pick(args.region, sorted({r for _, r, _ in data}, key=last), "region")
    name = pick(args.sector, sorted({s for _, _, s in data}, key=rank), "sector")
    rows = [{"year": y, "region": r, "sector": s, "employees": v} for (y, r, s), v in data.items() if (r, s) == (place, name)]
    return explain(sorted(rows, key=lambda row: row["year"]), meta, f"{name} in {place}")


def fte(args):
    if args.region and args.year is not None:
        raise base.InputError("use --region or --year, not both")
    data, meta = load(r"Public-Service-staff-by-region.*\.csv", ("Full Time Equivalent", "Region (Name)", "SURVEY_YEAR"),
                      lambda r: ((r["SURVEY_YEAR"][:4] if re.fullmatch(r"\d{4}-06-30", r["SURVEY_YEAR"]) else ""), r["Region (Name)"], None, psc.number(r["Full Time Equivalent"])))
    latest = max(key[0] for key in data)
    if len([key for key in data if key[0] == latest]) < 16:
        raise base.SourceChanged(f"the file has too few regions for {latest}; it may be cut short")
    meta |= {"latest_data": f"{latest}-06-30", "unit": "full-time equivalent staff in Public Service departments at 30 June",
             "note": "Full-time equivalents, not people: two half-time staff count as one. The file has no national row."}
    rows = [{"region": r, "at": f"{y}-06-30", "fte": round(v, 1)} for (y, r, _), v in data.items()]
    if args.region:
        name = pick(args.region, sorted({r for _, r, _ in data}, key=last), "region")
        return sorted((row for row in rows if row["region"] == name), key=lambda row: row["at"]), meta
    year = year_of(args.year, data)
    return sorted((row for row in rows if row["at"].startswith(str(year))), key=lambda row: last(row["region"])), meta


def main(argv: list[str] | None = None) -> int:
    return base.run(argv, build_parser(), {"region": region, "sector": sector, "history": history, "fte": fte}, source_url=PAGE, publisher=PUBLISHER,
                    licence=LICENCE, title={"region": "sector", "sector": "region", "history": "year", "fte": "region"})


if __name__ == "__main__":
    raise SystemExit(main())
