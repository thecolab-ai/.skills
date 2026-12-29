#!/usr/bin/env python3
"""Find NSW public dental service contacts by suburb or postcode."""
import argparse
import html
from html.parser import HTMLParser
import unicodedata
import csv
from datetime import datetime
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.health.nsw.gov.au"
URL = "https://www.health.nsw.gov.au/oralhealth/Pages/call-centre-search.aspx"
PATH = "/oralhealth/Documents/contact-centre.csv"
CSV_URL = f"https://{HOST}{PATH}"
LICENCE = "CC BY 4.0. © State of New South Wales NSW Ministry of Health. For current information go to www.health.nsw.gov.au."
NOTE = "Page may be outdated. CSV effective date and current phone numbers unverified."
NUMBER = r"0[2-9] [0-9]{4} [0-9]{4}"
PHONE = re.compile(rf"{NUMBER}(?: \(Adults\) & {NUMBER} \(Child\))?")
CSV_FIELD = r'(?:[^",]*|"(?:[^"]|"")*")'
CONTACT_LINE = re.compile(",".join([CSV_FIELD] * 4))


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def suburb_key(name):
    value = re.sub(r"^mt\.? ", "mount ", plain(name))
    return re.sub(r"^(saint|st\.) ", "st ", value)


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


class PagingGuard(HTMLParser):
    def handle_starttag(self, tag, attrs):
        if any(key == "rel" and value and "next" in value.casefold().split() for key, value in attrs):
            raise ValueError("Unexpected pagination")

    def check(self, page):
        try:
            self.feed(page)
            self.close()
        except AssertionError as exc:
            raise ValueError("Malformed HTML declaration") from exc


def page_date(page):
    PagingGuard().check(page)
    dates = re.findall(r"Current as at:\s*([^<]+)</div>", page)
    if (len(dates) != 1 or f'href="{PATH}"' not in page or "</html>" not in page):
        raise ValueError("Cannot verify directory page, date or spreadsheet link")
    date = datetime.strptime(dates[0].strip(), "%A %d %B %Y").date()
    if date > datetime.now(ZoneInfo("Australia/Sydney")).date():
        raise ValueError("Future directory date")
    return date.isoformat()


def parse(body):
    if not body.endswith(b"\n"):
        raise ValueError("Missing or truncated spreadsheet")
    lines = body.decode("utf-8-sig", "replace").splitlines()
    if not lines or lines[0].strip() != "Postcode,Suburb,LHD,Phone":
        raise ValueError("Unexpected contact columns")
    rows, skipped, codes = [], [], []
    for line_no, line in enumerate(lines[1:], 2):
        fields = []
        try:
            fields = next(csv.reader([line], strict=True))
            if fields and re.fullmatch("[0-9]{4}", fields[0]):
                codes.append(fields[0])
            postcode, suburb, district, phone = (s.strip() for s in fields)
            # csv.reader(strict=True) still accepts stray quotes in unquoted names.
            if '"' in line and not CONTACT_LINE.fullmatch(line):
                raise ValueError
            if ("\ufffd" in line or not re.fullmatch("[0-9]{4}", postcode) or not plain(suburb) or not district
                    or not PHONE.fullmatch(phone) or ("(Adult)" in district) != ("(Adults)" in phone)
                    or ("(Child)" in district) != ("(Child)" in phone)):
                raise ValueError
        except (csv.Error, ValueError):
            label = ", ".join((fields or line.split(","))[:2])[:100]
            skipped.append(f"line {line_no}: {label or 'unidentified contact'}")
            continue
        rows.append(dict(postcode=postcode, suburb=suburb, district=district, phone=phone))
    # The statewide file covers Sydney through to interstate border postcodes.
    if not rows or not codes or min(codes) > "2000" or max(codes) < "5000":
        raise ValueError("Cannot verify statewide coverage, possibly truncated spreadsheet")
    return rows, skipped


def lookup(args):
    if args.postcode is None and args.suburb is None:
        raise InputError("Supply --suburb or --postcode")
    if args.postcode is not None and not re.fullmatch("[0-9]{4}", args.postcode):
        raise InputError("Expected a four-digit postcode")
    suburb = suburb_key(args.suburb)
    if args.suburb is not None and not suburb:
        raise InputError("Expected a suburb name")
    body, _, final = nzfetch.fetch_bytes(URL, allowed_hosts=[HOST], max_bytes=1_000_000,
                                        expect_json=False)
    if final.partition("#")[0].removesuffix("/") != URL.removesuffix("/"):
        raise ValueError("Unexpected source page redirect")
    page = body.decode("utf-8", "replace")
    date = page_date(page)
    body, _, final = nzfetch.fetch_bytes(CSV_URL, allowed_hosts=[HOST], max_bytes=2_000_000)
    if final.partition("#")[0].removesuffix("/") != CSV_URL:
        raise ValueError("Unexpected directory redirect")
    rows, skipped = parse(body)
    matches = [r for r in rows if (not args.postcode or r["postcode"] == args.postcode)
               and (not suburb or suburb_key(r["suburb"]) == suburb)]
    meta = provenance(URL, "NSW Health", licence=LICENCE)
    meta.update(page_date=date, csv_url=CSV_URL, latest_data=None, warning=NOTE,
                total_rows=len(rows) + len(skipped), returned=len(matches), paging_complete=True,
                skipped=skipped, skipped_count=len(skipped), partial=bool(skipped))
    if not matches:
        if skipped:
            return error_envelope(6, "No verified match in partial results. Contact unknown.", meta)
        return error_envelope(2, "No matching public dental contact", meta)
    return result_envelope(matches, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--suburb")
    parser.add_argument("--postcode")
    parser.add_argument("--json", action="store_true")
    try:
        data = lookup(parser.parse_args(argv))
    except (ValueError, ZoneInfoNotFoundError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        if isinstance(exc, ZoneInfoNotFoundError):
            code = 3
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        prefix = {4: "network error: ", 5: "network error: ", 6: "Cannot verify dental contacts: "}
        data = error_envelope(code, prefix.get(code, "") + str(exc), provenance(URL, "NSW Health", licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))

    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    else:
        if meta.get("partial"):
            print(f"Partial results, {meta['skipped_count']} skipped", *meta["skipped"], sep=" | ", file=sys.stderr)
        if "error" in data:
            print(data["error"]["message"], file=sys.stderr)
        else:
            print(f"NSW Health | {URL} | page {meta['page_date']} | retrieved {meta['retrieved_at']}")
            print(f"{meta['returned']} of {meta['total_rows']} rows in one file. {meta['warning']}")
            print(LICENCE)
            for row in data["results"]:
                print(row["postcode"], row["suburb"], row["district"], row["phone"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
