#!/usr/bin/env python3
"""Read AOFM tender results by instrument and optional tender number."""
import argparse
import html
import io
import json
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
import zipfile
import zlib
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import unquote, urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "www.aofm.gov.au"
PAGE = "https://www.aofm.gov.au/data-hub"
OWNER = "Australian Office of Financial Management"
TERMS = "© Commonwealth of Australia. CC BY 4.0 with exceptions https://www.aofm.gov.au/copyright"
KINDS = {"bonds": ("Treasury Bonds", r"TB\d+"), "indexed": ("Treasury Indexed Bonds", r"TIB\d+"),
         "notes": ("Treasury Notes", r"\d{2}/\d{2}")}
COLUMNS = ["Date Held", "Tender Number", "Maturity", "Coupon", "ISIN", "Amount Offered",
           "Amount Allotted", "Amount of Bids", "Coverage Ratio", "Weighted Average Issue Yield",
           "Lowest Accepted Yield", "Highest Accepted Yield", "Highest Bid Yield", "Weighted Average Bid",
           "Secondary Market Mid Rate", "Number of Bids", "Number of Successful Bids",
           "Number of Bids Accepted in Full", "Settlement Proceeds", "Date Settled"]


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def tender_id(label, kind):
    value = plain(label).replace(" ", "").upper()
    if kind == "bonds":
        value = value.removeprefix("GREENBOND/")
    if kind == "notes" and re.fullmatch(r"[0-9]/[0-9]{2}", value):
        value = "0" + value
    return value


def issuance_path(kind):
    title = KINDS[kind][0].replace(" ", "%20")
    return r"/sites/default/files/\d{4}-\d\d-\d\d/" + title + r"%20-%20issuance(?:_\d+)?\.xlsx"


def download_url(page, kind):
    pattern = r'href="(' + issuance_path(kind) + r')"'
    urls = re.findall(pattern, page, re.I)
    if len(urls) != 1 or "</html>" not in page or re.search(r"""\brel\s*=\s*(?:["'](?:[^"']*\s)?)?next\b""", page, re.I):
        raise ValueError("Missing or ambiguous AOFM issuance link")
    return "https://" + HOST + urls[0]


def transactions(raw):
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        def read(name):
            if archive.getinfo(name).file_size > 4_000_000 or archive.namelist().count(name) != 1:
                raise ValueError("Unexpected workbook part")
            return ET.fromstring(archive.read(name))

        book = read("xl/workbook.xml")
        if (book.find("{*}sheets/{*}sheet").get("name") != "Transactions"
                or any(p.get("date1904", "0") not in ("0", "false") for p in book.findall("{*}workbookPr"))):
            raise ValueError("Changed worksheet or date system")
        strings = []
        if "xl/sharedStrings.xml" in archive.namelist():
            strings = ["".join(el.itertext()) for el in read("xl/sharedStrings.xml")]
        sheet = read("xl/worksheets/sheet1.xml")
    rows = []
    for i, row in enumerate(sheet.findall("{*}sheetData/{*}row"), 1):
        if row.get("r") != str(i):
            raise ValueError("Missing or repeated row")
        fields = {}
        try:
            for cell in row.findall("{*}c"):
                ref = cell.attrib["r"]
                if not re.fullmatch("[A-T]" + str(i), ref) or ref[0] in fields:
                    raise ValueError("Unexpected cell reference")
                value = cell.findtext("{*}v", "")
                typ = cell.get("t", "n")
                if typ == "s":
                    if not value.isdigit():
                        raise ValueError("Invalid shared string")
                    value = strings[int(value)]
                elif typ == "inlineStr":
                    value = "".join(cell.itertext())
                elif typ not in ("n", "str"):
                    raise ValueError("Unexpected cell type")
                fields[ref[0]] = value.strip()
        except (ValueError, KeyError, IndexError):
            if i <= 3:
                raise
            fields["error"] = "Unreadable transaction cell"
        rows.append({k: v for k, v in fields.items() if v})
    if rows and not rows[-1]:
        rows.pop()
    return rows


def excel_date(value):
    if not re.fullmatch(r"[1-9]\d{4}", value):
        raise ValueError("Unexpected transaction date")
    return date(1899, 12, 30) + timedelta(days=int(value))


def dollars(value):
    if not re.fullmatch(r"[1-9]\d{0,12}(?:\.0+)?", value):
        raise ValueError("Unexpected AUD amount")
    return int(value.split(".")[0])


def decimal(value):
    if not re.fullmatch(r"-?\d{1,2}(?:\.\d{1,18})?", value):
        raise ValueError("Unexpected yield or coverage ratio")
    return float(format(float(value), ".15g"))


def add_details(result, fields, kind):
    """Keep the original amounts and dates when supplementary cells are bad."""
    missing = []
    counts = [fields.get(k, "") for k in ("Number of Bids", "Number of Successful Bids",
                                         "Number of Bids Accepted in Full")]
    if all(re.fullmatch(r"[0-9]{1,10}", v) for v in counts) and int(counts[0]) >= int(counts[1]) >= int(counts[2]):
        result.update(zip(("bid_count", "successful_bids", "bids_accepted_in_full"), map(int, counts)))
    else:
        missing.append("bid counts")
    try:
        low = decimal(fields["Lowest Accepted Yield"])
        high = decimal(fields["Highest Accepted Yield"])
        if not low <= result["weighted_average_issue_yield_percent"] <= high:
            raise ValueError
        result.update(lowest_accepted_yield_percent=low, highest_accepted_yield_percent=high)
    except (ValueError, KeyError):
        missing.append("accepted yield range")
    if kind != "notes":
        try:
            result["coupon_percent"] = decimal(fields["Coupon"])
        except (ValueError, KeyError):
            missing.append("coupon")
    return missing


def parse(raw, kind, today, skipped=None, dates=None):
    if skipped is None:
        skipped = []
    rows = transactions(raw)
    title, pattern = KINDS[kind]
    columns = COLUMNS.copy()
    if kind == "notes":
        columns.remove("Coupon")
        columns.remove("Secondary Market Mid Rate")
    headers = dict(zip("ABCDEFGHIJKLMNOPQRST", columns))
    units = {k: "$" for k, v in headers.items() if v.startswith("Amount") or v == "Settlement Proceeds"}
    units.update({k: "%" for k, v in headers.items() if "Yield" in v or v in
                  ("Coupon", "Weighted Average Bid", "Secondary Market Mid Rate")})
    if rows[:3] != [{"A": "ISSUANCE - " + title.upper()}, headers, units]:
        raise ValueError("Unexpected transaction headings or units")
    results = []
    seen = set()
    for i, row in enumerate(rows[3:], 4):
        held = None
        try:
            held = excel_date(row["A"])
            if held.year < 2020:
                continue
            label = row.get("B", "")
            number = tender_id(label, kind)
            if kind != "notes" and re.fullmatch(pattern.replace(r"\d+", r"SYN\d+"), number):
                continue
            if held > today:
                raise ValueError("Future tender date")
            if dates is not None:
                dates.append(held.isoformat())
            if "error" in row:
                raise ValueError(row["error"])
            if not re.fullmatch(pattern, number) or row.keys() - headers.keys():
                raise ValueError("Unexpected transaction type")
            fields = {headers[k]: v for k, v in row.items()}
            maturity = excel_date(fields["Maturity"])
            settled = excel_date(fields["Date Settled"])
            isin = fields["ISIN"]
            coverage = decimal(fields["Coverage Ratio"])
            if (not held <= settled < maturity or not re.fullmatch(r"AU[A-Z0-9]{9}\d", isin) or coverage <= 0):
                raise ValueError("Inconsistent tender details")
            result = dict(tender=label, number=number, held=held.isoformat(), settlement=settled.isoformat(),
                          maturity=maturity.isoformat(), isin=isin, offered_aud=dollars(fields["Amount Offered"]),
                          allotted_aud=dollars(fields["Amount Allotted"]), bids_aud=dollars(fields["Amount of Bids"]),
                          coverage_ratio=coverage,
                          weighted_average_issue_yield_percent=decimal(fields["Weighted Average Issue Yield"]))
        except (ValueError, KeyError) as exc:
            if dates is not None and (held is None or held > today):
                dates.append(None)
            skipped.append(f"Transactions row {i} {row.get('B', '?')} ({exc})")
            continue
        if (number, maturity) in seen:
            raise ValueError("Repeated tender maturity")
        seen.add((number, maturity))
        missing = add_details(result, fields, kind)
        if missing:
            skipped.append(f"Transactions row {i} {label} (omitted {', '.join(missing)})")
        results.append(result)
    if not results:
        raise ValueError("Cannot verify tender history since 2020")
    return results


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("kind", choices=KINDS)
    parser.add_argument("number", nargs="?", help="e.g. TB1736, TIB314 or 49/26. Default latest tender date")
    parser.add_argument("--json", action="store_true")
    url = PAGE
    try:
        args = parser.parse_args(argv)
        title, pattern = KINDS[args.kind]
        number = tender_id(args.number, args.kind) if args.number is not None else None
        if number is not None and not re.fullmatch(pattern, number):
            raise InputError("Use TB plus digits, TIB plus digits or NN/YY for notes")
        today = datetime.now(ZoneInfo("Australia/Sydney")).date()
        page, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=12, max_bytes=1_000_000,
                                             expect_json=False)
        if final.removesuffix("/") != PAGE:
            raise ValueError("Redirect changed the Data Hub page")
        url = download_url(page.decode("utf-8"), args.kind)
        raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=1_000_000)
        target = urlsplit(final)
        path = unquote(target.path).replace(" ", "%20")
        if (target.scheme != "https" or target.hostname != HOST or target.query
                or path != urlsplit(url).path):
            raise ValueError("Redirect changed the issuance workbook")
        url = "https://" + HOST + path
        skipped, dates = [], []
        rows = parse(raw, args.kind, today, skipped, dates)
        latest = None if None in dates else max(dates)
        if latest is None and not number:
            raise ValueError("Cannot verify latest tender date. " + "; ".join(skipped))
        matches = [r for r in rows if r["number"] == number] if number else [r for r in rows if r["held"] == latest]
        if args.kind == "bonds" and plain(args.number).replace(" ", "").startswith("greenbond/"):
            matches = [r for r in matches if plain(r["tender"]).replace(" ", "").startswith("greenbond/")]
        if not matches:
            if skipped:
                raise ValueError("Cannot verify requested tender in incomplete workbook. " + "; ".join(skipped))
            raise InputError("Tender absent from the published results since 2020. Check the number.")
        meta = provenance(url, OWNER, licence=TERMS, latest_data=latest)
        meta.update(publication_url=PAGE, instrument=title, returned=len(matches), total=len(rows),
                    complete_workbook=not skipped, partial=bool(skipped), skipped=skipped, skipped_count=len(skipped),
                    scope="Tender maturity lines since 2020. Publication can lag auctions.",
                    older_than_30_days=None if latest is None else (today - date.fromisoformat(latest)).days > 30)
        return result_envelope(matches, meta)
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER), retry_after=exc.retry_after)
    except ZoneInfoNotFoundError:
        code, message = 3, "Australia/Sydney time zone data unavailable"
    except (AttributeError, ValueError, KeyError, TypeError, IndexError, ET.ParseError, zipfile.BadZipFile,
            RuntimeError, EOFError, zlib.error, OverflowError) as exc:
        code, message = 6, f"Cannot verify AOFM workbook: {exc}"
    return error_envelope(code, message, provenance(url, OWNER))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print("AOFM {instrument} | latest published tender {latest_data} | {returned} of {total} lines".format(**dict(meta, latest_data=meta.get("latest_data", "unknown"))))
        print(meta["scope"])
        if meta["partial"]:
            print("Partial history. Check latest date. Skipped", meta["skipped_count"], *meta["skipped"], sep=" | ")
        if meta["older_than_30_days"]:
            print("Latest tender over 30 days old. Check for updates.")
        for row in data["results"]:
            print("{tender} held {held} | settlement {settlement} | {isin} matures {maturity}".format(**row))
            print("AUD offered {offered_aud}, allotted {allotted_aud}, bids {bids_aud} | coverage {coverage_ratio} | "
                  "weighted average issue yield {weighted_average_issue_yield_percent}%".format(**row))
            if "bid_count" in row:
                print("Bids {bid_count}, successful {successful_bids}, accepted in full {bids_accepted_in_full}".format(**row))
            if "lowest_accepted_yield_percent" in row:
                print("Accepted yields {lowest_accepted_yield_percent}% to {highest_accepted_yield_percent}%".format(**row))
            if "coupon_percent" in row:
                print(f"Coupon {row['coupon_percent']}%")
        print("{source_url} | retrieved {retrieved_at}".format(**meta))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
