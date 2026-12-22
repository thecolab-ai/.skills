#!/usr/bin/env python3
"""Look up published NZ pay and tax rates and public holiday dates, with effective dates."""
from __future__ import annotations

import argparse
import json
import sys
import unicodedata
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))

import nzfetch  # noqa: E402
import pay_pages as pages  # noqa: E402
from provenance import error_envelope, provenance, result_envelope  # noqa: E402

HOSTS = {"www.employment.govt.nz", "www.ird.govt.nz"}
EMPLOYMENT = "https://www.employment.govt.nz"
IRD = "https://www.ird.govt.nz"
WAGE = f"{EMPLOYMENT}/pay-and-hours/pay-and-wages/minimum-wage/minimum-wage-rates-and-types"
WAGE_OLD = f"{EMPLOYMENT}/pay-and-hours/pay-and-wages/minimum-wage/previous-min-wage-rates"
HOLIDAYS = f"{EMPLOYMENT}/leave-and-holidays/public-holidays/public-holidays-and-anniversary-dates"
HOLIDAYS_OLD = f"{EMPLOYMENT}/leave-and-holidays/public-holidays/previous-years-public-holidays-and-anniversary-dates"
INDIVIDUALS = f"{IRD}/income-tax/income-tax-for-individuals"
TAX = f"{INDIVIDUALS}/tax-codes-and-tax-rates-for-individuals/tax-rates-for-individuals"
LEVY = f"{INDIVIDUALS}/acc-clients-and-carers/acc-earners-levy-rates"
SAVER = f"{IRD}/kiwisaver/kiwisaver-individuals"
SAVER_CHANGES = f"{IRD}/updates/news-folder/2025/kiwisaver-changes"
SAVER_PAGES = [f"{SAVER}/growing-my-kiwisaver-account/employee-contributions-to-kiwisaver",
               f"{SAVER}/growing-my-kiwisaver-account/employer-contributions-to-kiwisaver",
               f"{SAVER}/making-changes-to-my-kiwisaver/changing-my-kiwisaver-contribution-rate/temporary-rate-reduction",
               f"{SAVER}/growing-my-kiwisaver-account/getting-the-kiwisaver-government-contribution"]
LOAN_INTEREST = f"{IRD}/student-loans/tracking-my-student-loan-balance/student-loan-interest-and-fees"
LOAN_REPAY = (f"{IRD}/student-loans/living-in-new-zealand-with-a-student-loan/"
              "repaying-my-student-loan-when-i-earn-salary-or-wages")
KILOMETRES = (f"{IRD}/income-tax/income-tax-for-businesses-and-organisations/types-of-business-expenses/"
              "claiming-vehicle-expenses/kilometre-rates-")
OWNERS = {
    EMPLOYMENT: ("Employment New Zealand", "Crown copyright; free for personal or non-commercial use with attribution"),
    IRD: ("Inland Revenue", "CC BY 4.0"),
}
HOLIDAY_DISCLAIMER = ("Employment New Zealand says these dates may contain unintentional errors; "
                      "for the most reliable regional date, check with the local council.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def nz_today() -> date:
    try:
        from zoneinfo import ZoneInfo
        return datetime.now(ZoneInfo("Pacific/Auckland")).date()
    except Exception:  # no time zone database on this machine
        return (datetime.now(timezone.utc) + timedelta(hours=12)).date()


def iso_date(value: str) -> date:
    try:
        parsed = datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        raise argparse.ArgumentTypeError(f"{value!r} is not a YYYY-MM-DD date") from None
    if not 1990 <= parsed.year <= 2100:
        raise argparse.ArgumentTypeError("date must be between 1990 and 2100")
    return parsed


def build_parser() -> argparse.ArgumentParser:
    root = Parser(description=__doc__)
    commands = root.add_subparsers(dest="command", required=True, parser_class=Parser)
    for name, text in (("minimum-wage", "adult, starting-out and training minimum wage, 1997 on"),
                       ("tax-brackets", "personal income tax brackets and secondary tax codes"),
                       ("earners-levy", "ACC earners' levy rate and maximum"),
                       ("kiwisaver", "default and minimum contribution rates, and government contribution"),
                       ("student-loan", "repayment rate, threshold and interest")):
        command = commands.add_parser(name, help=text)
        command.add_argument("--date", type=iso_date, help="rate in force on this YYYY-MM-DD date (default today, NZ time)")
        command.add_argument("--all", action="store_true", help="every period the source publishes")
        command.add_argument("--json", action="store_true")
    command = commands.add_parser("vehicle-rates", help="Inland Revenue kilometre rates for one income year")
    command.add_argument("--year", type=int, help="year the income year ends in, e.g. 2026 for 2025-2026 (default newest)")
    command.add_argument("--json", action="store_true")
    command = commands.add_parser("public-holidays", help="national holidays and regional anniversary days, 2010 on")
    command.add_argument("--year", type=int, help="calendar year (default this year)")
    command.add_argument("--region", help="province name, e.g. Auckland or Canterbury")
    command.add_argument("--date", type=iso_date, help="holidays observed on this YYYY-MM-DD date")
    command.add_argument("--json", action="store_true")
    return root


def fetch(url: str) -> str:
    return nzfetch.fetch_text(url, timeout=20, allowed_hosts=HOSTS)


def meta_for(url: str, **extra) -> dict:
    publisher, licence = OWNERS[url[:url.index("/", 8)]]
    latest = extra.pop("latest_data", None)
    return {**provenance(url, publisher, licence=licence, latest_data=latest), **extra}


def dated(rows, args, today, *, yearly):
    if args.all:
        if args.date:
            raise InputError("use --date or --all, not both")
        return [{"status": "published", **row} for row in rows]
    return [pages.pick(rows, args.date or today, today, reviewed_yearly=yearly)]


def run(args, today: date) -> tuple[list[dict], dict]:
    if args.command == "minimum-wage":
        current = fetch(WAGE)
        rows = pages.minimum_wage(current, fetch(WAGE_OLD))
        return dated(rows, args, today, yearly=True), meta_for(
            WAGE, other_sources=[WAGE_OLD], page_last_updated=pages.updated(current),
            latest_data=f"rates from {rows[-1]['effective_from']}")
    if args.command == "tax-brackets":
        html = fetch(TAX)
        rows, codes = pages.income_tax(html)
        results = dated(rows, args, today, yearly=False)
        for row in results:
            if row.get("effective_from") == rows[-1]["effective_from"] and row["status"] == "published":
                row["secondary_tax_codes"] = codes
        return results, meta_for(TAX, page_last_updated=pages.updated(html),
                                 latest_data=f"rates from {rows[-1]['effective_from']}")
    if args.command == "earners-levy":
        html = fetch(LEVY)
        rows = pages.earners_levy(html)
        return dated(rows, args, today, yearly=True), meta_for(
            LEVY, page_last_updated=pages.updated(html), latest_data=f"published to {rows[-1]['effective_to']}")
    if args.command == "kiwisaver":
        changes = fetch(SAVER_CHANGES)
        rows, extra = pages.kiwisaver(changes, *(fetch(url) for url in SAVER_PAGES), today)
        results = dated(rows, args, today, yearly=False)
        in_force = pages.pick(rows, today, today, reviewed_yearly=False)
        for row in results:
            if row["status"] == "published" and row["effective_from"] == in_force["effective_from"]:
                row["as_published_now"] = {**extra, "source_urls": SAVER_PAGES}
        return results, meta_for(SAVER_CHANGES, other_sources=SAVER_PAGES, page_last_updated=pages.updated(changes),
                                 latest_data=f"rates to and from {rows[-1]['effective_from']}")
    if args.command == "student-loan":
        interest = fetch(LOAN_INTEREST)
        rows, repay = pages.student_loan(interest, fetch(LOAN_REPAY))
        results = [{"rate": "interest", "source_url": LOAN_INTEREST, **row} for row in dated(rows, args, today, yearly=True)]
        results += [{"rate": "repayments", "source_url": LOAN_REPAY, **row}
                    for row in dated([repay], args, today, yearly=True)]
        return results, meta_for(LOAN_INTEREST, other_sources=[LOAN_REPAY], page_last_updated=pages.updated(interest),
                                 latest_data=f"interest to {rows[-1]['effective_to']}; repayment threshold to {repay['effective_to']}")
    if args.command == "vehicle-rates":
        return vehicle_rates(args.year, today)
    return public_holidays(args, today)


def vehicle_rates(year: int | None, today: date) -> tuple[list[dict], dict]:
    if year is not None and not 2000 <= year <= 2100:
        raise InputError("--year must be a four-digit year")
    current = pages.tax_year_end(today).year
    # Inland Revenue publishes these after the income year ends, so the newest is usually last year's.
    for end in [year] if year else [current, current - 1, current - 2]:
        url = f"{KILOMETRES}{end - 1}-{end}"
        try:
            html = fetch(url)
        except nzfetch.FetchError as exc:
            if str(exc).startswith("HTTP 404 "):
                continue
            raise
        rates = pages.kilometre_rates(html, f"{end - 1}-{end}")
        return [{"status": "published", "income_year": f"{end - 1}-{end}", "unit": "NZD per km",
                 "tier_1_covers": "business share of the vehicle's first 14,000 km in the income year"
                 if "first 14,000 kilometres" in html else "see the source page", "rates": rates}], meta_for(
                     url, page_last_updated=pages.updated(html), latest_data=f"{end - 1}-{end} income year")
    if year is None:
        raise ValueError("no kilometre rate page found for the last three income years; Inland Revenue may have moved it")
    status, why = ("not published", "Current-year rates come out after the year ends.") if year >= current else (
        "not found", "That year has ended, so the rate may be published at another address.")
    return [{"status": status, "income_year": f"{year - 1}-{year}",
             "note": "Inland Revenue has no kilometre rate page for this income year at the usual address. "
                     f"{why} Do not assume another year's rate."}], meta_for(url)


def plain(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.casefold().replace("’", "'"))
    return " ".join("".join(c for c in text if not unicodedata.combining(c)).replace("'", "").split())


def public_holidays(args, today: date) -> tuple[list[dict], dict]:
    if args.date and args.year:
        raise InputError("use --date or --year, not both")
    year = args.date.year if args.date else args.year or today.year
    html, url = fetch(HOLIDAYS), HOLIDAYS
    tables = pages.holiday_tables(html)
    if year < min(tables):
        html, url = fetch(HOLIDAYS_OLD), HOLIDAYS_OLD
        tables = pages.holiday_tables(html)
    covered = sorted(tables)
    meta = meta_for(url, page_last_updated=pages.updated(html), latest_data=f"years {covered[0]} to {covered[-1]}",
                    disclaimer=HOLIDAY_DISCLAIMER)
    provinces = sorted({row[0] for row in tables.get(year, tables[covered[-1]])["regional"]})
    if args.region:
        wanted = plain(args.region).removesuffix(" anniversary day").removesuffix(" anniversary")
        if not wanted or not any(wanted in plain(name) for name in provinces):
            raise InputError(f"no province matches {args.region!r}; the source lists {', '.join(provinces)}")
    if year not in covered:
        status = "not published" if year > covered[-1] else "not on this page"
        return [{"status": status, "year": year, "note": f"The source covers {covered[0]} to {covered[-1]}."}], meta
    found = [row for row in pages.holidays(tables, year)
             if row["scope"] == "national" or not args.region or wanted in plain(row["province"])]
    if args.date:
        day = args.date.isoformat()
        found = [row for row in found if day in row["observed_dates"]]
        if not found:
            where = f"national holidays or {args.region}" if args.region else "national holidays or any province"
            return [{"status": "no holiday listed", "date": day, "note": f"No holiday is listed on this date for {where}."}], meta
    found.sort(key=lambda row: (row["observed_dates"][0], row["scope"]))
    return [{"status": "published", **row} for row in found], meta


def show(results: list[dict], meta: dict) -> None:
    def lines(value, indent):
        pad = " " * indent
        if isinstance(value, dict):
            for key, item in value.items():
                if isinstance(item, (dict, list)) and item and not (isinstance(item, list) and not isinstance(item[0], dict)):
                    print(f"{pad}{key}:")
                    lines(item, indent + 2)
                else:
                    shown = ", ".join(map(str, item)) if isinstance(item, list) else "no end date published" if item is None else item
                    print(f"{pad}{key}: {shown}")
        else:
            for item in value:
                print(pad + "- " + ", ".join(f"{k}: {'and over' if v is None else v}" for k, v in item.items()))
    for row in results:
        lines(row, 0)
        print()
    print(f"Source: {meta['publisher']}, {meta['source_url']}")
    print(f"Data: {meta.get('latest_data', 'none')}; page updated {meta.get('page_last_updated')}; retrieved {meta['retrieved_at']}")
    if meta.get("disclaimer"):
        print(meta["disclaimer"])


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    parser, retry_after = build_parser(), None
    try:
        args = parser.parse_args(argv)
        results, meta = run(args, nz_today())
        if args.json:
            print(json.dumps(result_envelope(results, meta), indent=2, ensure_ascii=False))
        else:
            show(results, meta)
        return 0
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.RateLimited as exc:
        code, message, retry_after = 4, f"network error: rate limited: {exc}", exc.retry_after
    except nzfetch.Blocked as exc:
        code, message = 4, f"network error: blocked: {exc}"
    except nzfetch.FetchError as exc:
        code, message = 5, f"network error: {exc}"
    except (ValueError, IndexError, KeyError) as exc:
        code, message = 6, f"source schema changed: {exc}"
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, meta_for(WAGE), retry_after=retry_after), indent=2, ensure_ascii=False))
    else:
        print(f"nz-pay-rules: {message}", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
