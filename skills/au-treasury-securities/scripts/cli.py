#!/usr/bin/env python3
"""Read weekly AOFM Treasury security tables by type and optional ISIN."""
import argparse
import html
import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

BASE = "https://www.aofm.gov.au/securities/"
OWNER = "Australian Office of Financial Management"
TERMS = "© Commonwealth of Australia. CC BY 4.0 with exceptions https://www.aofm.gov.au/copyright"
KINDS = {
    "bonds": ("Treasury Bonds", "Fixed annual coupon paid semi-annually."),
    "indexed": ("Treasury Indexed Bonds", "Fixed rate paid quarterly on CPI-adjusted capital."),
    "notes": ("Treasury Notes", "Short-term discount securities. No coupon column."),
}
ISIN = r"AU[A-Z0-9]{9}[0-9]"


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def label(cell):
    return " ".join(" ".join(cell.itertext()).split())


def parse_row(row, kind, as_at):
    if row.tag != "tr" or [cell.tag for cell in row] != ["td"] * 3:
        raise ValueError("Unexpected security row")
    first, face, isin = map(label, row)
    if not re.fullmatch(ISIN, isin) or not re.fullmatch(r"[1-9]\d{0,2}(?:,\d{3})*", face):
        raise ValueError("Invalid ISIN or outstanding amount")
    coupon = link = None
    if kind != "notes":
        match = re.fullmatch(r"(\d{1,2}\.\d{2})% (.+)", first)
        if not match:
            raise ValueError("Missing or changed coupon")
        coupon, first = match.groups()
        anchor, = row[0].findall(".//a")
        link = urljoin(BASE, anchor.attrib["href"])
        if not re.fullmatch(r"https://www\.aofm\.gov\.au/(?:media/\d+|sites/default/files/[-\w.%/]+\.pdf)", link):
            raise ValueError("Unexpected AOFM term sheet URL")
    maturity = datetime.strptime(first, "%d %B %Y").date()
    if maturity < as_at:
        raise ValueError("Maturity precedes snapshot")
    return dict(isin=isin, maturity=maturity.isoformat(), coupon_percent_pa=coupon,
                face_value_aud_million=int(face.replace(",", "")), term_sheet_url=link)


def parse_page(page, kind, today):
    title, basis = KINDS[kind]
    if page.count("<table") != 1 or re.search(r'pager__item--next|rel="next"', page):
        raise ValueError("Expected one unpaged table")
    (fragment, note), = re.findall(r"(<table\b.*?</table>)\s*<p>(.*?)</p>", page, re.S)
    caption = " ".join(html.unescape(re.sub("<[^>]+>", " ", note)).split())
    match = re.fullmatch(title + r" on issue as(?: at)? (.+?)\. This table is updated weekly\.", caption)
    if not match:
        raise ValueError("Missing weekly date or unexpected security type")
    as_at = datetime.strptime(match[1], "%d %B %Y").date()
    if as_at > today:
        raise ValueError("Future weekly snapshot")
    table = ET.fromstring(fragment.replace("<br>", " ").replace("&nbsp;", " "))
    tags = [element.tag for element in table]
    if tags not in (["thead", "tbody"], ["caption", "thead", "tbody"]) or len(table[-2]) != 1:
        raise ValueError("Unexpected table sections")
    name = "Maturity" if kind == "notes" else "Coupon and Maturity (click for term sheet)"
    headers = [label(cell) for cell in table[-2][0].findall("th")]
    if (len(table[-2][0]) != 3 or len(headers) != 3 or headers[0] != name or headers[2] != "ISIN"
            or headers[1] not in ("Outstanding (face value, AUD million)", "Outstanding (face value, AUD millions)")):
        raise ValueError("Unexpected columns or face value units")
    rows = [parse_row(row, kind, as_at) for row in table[-1]]
    if not rows or len({r["isin"] for r in rows}) != len(rows):
        raise ValueError("Empty or duplicate security lines")
    return rows, dict(security_type=title, basis=basis, latest_data=as_at.isoformat(),
                      older_than_14_days=(today - as_at).days > 14, total=len(rows), complete_page=True)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("type", choices=KINDS)
    parser.add_argument("--isin", type=str.upper, help="exact Australian ISIN")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    url = BASE + "treasury-bonds"
    try:
        args = parser.parse_args(argv)
        url = BASE + KINDS[args.type][0].lower().replace(" ", "-")
        if args.isin is not None and not re.fullmatch(ISIN, args.isin):
            raise InputError("Expected a 12-character Australian ISIN beginning AU")
        page = nzfetch.fetch_text(url, timeout=12, max_bytes=600_000, allowed_hosts={"www.aofm.gov.au"})
        rows, notes = parse_page(page, args.type, datetime.now(ZoneInfo("Australia/Sydney")).date())
        selected = [r for r in rows if not args.isin or r["isin"] == args.isin]
        if not selected:
            raise InputError(f"No matching ISIN in {notes['security_type']} as at {notes['latest_data']}")
        return result_envelope(selected, dict(provenance(url, OWNER, licence=TERMS), returned=len(selected), **notes))
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER, licence=TERMS),
                              retry_after=exc.retry_after)
    except ZoneInfoNotFoundError:
        code, message = 3, "Australia/Sydney time zone data unavailable"
    except (ValueError, KeyError, ET.ParseError) as exc:
        code, message = 6, f"Cannot verify AOFM table: {exc}"
    return error_envelope(code, message, provenance(url, OWNER, licence=TERMS))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print("{publisher} | {security_type} on issue {latest_data} | {returned} of {total}".format(**info))
        print(info["basis"])
        if info["older_than_14_days"]:
            print("Weekly table more than 14 days old. Current amounts unknown.")
        for row in data["results"]:
            print("{isin} | matures {maturity} | face value AUD {face_value_aud_million} million".format(**row))
            if row["coupon_percent_pa"] is not None:
                print("  Coupon {coupon_percent_pa}% p.a. | {term_sheet_url}".format(**row))
        print("{source_url} | retrieved {retrieved_at}".format(**info))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
