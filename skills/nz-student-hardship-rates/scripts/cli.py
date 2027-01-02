#!/usr/bin/env python3
"""Published StudyLink student hardship payment rates for New Zealand."""
from __future__ import annotations

import re
import sys
from datetime import date

import studylink
from studylink import ArgumentParser, SourceError, plain, rule_sections, run, show_sections

RATES = "/products/rates/jobseeker-support-student-hardship-rates.html"
DEDUCTIONS = "/products/rates/jobseeker-support-student-hardship-income-deduction-table.html"
SOURCE_URL = studylink.BASE + RATES
PRODUCT = "/products/a-z-products/jobseeker-support-student-hardship/"
PAGES = {
    "hardship": PRODUCT + "index.html",
    "break": "/in-study/break-between-study.html",
    "income": "/in-study/income/income-for-jobseeker-support-student-hardship.html",
    "parental-test": "/products/a-z-products/18-19-year-olds.html",
    "emergency-benefit": "/products/a-z-products/emergency-benefit.html",
    "shared-care": PRODUCT + "jobseeker-support-student-hardship-shared-custody.html",
    "health-condition": PRODUCT + "jobseeker-support-student-hardship-medical-exemption.html",
}
HOUSEHOLDS = {"single": "Single, no children", "single-with-children": "Single with children", "couple": "Couples"}
PAYMENT = "Jobseeker Support Student Hardship and Emergency Benefit"
INTRODUCTION = "how much you get depends on your situation."  # the one heading that has no rate under it
PAID_TO = {"total": "both partners together", "each": "each partner"}


def dollars(text: str) -> int | float | None:
    match = re.fullmatch(r"\$ ?(\d[\d,]*(?:\.\d{1,2})?)", text.strip())
    if not match:
        return None
    value = float(match[1].replace(",", ""))
    return int(value) if value.is_integer() else value


def words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", plain(text))


def table_rates(situation: str, table: list[list[str]], notes: list[str], skipped: list[str]) -> list[dict]:
    """The rows of one rate table. Columns are found by heading because they move between tables."""
    heads = [plain(cell) for cell in table[0]] if table else []
    if heads.count("after tax") != 1 or heads.count("before tax") != 1 or len(table) < 2:
        skipped.append(f"{situation}: the table no longer has after tax and before tax columns")
        return []
    after, before = heads.index("after tax"), heads.index("before tax")
    label_at = next((i for i in range(len(heads)) if i not in (after, before)), None)
    results = []
    for row in table[1:]:
        values = [dollars(row[i]) if len(row) == len(heads) else None for i in (after, before)]
        label = (row[label_at] or None) if label_at is not None and len(row) == len(heads) else None
        if None in values or values[0] > values[1] or (label_at is not None and not label):
            skipped.append(f"{situation}: unreadable row '{' | '.join(row)}'")
            continue
        couple = words(situation)[:1] == ["partner"]
        if couple and plain(label or "") not in PAID_TO:
            skipped.append(f"{situation}: row '{' | '.join(row)}' does not say whether it is the total or each")
            continue
        results.append({"situation": situation, "detail": label, "after_tax": values[0], "before_tax": values[1],
                        "unit": "NZD", "per": "week", "paid_to": PAID_TO[plain(label)] if couple else "the student",
                        "notes": notes})
    return results


def read_rates(page) -> tuple[list[dict], list[str], list[str]]:
    """Every rate on the page, the headings seen, and what could not be read."""
    results, situations, skipped = [], [], []
    for section in page.sections:
        situation = section["path"][-1] if section["path"] else ""
        if not situation or plain(situation) == INTRODUCTION:
            continue
        situations.append(situation)
        rows = [row for table in section["tables"] for row in table_rates(situation, table, section["lines"], skipped)]
        stay = re.search(r"your benefit rate will reduce to \$([\d,.]*\d) after tax", plain(" ".join(section["lines"])))
        if not section["tables"] and stay:
            rows = [{"situation": situation, "detail": None, "after_tax": dollars("$" + stay[1]), "before_tax": None,
                     "unit": "NZD", "per": "week", "paid_to": "the student", "notes": section["lines"]}]
        elif not section["tables"]:
            skipped.append(f"{situation}: no rate under this heading")
        results += rows
    return results, situations, skipped


def after_adjustment(modified: str | None, consequence: str) -> str | None:
    """A warning when a page has not changed since the last 1 April adjustment."""
    today = studylink.today()
    last = date(today.year if today >= date(today.year, 4, 1) else today.year - 1, 4, 1)
    # The 1 April rates are put up in the weeks before that date.
    if modified and date.fromisoformat(modified) >= last.replace(month=3, day=1):
        return None
    return (f"This page was last changed {modified or 'on an unknown date'}, before the 1 April {last.year} adjustment. "
            f"{consequence}")


def rates(args):
    page = studylink.fetch(RATES)
    results, situations, skipped = read_rates(page)
    if all(row["before_tax"] is None for row in results):  # the hospital sentence alone is not the rate list
        raise SourceError(6, f"no rate table could be read from {page.url}: {'; '.join(skipped) or 'the page has changed'}")
    if args.situation:
        asked = words(args.situation)
        chosen = [s for s in situations if asked and all(word in words(s) for word in asked)]
        if not chosen:
            raise SourceError(2, f"no situation is called '{args.situation}'. StudyLink lists: {'; '.join(situations)}")
        results = [row for row in results if row["situation"] in chosen]
        skipped = [line for line in skipped if any(line.startswith(s + ":") for s in chosen)]
        if not results:
            raise SourceError(6, f"the rate for {'; '.join(chosen)} could not be read: {'; '.join(skipped)}")
    warning = after_adjustment(page.modified, "The rates may be out of date.")
    extra = {"source_url": page.url, "payment": PAYMENT, "situations": situations, "total": len(results),
             "partial": bool(skipped), "skipped": skipped, "warnings": [warning] if warning else []}
    if page.modified:
        extra["latest_data"] = page.modified
    return results, extra


def deduction_table(section, skipped) -> dict | None:
    """One income deduction table with the rule printed above it."""
    name = section["path"][-1]
    if len(section["tables"]) != 1 or not section["tables"][0]:
        skipped.append(f"{name}: one table was expected, {len(section['tables'])} found")
        return None
    heads, *body = section["tables"][0]
    if (len(heads) != 2 or plain(heads[0]) != "gross income (before tax)"
            or not plain(heads[1]).startswith("amount deducted from benefit payment")):
        skipped.append(f"{name}: the column headings have changed")
        return None
    rows = []
    for row in body:
        values = [dollars(cell) for cell in row]
        if len(values) != 2 or None in values:
            skipped.append(f"{name}: unreadable row '{' | '.join(row)}'")
        else:
            rows.append({"gross_income": values[0], "deducted": values[1]})
    if not rows:
        return None
    if any(b["gross_income"] <= a["gross_income"] for a, b in zip(rows, rows[1:])):
        skipped.append(f"{name}: the incomes are out of order")
        return None
    each = "(each)" in plain(heads[1])
    return {"household": name, "columns": heads, "unit": "NZD", "per": "week",
            "income_counted": "both partners' income together, before tax" if each else "income before tax",
            "deducted_from": "each partner's benefit" if each else "the benefit",
            "rule": section["lines"], "total_rows": len(rows), "rows": rows}


def near(table: dict, income: float) -> None:
    """Keep the printed row for this income, or the printed rows on either side. Nothing is worked out in between."""
    rows = table["rows"]
    exact = [r for r in rows if r["gross_income"] == income]
    below = [r for r in rows if r["gross_income"] < income][-1:]
    above = [r for r in rows if r["gross_income"] > income][:1]
    if exact:
        table.update(rows=exact, match="exact")
        return
    table.update(rows=below + above, match="between rows" if below and above else "above the last row" if below
                 else "below the first row")


def deductions(args):
    if args.income is not None and not 0 <= args.income < 100_000:
        raise SourceError(2, "--income must be a weekly amount before tax, from 0 to 100000")
    page = studylink.fetch(DEDUCTIONS)
    skipped: list[str] = []
    tables = [deduction_table(s, skipped) for s in page.sections if s["path"] and len(s["path"]) == 1]
    results = [table for table in tables if table]
    if not results:
        raise SourceError(6, f"no deduction table could be read from {page.url}: {'; '.join(skipped)}")
    names = [plain(HOUSEHOLDS[h]) for h in (args.household or HOUSEHOLDS)]
    for household in args.household or HOUSEHOLDS:
        if not any(plain(t["household"]) == plain(HOUSEHOLDS[household]) for t in results):
            if not any(line.startswith(HOUSEHOLDS[household] + ":") for line in skipped):
                skipped.append(f"{HOUSEHOLDS[household]}: this table is no longer on the page")
    if args.household:
        results = [t for t in results if plain(t["household"]) in names]
        skipped = [line for line in skipped if plain(line.split(":")[0]) in names]
        if not results:
            raise SourceError(6, f"the table asked for could not be read: {'; '.join(skipped)}")
    if args.income is not None:
        for table in results:
            near(table, args.income)
    # The page's own notice that the tables are only an estimate stands above the first heading.
    warnings = [line for s in page.sections if not s["path"] for line in s["lines"]]
    old = after_adjustment(page.modified, "The rates page can be newer than these tables.")
    extra = {"source_url": page.url, "payment": PAYMENT, "total": len(results), "partial": bool(skipped),
             "skipped": skipped, "warnings": warnings + ([old] if old else [])}
    if page.modified:
        extra["latest_data"] = page.modified
    return results, extra


def rules(args):
    page = studylink.fetch(PAGES[args.page])
    results = rule_sections(page, args.find)
    if not results and not rule_sections(page):
        raise SourceError(6, f"{page.url} no longer has any text to read")
    extra = {"source_url": page.url, "total": len(results)}
    if page.modified:
        extra["latest_data"] = page.modified
    if not results:
        extra["warnings"] = [f"No section of this page mentions '{args.find}'."]
    return results, extra


def cash(value) -> str:
    return "not published" if value is None else f"${value:,.2f}"


def show(args, results, meta) -> None:
    if args.command == "rules":
        show_sections(results)
    elif args.command == "rates":
        print(f"{PAYMENT}, NZD per week")
        for row in results:
            detail = f" ({row['detail']})" if row["detail"] else ""
            print(f"{row['situation']}{detail}: {cash(row['after_tax'])} after tax, {cash(row['before_tax'])} before tax, "
                  f"paid to {row['paid_to']}")
        for note in dict.fromkeys(note for row in results for note in row["notes"]):
            print(f"  - {note}")
    else:
        for table in results:
            print(f"\n{table['household']}: NZD per week, deducted from {table['deducted_from']}")
            for line in table["rule"]:
                print(f"  {line}")
            if table.get("match"):
                print(f"  Printed rows for ${args.income:g}: {table['match']}")
            print("  " + " | ".join(table["columns"]))
            for row in table["rows"]:
                print(f"  {cash(row['gross_income'])} | {cash(row['deducted'])}")
        print()
    for line in meta.get("skipped", []):
        print(f"NOT READ: {line}")


def build_parser() -> ArgumentParser:
    parser = ArgumentParser(description="StudyLink student hardship payment rates (New Zealand)", allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("rates", help="weekly rates by situation, after and before tax", allow_abbrev=False)
    one.add_argument("--situation", help="words from StudyLink's heading, such as 'single 20-24' or 'partner'")
    two = sub.add_parser("deductions", help="published income deduction tables", allow_abbrev=False)
    two.add_argument("--household", action="append", choices=list(HOUSEHOLDS), help="only this table; repeatable")
    two.add_argument("--income", type=float, help="weekly income before tax: only the printed rows at or beside it")
    three = sub.add_parser("rules", help="the wording of one StudyLink page about the payment", allow_abbrev=False)
    three.add_argument("page", choices=list(PAGES))
    three.add_argument("--find", help="only the sections that mention this phrase")
    for command, action in ((one, rates), (two, deductions), (three, rules)):
        command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
        command.set_defaults(action=action)
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(argv, build_parser(), lambda args: args.action(args), show, SOURCE_URL)


if __name__ == "__main__":
    sys.exit(main())
