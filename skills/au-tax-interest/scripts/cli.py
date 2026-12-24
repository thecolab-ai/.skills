#!/usr/bin/env python3
"""Read published ATO interest charges for a calendar date."""
import argparse
import html
import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

BASE = "https://www.ato.gov.au/tax-rates-and-codes/"
OWNER = "Australian Taxation Office"
TERMS = "ATO copyright notice https://www.ato.gov.au/about-ato/using-our-website/copyright-notice"
PAGES = {"gic": "general", "sic": "shortfall"}
QUARTERS = {"January – March": 1, "April – June": 4, "July – September": 7, "October – December": 10}


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(cell):
    return " ".join(" ".join(cell.itertext()).split())


def quarter(row, caption, charge):
    if row.tag != "tr" or [cell.tag for cell in row] != ["td"] * 3:
        raise ValueError("Changed quarterly row")
    label, annual, daily = map(clean, row)
    span, year = label.rsplit(" ", 1)
    if span not in QUARTERS or not re.fullmatch(r"\d{4}", year):
        raise ValueError("Invalid calendar quarter")
    start = date(int(year), QUARTERS[span], 1)
    end = (start + timedelta(days=95)).replace(day=1) - timedelta(days=1)
    fy = start.year if start.month >= 7 else start.year - 1
    income = f"{fy}–{str(fy + 1)[-2:]}" if fy != 1999 else "1999–2000"
    if (caption != f"{charge} rates for {income} income year"
            or not re.fullmatch(r"\d{1,2}\.\d{1,2} ?%", annual)
            or not re.fullmatch(r"0\.\d{2,8} ?%", daily)):
        raise ValueError("Unexpected income year or percentage")
    return dict(charge=charge, income_year=income, quarter=label, start=start.isoformat(), end=end.isoformat(),
                annual_percent=annual[:-1].strip(), daily_percent=daily[:-1].strip())


def parse_page(page, kind, requested, today):
    charge = kind.upper()
    stamp, = re.findall(r'data-testid="date"[^>]*><strong>Last updated </strong>([^<]+)</p>', page)
    updated = datetime.strptime(stamp, "%d %B %Y").date()
    title, = re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)
    fragments = re.findall(r"<table\b.*?</table>", page, re.S)
    if (title != f"{PAGES[kind].capitalize()} interest charge ({charge}) rates" or updated > today
            or not page.rstrip().endswith("</html>") or re.search(r"""rel=["']next""", page, re.I)
            or not fragments or page.count("<table") != len(fragments)):
        raise ValueError("Changed page, date or table count")
    rows = []
    for fragment in fragments:
        table = ET.fromstring(html.unescape(fragment))
        if [el.tag for el in table] != ["caption", "tbody"] or len(table[1]) < 2:
            raise ValueError("Missing caption or quarter")
        caption = clean(table[0])
        header, *body = table[1]
        if [clean(c) for c in header] != ["Quarter", charge + " annual rate", charge + " daily rate"]:
            raise ValueError("Changed rate headings")
        rows.extend(quarter(row, caption, charge) for row in body)
    for newer, older in zip(rows, rows[1:]):
        if date.fromisoformat(older["end"]) + timedelta(days=1) != date.fromisoformat(newer["start"]):
            raise ValueError("Missing or repeated quarter")
    latest = rows[0]["end"]
    if date.fromisoformat(rows[0]["start"]) > updated + timedelta(days=92):
        raise ValueError("Quarter too far beyond update")
    hits = [r for r in rows if r["start"] <= requested <= r["end"]]
    if not hits:
        raise InputError(f"No {charge} rate for {requested} on this page. Listed {rows[-1]['start']} to {latest}.")
    return hits, dict(latest_data=updated.isoformat(), requested_date=requested, last_quarter_end=latest,
                      future_quarter=hits[0]["start"] > today.isoformat(), total=len(rows), returned=len(hits),
                      complete_page=True, possible_staleness=latest < today.isoformat() or (today - updated).days > 120)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("charge", choices=PAGES)
    parser.add_argument("date", help="YYYY-MM-DD in the requested quarter")
    parser.add_argument("--json", action="store_true")
    url = BASE
    try:
        args = parser.parse_args(argv)
        url = BASE + PAGES[args.charge] + "-interest-charge-rates"
        try:
            if date.fromisoformat(args.date).isoformat() != args.date:
                raise ValueError
        except ValueError:
            raise InputError("Supply a valid calendar date YYYY-MM-DD") from None
        page = nzfetch.fetch_text(url, timeout=12, max_bytes=2_000_000, allowed_hosts={"www.ato.gov.au"})
        rows, notes = parse_page(page, args.charge, args.date, datetime.now(ZoneInfo("Australia/Sydney")).date())
        return result_envelope(rows, {**provenance(url, OWNER, licence=TERMS), **notes})
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER, licence=TERMS),
                              retry_after=exc.retry_after)
    except ZoneInfoNotFoundError:
        code, message = 3, "Australia/Sydney time zone data unavailable"
    except (ValueError, ET.ParseError, OverflowError) as exc:
        code, message = 6, f"Cannot verify ATO interest rates: {exc}"
    return error_envelope(code, message, provenance(url, OWNER, licence=TERMS))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print("ATO {charge} | {start} through {end} | annual {annual_percent}% | daily {daily_percent}%".format(
            **data["results"][0]))
        print("{returned} of {total} quarters | updated {latest_data} | retrieved {retrieved_at}".format(**info))
        if info["future_quarter"]:
            print("Published for a future quarter.")
        if info["possible_staleness"]:
            print("Schedule may be stale. Check the source.")
        print(info["source_url"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
