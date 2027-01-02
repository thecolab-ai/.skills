#!/usr/bin/env python3
"""Public Service redundancies, performance pay, salary costs and staff paid over $100,000, by June year."""
from __future__ import annotations

import html
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import psc  # noqa: E402
import skillbase as base  # noqa: E402

HOSTS = {"www.publicservice.govt.nz"}
PAGE = "https://www.publicservice.govt.nz/data/workforce-data/remuneration-pay/workforce-costs"
PUBLISHER = "Public Service Commission Te Kawa Mataaho"
LICENCE = "CC BY 4.0"
WHOLE = "Public Service"
DEPARTMENTS = "Public Service means departments and departmental agencies, not health, schools, police, defence or councils."
ACRONYMS = {
    "msd": "Social Development", "mbie": "Business Innovation Employment", "doc": "Conservation", "dia": "Internal Affairs", "ird": "Inland Revenue",
    "ir": "Inland Revenue", "mpi": "Primary Industries", "mfat": "Foreign Affairs and Trade", "moh": "Health", "moe": "Education", "moj": "Justice",
    "dpmc": "Prime Minister and Cabinet", "linz": "Land Information NZ", "tpk": "Te Puni Kōkiri", "ot": "Oranga Tamariki", "sfo": "Serious Fraud Office",
    "ero": "Education Review Office", "gcsb": "Government Communications Security Bureau", "nzsis": "NZ Security Intelligence Service",
    "sis": "NZ Security Intelligence Service", "mfe": "Environment", "hud": "Housing and Urban Development", "mch": "Culture and Heritage", "mot": "Transport",
    "mcert": "Cities, Environment, Regions and Transport", "nema": "National Emergency Management Agency", "psc": "Public Service Commission Te Kawa Mataaho",
    "mpp": "Pacific Peoples", "stats nz": "Statistics NZ", "sia": "Social Investment Agency", "mod": "Defence", "whaikaha": "Ministry of Disabled People",
    "mfw": "Manatū Wāhine Ministry for Women", "women": "Manatū Wāhine Ministry for Women",
}


def build_parser():
    root = base.Parser(description=__doc__)
    commands = root.add_subparsers(dest="command", required=True, parser_class=base.Parser)
    command = commands.add_parser("redundancies", help="staff made redundant, by department")
    command.add_argument("agency", nargs="*", help="one department, every year (default every department, latest year)")
    command.add_argument("--year", type=int, help="June year, 2000 on")
    command = commands.add_parser("payments", help="redundancy cost, performance pay and superannuation across the Public Service")
    command.add_argument("--year", type=int, help="June year, 2000 on (default every year)")
    command = commands.add_parser("salary-cost", help="approximate base salary cost, in total or by occupation")
    command.add_argument("--occupation", help="one occupation group, every year")
    command.add_argument("--year", type=int, help="every occupation group in one June year")
    command = commands.add_parser("over-100k", help="staff paid $100,000 or more, by $10,000 band")
    command.add_argument("--year", type=int, help="June year (default latest)")
    commands.add_parser("crown", help="total spending on staff by core Crown and total Crown")
    for command in commands.choices.values():
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return root


def details(url: str | None, latest: int, unit: str, note: str) -> dict:
    return {**base.provenance(PAGE, PUBLISHER, licence=LICENCE, latest_data=f"{latest}-06-30"), **({"file_url": url} if url else {}), "unit": unit, "note": note}


def file(name: str, *columns: str) -> tuple[list[dict], str]:
    url = psc.link(base.get_text(PAGE, HOSTS), name)
    return psc.table(base.get_bytes(url, HOSTS), *columns), url


def june(text: str) -> int | None:
    return int(text[:4]) if re.fullmatch(r"20\d\d-06-30", text) else None


def check_year(wanted: int | None, years) -> int:
    years = sorted(set(years))
    if wanted is None:
        return years[-1]
    if wanted not in years:
        raise base.InputError(f"no figures for {wanted}; the file covers June years {years[0]} to {years[-1]}")
    return wanted


def pick(query: str, names, what: str) -> str:
    try:
        return psc.choose(query, sorted(set(names)), what)
    except psc.NoMatch as exc:
        raise base.InputError(str(exc)) from None


def agency_name(query: str, names) -> str:
    """The file says 'Social Development' for the Ministry of Social Development (MSD)."""
    plain = psc.fold(query)
    if plain in ACRONYMS:
        return pick(ACRONYMS[plain], names, "department")
    if plain in {psc.fold(name) for name in names}:
        return pick(query, names, "department")
    short = re.sub(r"\bnew zealand\b", "nz", re.sub(r"^(the )?(ministry|department) (of|for) (the )?|^(the|te) (?=treasury)", "", plain))
    short = re.sub(r"\band\b", "", short) if short == "business innovation and employment" else short
    return pick(short, names, "department")


def redundancies(args):
    lines, url = file(r"Redundancy-by-agency.*\.csv", "Number Redundancies", "Org Name", "SURVEY_DATE")
    rows, skipped, seen = [], [], set()
    for line in lines:
        year, count = june(line["SURVEY_DATE"]), psc.number(line["Number Redundancies"])
        if not year or not line["Org Name"] or (count is None and line["Number Redundancies"]):
            skipped.append({"row": " | ".join(line.values()), "reason": "no June year, department or number"})
            continue
        if (year, line["Org Name"]) in seen:
            raise base.SourceChanged(f"the redundancy file repeats {line['Org Name']} in {year}")
        seen.add((year, line["Org Name"]))
        rows.append({"department": line["Org Name"], "june_year": year, "redundancies": count})
    if not any(row["department"] == WHOLE for row in rows):
        raise base.SourceChanged("the redundancy file has no Public Service total; it may be cut short")
    latest = check_year(None, (row["june_year"] for row in rows))
    if args.year is not None or not args.agency:
        year = check_year(args.year, (row["june_year"] for row in rows))
        chosen = [row for row in rows if row["june_year"] == year]
    else:
        chosen = rows
    meta = details(url, latest, "employees made redundant in the year to 30 June", DEPARTMENTS + " Departments use the names they had at the time. "
                   "Cost is not published by department.")
    if args.agency:
        name = agency_name(" ".join(args.agency), {row["department"] for row in rows})
        chosen = [row for row in chosen if row["department"] == name]
        if not chosen:
            meta["not_listed"] = f"{name} has no row in {args.year}. That does not mean it had no redundancies."
    chosen.sort(key=lambda row: (row["june_year"], row["department"] == WHOLE, psc.fold(row["department"])))
    if any(row["redundancies"] is None for row in chosen):
        meta["blank"] = "A department shown as not published (null) has no number in the file. Do not read it as zero."
    return chosen, base.mark_partial(meta, skipped)


def percent(text: str) -> float | None:
    value = psc.number(text)
    return None if value is None else round(value * 100, 2)


def payments(args):
    lines, url = file(r"PerfPay-Super-Redun.*\.csv", "Average Performance Pay", "GSF", "Kiwi Saver", "No Super", "Number Redundancies", "Percent Receiving Perf Pay",
                      "Performance Count", "Redundancy Amount", "SSRSS", "SURVEY_DATE", "Total Redundancy Cost")
    rows, skipped = [], []
    for line in lines:
        year, total = june(line["SURVEY_DATE"]), psc.number(line["Total Redundancy Cost"])
        if not year or total is None:
            skipped.append({"row": " | ".join(line.values()), "reason": "no June year or redundancy cost"})
            continue
        rows.append({"june_year": year, "redundancies": psc.number(line["Number Redundancies"]), "redundancy_cost_nzd": total,
                     "average_redundancy_nzd": psc.number(line["Redundancy Amount"]), "staff_given_performance_pay": psc.number(line["Performance Count"]),
                     "staff_given_performance_pay_percent": percent(line["Percent Receiving Perf Pay"]), "average_performance_pay_nzd": psc.number(line["Average Performance Pay"]),
                     "in_kiwisaver_percent": percent(line["Kiwi Saver"]), "in_ssrss_percent": percent(line["SSRSS"]), "in_gsf_percent": percent(line["GSF"]),
                     "in_no_scheme_percent": percent(line["No Super"])})
    if not rows:
        raise base.SourceChanged("no year could be read from the payments file")
    latest = check_year(None, (row["june_year"] for row in rows))
    if args.year is not None:
        check_year(args.year, (row["june_year"] for row in rows))
        rows = [row for row in rows if row["june_year"] == args.year]
    note = (DEPARTMENTS + " SSRSS and GSF are older state superannuation schemes. Not published (null) means the file is blank for that year.")
    return sorted(rows, key=lambda row: row["june_year"]), base.mark_partial(details(url, latest, "NZ dollars, employees and percent of employees, years to 30 June", note), skipped)


def salary_cost(args):
    if args.occupation and args.year is not None:
        raise base.InputError("use --occupation or --year, not both")
    by_group = bool(args.occupation) or args.year is not None
    note = "Approximate: full-time equivalent staff at 30 June times average base salary. It leaves out superannuation, overtime and redundancy. " + DEPARTMENTS
    if not by_group:
        lines, url = file(r"Total-Salary-Cost\.csv", "Total salary cost", "SURVEY_YEAR")
    else:
        lines, url = file(r"Total-Salary-Cost-by-Occ?p.*\.csv", "Total salary cost", "Full Time Equivalent", "HRC Occupational Group 2", "SALARY", "SURVEY_YEAR")
    rows, skipped = [], []
    for line in lines:
        year, cost = june(line["SURVEY_YEAR"]), psc.number(line["Total salary cost"])
        if not year or cost is None:
            skipped.append({"row": " | ".join(line.values()), "reason": "no June year or cost"})
            continue
        row = {"june_year": year, "occupation": line["HRC Occupational Group 2"] if by_group else "All", "salary_cost_nzd": cost}
        if by_group:
            staff = psc.number(line["Full Time Equivalent"])
            row |= {"fte": None if staff is None else round(staff, 1), "average_base_salary_nzd": psc.number(line["SALARY"])}
        rows.append(row)
    if not rows:
        raise base.SourceChanged("no year could be read from the salary cost file")
    latest = check_year(None, (row["june_year"] for row in rows))
    if args.occupation:
        name = pick(args.occupation, (row["occupation"] for row in rows), "occupation")
        rows = [row for row in rows if row["occupation"] == name]
    elif args.year is not None:
        check_year(args.year, (row["june_year"] for row in rows))
        rows = sorted((row for row in rows if row["june_year"] == args.year), key=lambda row: -row["salary_cost_nzd"])
    return sorted(rows, key=lambda row: row["june_year"]), base.mark_partial(details(url, latest, "NZ dollars a year", note), skipped)


def over_100k(args):
    lines, url = file(r"100k-plus.*\.csv", "Group", "Total Remuneration Band *", "Number of Employees", "Year")
    rows, skipped = [], []
    for line in lines:
        year = re.fullmatch(r"20\d\d/(20\d\d) \(financial year\)", line["Year"])
        band = re.fullmatch(r"\$([\d,]+)(?: ?- ?\$[\d,]+|\+)", line["Total Remuneration Band *"])
        count = psc.number(line["Number of Employees"])
        if not year or not band or count is None:
            skipped.append({"row": " | ".join(line.values()), "reason": "no year, band or number"})
            continue
        rows.append({"june_year": int(year[1]), "band": line["Total Remuneration Band *"], "from_nzd": psc.number(band[1]), "employees": count})
    if not rows:
        raise base.SourceChanged("no band could be read from the $100,000 file")
    latest = check_year(None, (row["june_year"] for row in rows))
    year = check_year(args.year, (row["june_year"] for row in rows))
    rows = sorted((row for row in rows if row["june_year"] == year), key=lambda row: row["from_nzd"])
    meta = details(url, latest, "employees, by total pay in the year to 30 June", "Total pay counts base salary, superannuation, performance pay and redundancy payments. Covers "
                   "departments, departmental agencies and six offices such as the Parliamentary Service and the Ombudsman. Chief executives are left out.")
    complete = (rows[-1]["band"].endswith("+") and
                all(row["from_nzd"] == 100000 + i * 10000 and row["band"].endswith("+") == (i == len(rows) - 1)
                    for i, row in enumerate(rows)))
    meta["all_bands_total"] = sum(row["employees"] for row in rows) if complete else None
    if not complete:
        meta["note"] += " The pay bands are incomplete or inconsistent. No total is available."
    return rows, base.mark_partial(meta, skipped)


def crown(_args):
    page = base.get_text(PAGE, HOSTS)
    tables = [t for t in re.findall(r"<table.*?</table>", page, re.S) if "Total Crown" in t and "Core Crown" in t]
    if len(tables) != 1:
        raise base.SourceChanged("the page no longer has the table of Crown personnel expenditure")
    cells = [[" ".join(html.unescape(re.sub(r"<[^>]+>", " ", cell)).split()) for cell in re.findall(r"<t[dh].*?</t[dh]>", row, re.S)] for row in re.findall(r"<tr.*?</tr>", tables[0], re.S)]
    years = next(([int(c) for c in row[1:]] for row in cells if len(row) > 2 and all(re.fullmatch(r"20\d\d", c) for c in row[1:])), None)
    found = {name: next((row[1:] for row in cells if row and row[0].startswith(name) and "($m)" in row[0]), None) for name in ("Core Crown", "Total Crown")}
    if not years or any(values is None or len(values) != len(years) for values in found.values()):
        raise base.SourceChanged("the table of Crown personnel expenditure has a new layout")
    rows = [{"june_year": year, "core_crown_nzd_million": psc.number(core.lstrip("$")), "total_crown_nzd_million": psc.number(total.lstrip("$"))}
            for year, core, total in zip(years, found["Core Crown"], found["Total Crown"])]
    skipped = [{"june_year": row["june_year"], "reason": "a figure is not a number"} for row in rows if None in row.values()]
    note = ("Everything paid to employees, from the Treasury's Financial Statements of the Government. Core Crown is departments, police, defence, Parliament's offices, "
            "the NZ Super Fund and the Reserve Bank. Total Crown adds Crown entities (health and schools among them) and state-owned enterprises.")
    return rows, base.mark_partial(details(None, max(years), "NZ$ million, years to 30 June", note), skipped)


def main(argv: list[str] | None = None) -> int:
    return base.run(argv, build_parser(), {"redundancies": redundancies, "payments": payments, "salary-cost": salary_cost, "over-100k": over_100k, "crown": crown},
                    source_url=PAGE, publisher=PUBLISHER, licence=LICENCE,
                    title={"redundancies": "department", "payments": "june_year", "salary-cost": "june_year", "over-100k": "band", "crown": "june_year"})


if __name__ == "__main__":
    raise SystemExit(main())
