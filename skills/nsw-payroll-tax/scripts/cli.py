#!/usr/bin/env python3
"""Read standard annual and monthly NSW payroll tax thresholds."""
import argparse
import calendar
import html
import json
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from provenance import provenance, result_envelope, error_envelope
import nzfetch

NEXT_PAGE = re.compile(r"""\brel\s*=\s*(?:["'](?:[^"'<>]*\s)?next(?=\s|["'])|next(?=\s|>))""", re.I)

OWNER = "Revenue NSW"
URL = ("https://www.revenue.nsw.gov.au/taxes-duties-levies-royalties/payroll-tax/"
       "lodge-and-pay-returns/thresholds-and-rates")
TERMS = "© State of New South Wales. Unamended personal, in-house or non-commercial use only."


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text, *, keep_dashes=False):
    """Normalise comparison text without changing the source values."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", "-" if keep_dashes else " ", text).casefold().split())


def selection(value):
    key = plain(value, keep_dashes=True)
    if key in ("annual", "monthly"):
        return key
    years = re.fullmatch(r"([0-9]{4})(?: *[-/] *| )([0-9]{2}|[0-9]{4})", key)
    if years:
        start = int(years[1])
        if years[2] in (str(start + 1), period(start)[-2:]):
            return period(start)
    raise InputError("Use annual, monthly or consecutive years such as 2025-26 or 2025/2026")


def table(page, title, headings):
    raw, = re.findall(r"<h2>" + re.escape(title) + r"</h2>\s*(<table\b[^>]*>.*?</table>)", page, re.S)
    root = ET.fromstring(raw.replace("&ndash;", "–").replace("&nbsp;", " "))
    if [node.tag for node in root] != ["thead", "tbody"] or len(root[0]) != 1:
        raise ValueError("Unexpected table sections")
    values = []
    for row, tag in [(root[0][0], "th"), *((r, "td") for r in root[1])]:
        if (row.tag != "tr" or [c.tag for c in row] != [tag] * len(headings)
                or any(len(c) or "colspan" in c.attrib or "rowspan" in c.attrib for c in row)):
            if tag == "th" or row.tag != "tr" or any("rowspan" in c.attrib for c in row):
                raise ValueError("Incomplete threshold table")
            # Keep a readable period for the ordering check even if a value
            # cell is missing. A leading dollar amount means no period cell.
            label = " ".join("".join(row[0].itertext()).split()) if len(row) else ""
            values.append(["" if label.startswith("$") else label] + [""] * (len(headings) - 1))
        else:
            values.append([" ".join((c.text or "").split()) for c in row])
    if values.pop(0) != headings or not values:
        raise ValueError("Missing or changed rate headings")
    return values


def money(value):
    if not re.fullmatch(r"\$[1-9]\d{0,2}(?:,\d{3})+", value):
        raise ValueError("Unexpected dollar threshold")
    return int(value[1:].replace(",", ""))


def period(start):
    return f"{start}-{(start+1) % 100:02d}"


def parse(page, today, skipped=None):
    if skipped is None:
        skipped = {"annual": [], "monthly": []}
    page = re.sub(r"<!--.*?-->|<script\b.*?</script>", "", page, flags=re.S | re.I)
    if ("<html" in page and "</html>" not in page) or "\ufffd" in page:
        raise ValueError("Incomplete threshold page")
    (stamp, label), = re.findall(r'Last updated: <time datetime="([\d-]+)">([^<]+)</time>', page)
    updated = datetime.strptime(label, "%d %B %Y").date()
    first = today.year - (today.month < 7)
    if (updated.isoformat() != stamp or updated > today or updated.year < first
            or NEXT_PAGE.search(page) or 'class="pagination' in page):
        raise ValueError("Unexpected update date or paging")
    annual = []
    annual_table = table(page, "Annual tax-free threshold and tax rate", ["Tax year", "Tax-free threshold", "Tax rate"])
    for i, row in enumerate(annual_table):
        year = first - i
        if row[0] and plain(row[0]) != f"1 july {year} 30 june {year+1}":
            raise ValueError("Stale, missing or unexpected annual rates")
        try:
            if not row[0] or not re.fullmatch(r"\d{1,2}\.\d{1,2}%", row[2]):
                raise ValueError("Invalid annual rate")
            annual.append(dict(financial_year=period(year), tax_year=row[0], tax_free_threshold_aud=money(row[1]),
                               tax_rate_percent=row[2][:-1]))
        except ValueError:
            skipped["annual"].append(f"annual row {i+1} (expected {period(year)})")
    if not annual:
        raise ValueError("No verifiable annual rows")
    title, = re.findall(r"<h2>(Monthly threshold for the [^<]+)</h2>", page)
    normalized_title = re.sub(r" *- *", "-", plain(title, keep_dashes=True))
    if normalized_title != f"monthly threshold for the {period(first)} financial year":
        raise ValueError("Monthly threshold period disagrees with annual table")
    days = [29 if calendar.isleap(first + 1) else 28, 30, 31]
    monthly = []
    for day, row in zip(days, table(page, title, ["Days in the month", "Threshold"]), strict=True):
        if row[0] and row[0] != str(day):
            raise ValueError("Missing or changed month length")
        try:
            if not row[0]:
                raise ValueError("Invalid monthly row")
            monthly.append(dict(financial_year=period(first), days=day, registration_threshold_aud=money(row[1])))
        except ValueError:
            skipped["monthly"].append(f"monthly row (expected {day} days)")
    amounts = [row["registration_threshold_aud"] for row in monthly]
    if not amounts or any(a >= b for a, b in zip(amounts, amounts[1:])):
        raise ValueError("Inconsistent monthly thresholds")
    return annual, monthly, stamp


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={"www.revenue.nsw.gov.au"}, timeout=14, max_bytes=700000,
        expect_json=False)
    if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirect changed the requested source or filters")
    return body.decode("utf-8", "replace")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("period", help="annual, monthly or a financial year such as 2025-26 or 2025/2026")
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        key = selection(args.period)
        page = fetch(url)
        omissions = {"annual": [], "monthly": []}
        annual, monthly, stamp = parse(page, datetime.now(ZoneInfo("Australia/Sydney")).date(), omissions)
        if key == "monthly":
            rows = matches = monthly
            scope = "Monthly registration thresholds, current financial year only"
            basis = "total Australian wages in a month"
        else:
            rows = annual
            matches = [r for r in rows if key in ("annual", r["financial_year"])]
            scope = "Standard annual tax-free thresholds and tax rates"
            basis = "total Australian wages in a financial year"
        limits = (f"For businesses paying wages in NSW, the published threshold refers to {basis}. "
                  "Grouping, interstate wages and part-year employment can affect entitlement.")
        skipped = omissions["annual"] + omissions["monthly"]
        if skipped:
            limits += f" Skipped {len(skipped)} rows: " + ", ".join(skipped) + "."
        if not matches:
            if skipped:
                raise ValueError("Cannot verify requested year. " + limits)
            raise InputError("No matching financial year on this page. Use annual for published years.")
        table_name = "monthly" if key == "monthly" else "annual"
        total = len(rows) + len(omissions[table_name])
        meta = dict(provenance(url, OWNER, licence=TERMS), latest_data=stamp, page_updated=stamp,
                    scope=scope, currency="AUD", total=total, returned=len(matches), complete_page=not skipped,
                    partial=bool(skipped), skipped=skipped, skipped_count=len(skipped), limits=limits)
        return result_envelope(matches, meta)
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER), retry_after=exc.retry_after)
    except ZoneInfoNotFoundError:
        code, message = 3, "Australia/Sydney time zone data unavailable"
    except (ValueError, KeyError, TypeError, AttributeError, ET.ParseError) as exc:
        code, message = 6, f"Cannot verify NSW payroll tax thresholds: {exc}"
    return error_envelope(code, message, provenance(url, OWNER))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print("Revenue NSW | {scope} | updated {page_updated} | {returned}/{total} rows".format(**data["meta"]))
        print(data["meta"]["limits"])
        for row in data["results"]:
            if "days" in row:
                print("{financial_year} | {days} days | AUD {registration_threshold_aud}".format(**row))
            else:
                print("{tax_year} | AUD {tax_free_threshold_aud} | {tax_rate_percent}%".format(**row))
        print("{source_url} | retrieved {retrieved_at}".format(**data["meta"]))
        print(TERMS)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
