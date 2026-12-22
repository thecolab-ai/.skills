#!/usr/bin/env python3
"""NZ gas: field output, big users, Ahuroa storage and retailer switching."""
from __future__ import annotations

from datetime import date
from typing import Any

from support import ArgumentParser, SkillError, day, fetch, number, one_of, page, positive, run
from workbook import excel_date, read_sheet

BASE = "https://weblink.blob.core.windows.net/$web/"
HOSTS = ("weblink.blob.core.windows.net",)
LANDING = "https://www.gasindustry.co.nz/data/resources/"
PUBLISHER = "Gas Industry Company"
LICENCE = ("Free to reproduce if accurate, not misleading and acknowledged: "
           "https://www.gasindustry.co.nz/secondary-nav/terms-and-conditions/")
FIELDS = ("Pohokura", "Maui", "McKee/Mangahewa", "Turangi and Kowhai", "Kupe", "Kapuni", "Kaimiro", "Mokoia", "Cheal", "Sidewinder")
PIPELINE_USERS = {
    "Methanex Motunui": "methanol",
    "Methanex Waitara Valley": "methanol",
    "Huntly Power Station": "electricity",
    "TCC": "electricity",
    "Stratford peaker": "electricity",
    "Junction Road": "electricity",
    "Te Rapa": "cogeneration",
}
OTHER_USERS = {
    "Ballance": "fertiliser",
    "Glenbrook": "steel",
    "Kinleith": "pulp mill",
    "Marsden Point": "oil refinery (closed 2022)",
    "subtotal Fonterra": "dairy",
}
RENAMED = {"subtotal Fonterra": "Fonterra (all sites)", "TCC": "Taranaki Combined Cycle (TCC)"}
FLOW_UNITS = "terajoules a day"
FIELD_NOTE = (
    "Only gas on publicly reported pipelines is counted, so the listed total is not all NZ production. "
    "The publisher is not confident the Kapuni figure captures that field. The workbook does not print its unit; "
    "terajoules is taken from the publisher's storage file."
)
USER_NOTE = "Large sites metered on the main pipelines only. Homes, businesses and smaller factories are not included."
STALE_DAYS = 14


def book(name: str, page_name: str) -> tuple[bytes, dict[str, Any]]:
    url = BASE + name
    return fetch(url, HOSTS), {"source_url": url, "source_page": LANDING + page_name}


def aged(extra: dict[str, Any], latest: str, limit: int = STALE_DAYS) -> dict[str, Any]:
    age = (date.today() - date.fromisoformat(latest)).days
    extra.update(latest_data=latest, data_age_days=age)
    if age > limit:
        extra["stale_warning"] = f"The newest figures are {age} days old; this source normally updates more often."
    return extra


def flows(body: bytes, sheet: str, names: tuple[str, ...]) -> dict[str, dict[str, float | None]]:
    """{date: {name: terajoules}}"""
    header, rows = read_sheet(body, sheet, ("Date", *names))
    unknown = [name for name in header if name and name not in ("Date", *FIELDS, *PIPELINE_USERS, *OTHER_USERS)]
    if unknown:
        raise SkillError(6, f"schema failure: sheet {sheet!r} has new column(s), so totals would be short: {', '.join(unknown)}")
    table: dict[str, dict[str, float | None]] = {}
    for row in rows:
        when = excel_date(row["Date"], "Date")
        if when in table:
            raise SkillError(6, f"schema failure: {sheet} lists {when} twice")
        table[when] = {name: number(row[name], name) if row[name] else None for name in names}
    return table


def check_range(args) -> None:
    if args.start and args.end and args.start > args.end:
        raise SkillError(2, "--from must be on or before --to")


def flow_rows(table: dict[str, dict[str, float | None]], names: list[str], args, label: str) -> list[dict[str, Any]]:
    dates = sorted(table)
    if args.start or args.end or args.by != "day":
        chosen = [d for d in dates if (not args.start or d >= args.start) and (not args.end or d <= args.end)]
    else:
        chosen = dates[-1:]
    if not chosen:
        raise SkillError(2, f"no days in that range; data runs from {dates[0]} to {dates[-1]}")
    if args.by == "day":
        return [{"date": d, label: RENAMED.get(name, name), "terajoules": None if table[d][name] is None else round(table[d][name], 1)} for d in chosen for name in names]
    width = 4 if args.by == "year" else 7
    rows = []
    for period in dict.fromkeys(d[:width] for d in chosen):
        for name in names:
            known = [table[d][name] for d in chosen if d[:width] == period and table[d][name] is not None]
            rows.append({"period": period, label: RENAMED.get(name, name), "average_terajoules_a_day": round(sum(known) / len(known), 1) if known else None,
                         "total_terajoules": round(sum(known)) if known else None, "days": len(known)})
    return rows


def add_total(rows: list[dict[str, Any]], label: str, total: str) -> list[dict[str, Any]]:
    """After each day or period, the sum of the rows listed for it."""
    out, group = [], []
    for index, row in enumerate(rows):
        out.append(row)
        group.append(row)
        key = "date" if "date" in row else "period"
        if index + 1 == len(rows) or rows[index + 1][key] != row[key]:
            summary = {key: row[key], label: total}
            for measure in ("terajoules", "average_terajoules_a_day", "total_terajoules"):
                if measure in row:
                    values = [item[measure] for item in group]
                    summary[measure] = None if None in values else round(sum(values), 1)
            if "days" in row:
                summary["days"] = min(item["days"] for item in group)
            out.append(summary)
            group = []
    return out


def flow_columns(args, label: str) -> tuple[str, ...]:
    return ("date", label, "terajoules") if args.by == "day" else ("period", label, "average_terajoules_a_day", "total_terajoules", "days")


def finish(rows: list[dict[str, Any]], extra: dict[str, Any], limit: int) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Oldest first; a limit keeps the newest rows."""
    kept, counts = page(rows[::-1], limit)
    return kept[::-1], {**extra, **counts}


def cmd_production(args):
    check_range(args)
    body, extra = book("ProductionConsumption.xlsx", "gas-production-and-consumption/")
    table = flows(body, "Prod_Cons", FIELDS)
    names = [one_of(args.field, FIELDS, "gas field")] if args.field else list(FIELDS)
    rows = flow_rows(table, names, args, "field")
    if not args.field:
        rows = add_total(rows, "field", "Total of listed fields")
    extra.update(units=FLOW_UNITS, note=FIELD_NOTE)
    rows, extra = finish(rows, aged(extra, max(table)), args.limit)
    return rows, extra, flow_columns(args, "field")


def cmd_users(args):
    check_range(args)
    body, extra = book("ProductionConsumption.xlsx", "gas-production-and-consumption/")
    uses = {**PIPELINE_USERS, **OTHER_USERS}
    first = flows(body, "Prod_Cons", tuple(PIPELINE_USERS))
    second = flows(body, "Rep Major Users", tuple(OTHER_USERS))
    if set(first) != set(second):
        raise SkillError(6, "schema failure: the two user sheets cover different days")
    table = {d: {**first[d], **second[d]} for d in first}
    names = [name for name in uses if not args.name or args.name.casefold() in f"{name} {RENAMED.get(name, '')}".casefold()]
    if not names:
        raise SkillError(2, f"no big user matches {args.name!r}. Choose from: {'; '.join(RENAMED.get(n, n) for n in uses)}")
    rows = flow_rows(table, names, args, "user")
    lookup = {RENAMED.get(name, name): use for name, use in uses.items()}
    for row in rows:
        row["use"] = lookup[row["user"]]
    if len(names) > 1:
        rows = add_total(rows, "user", "Total of users shown")
    extra.update(units=FLOW_UNITS, note=USER_NOTE)
    rows, extra = finish(rows, aged(extra, max(table)), args.limit)
    return rows, extra, flow_columns(args, "user")


def cmd_storage(args):
    check_range(args)
    body, extra = book("AhuroaStorage.xlsx", "gas-storage/")
    columns = {"OPENING_BALANCE_TJ": "opening_tj", "CHANGE_IN_STORAGE_TJ": "change_tj", "CLOSING_BALANCE_TJ": "closing_tj", "CUSHION_GAS_TJ": "cushion_gas_tj"}
    _header, raw = read_sheet(body, "Query1", ("TRADING_DATE", *columns))
    rows = sorted(({"date": excel_date(row["TRADING_DATE"], "TRADING_DATE"),
                    **{name: round(number(row[source], source), 1) if row[source] else None for source, name in columns.items()}} for row in raw),
                  key=lambda r: r["date"])
    newest = rows[-1]["date"]
    chosen = [r for r in rows if (not args.start or r["date"] >= args.start) and (not args.end or r["date"] <= args.end)]
    if not args.start and not args.end:
        chosen = chosen[-1:]
    if not chosen:
        raise SkillError(2, f"no days in that range; data runs from {rows[0]['date']} to {newest}")
    extra.update(units="terajoules", note="Ahuroa, Taranaki: the one gas store in this source. Closing is gas in store that day; cushion gas is listed separately, as published.")
    rows, extra = finish(chosen, aged(extra, newest), args.limit)
    return rows, extra, ("date", "opening_tj", "change_tj", "closing_tj", "cushion_gas_tj")


def cmd_retailers(args):
    check_range(args)
    body, extra = book("RegistryStats.xlsx", "switching/")
    sheet = "Regional Gains and Losses" if args.region else "Gains and Losses"
    _header, raw = read_sheet(body, sheet, ("Month", *(("Region",) if args.region else ()), "Retailer", "Loss", "Gain"))
    region = one_of(args.region, {row["Region"] for row in raw}, "region") if args.region else None
    count_header, count_rows = read_sheet(body, "ACTC ICPs by Retailer", ("Month", "Total ACTC ICPs"))
    customers = {(excel_date(row["Month"], "Month"), name): int(number(row[name], name))
                 for row in count_rows for name in count_header if name not in ("Month", "Total ACTC ICPs") and row[name]}
    totals = {excel_date(row["Month"], "Month"): int(number(row["Total ACTC ICPs"], "total")) for row in count_rows}
    rows = []
    for row in raw:
        if region and row["Region"] != region:
            continue
        month = excel_date(row["Month"], "Month")
        gain, loss = (int(number(row[key], key)) if row[key] else None for key in ("Gain", "Loss"))
        item = {"month": month[:7], "retailer": row["Retailer"], "gained": gain, "lost": loss, "net": gain - loss if None not in (gain, loss) else None}
        if region:
            item["region"] = region
        else:
            item["customers_nz"] = customers.get((month, row["Retailer"]))
            count = item["customers_nz"]
            item["share_percent"] = round(100 * count / totals[month], 1) if count is not None and totals.get(month) else None
        rows.append(item)
    newest = max(row["month"] for row in rows)
    if args.retailer:
        name = one_of(args.retailer, {row["retailer"] for row in rows}, "retailer")
        rows = [row for row in rows if row["retailer"] == name]
    if args.start or args.end:
        rows = [r for r in rows if (not args.start or r["month"] >= args.start[:7]) and (not args.end or r["month"] <= args.end[:7])]
        if not rows:
            raise SkillError(2, f"no months in that range; the newest is {newest}")
    else:
        rows = [r for r in rows if r["month"] == newest]
        if not rows:
            raise SkillError(2, f"{args.retailer} has no switches in {newest}; add --from to see earlier months")
    rows.sort(key=lambda r: (r["month"], -(r["net"] if r["net"] is not None else -10**9), r["retailer"]))
    extra.update(
        units="gas connections (ICPs)",
        note=("Customers who changed retailer and kept using gas; people leaving gas altogether are not counted. A blank is a cell the source left empty. "
              "Brand mergers show as switches: Frank Energy moved to Genesis in March 2025 and MegaTEL to Nova in April 2026."),
    )
    rows, extra = finish(rows, aged(extra, f"{newest}-01", 120), args.limit)
    extra["latest_data"] = newest
    columns = ("month", "retailer", "gained", "lost", "net") + (("region",) if region else ("customers_nz", "share_percent"))
    return rows, extra, columns


def build_parser() -> ArgumentParser:
    parser = ArgumentParser(description="NZ gas: field output, big users, Ahuroa storage and retailer switching")
    sub = parser.add_subparsers(dest="command", required=True)

    def dates(item, by: bool):
        item.add_argument("--from", dest="start", type=day, help="YYYY-MM-DD; default is the newest figures only")
        item.add_argument("--to", dest="end", type=day, help="YYYY-MM-DD")
        if by:
            item.add_argument("--by", choices=("day", "month", "year"), default="day", help="averages by month or year, from 2018")
        item.add_argument("--limit", type=positive, default=120, help="newest rows to keep (default 120)")
        item.add_argument("--json", action="store_true")

    item = sub.add_parser("production", help="gas from each field")
    item.add_argument("--field", help="e.g. Pohokura, Maui, Kupe")
    dates(item, True)
    item.set_defaults(func=cmd_production)
    item = sub.add_parser("users", help="gas taken by power stations, Methanex and other big sites")
    item.add_argument("--name", help="e.g. Methanex, Huntly, Fonterra")
    dates(item, True)
    item.set_defaults(func=cmd_users)
    item = sub.add_parser("storage", help="gas in the Ahuroa store")
    dates(item, False)
    item.set_defaults(func=cmd_storage)
    item = sub.add_parser("retailers", help="customers gained and lost by each gas retailer, by month")
    item.add_argument("--region", help="e.g. Auckland, Wellington, Taranaki")
    item.add_argument("--retailer", help="e.g. Genesis")
    dates(item, False)
    item.set_defaults(func=cmd_retailers)
    return parser


def main(argv: list[str] | None = None) -> int:
    return run("nz-gas-market", build_parser(), argv, LANDING, PUBLISHER, LICENCE)


if __name__ == "__main__":
    raise SystemExit(main())
