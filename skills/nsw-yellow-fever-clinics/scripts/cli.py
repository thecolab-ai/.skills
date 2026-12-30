#!/usr/bin/env python3
"""Find NSW yellow fever vaccination clinics by suburb or postcode."""
import argparse
import unicodedata
import html
from html.parser import HTMLParser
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
URL = "https://www.health.nsw.gov.au/immunisation/Pages/yellow-fever-clinics.aspx"
LICENCE = "CC BY 4.0. © State of New South Wales NSW Ministry of Health. For current information go to www.health.nsw.gov.au."
NOTE = ("Published entries may repeat or have inconsistent postcodes. Current accreditation, "
        "public access and vaccine availability unknown.")
COLUMNS = ["Practice name", "Address", "Phone", "Suburb", "Postcode"]


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def suburb_key(text):
    key = plain(text).rstrip(", ").strip()
    return re.sub(r"^mt\.? ", "mount ", key)


def matches_practice(term, text):
    # Keep literal substrings, including searches that end mid-word.
    text = plain(text)
    return term in text or re.sub(r"\band\b", "&", term) in re.sub(r"\band\b", "&", text)


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def cells(row):
    fields = re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", row, re.S)
    values = []
    for field in fields:
        text = html.unescape(re.sub(r"<[^>]+>", " ", field)).replace("\u200b", "")
        values.append(" ".join(text.split()))
    return values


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


def parse(page):
    PagingGuard().check(page)
    if ("</html>" not in page or "Yellow fever vaccination clinics" not in page):
        raise ValueError("Missing or incomplete clinic directory")
    dates = re.findall(r"Current as at:\s*([^<]+)</div>", page)
    tables = re.findall(r'<table\b[^>]*id="MohData"[^>]*>(.*?)</table>', page, re.S)
    if len(dates) != 1 or len(tables) != 1:
        raise ValueError("Cannot verify directory or page date")
    date = datetime.strptime(dates[0].strip(), "%A %d %B %Y").date()
    age = (datetime.now(ZoneInfo("Australia/Sydney")).date() - date).days
    if age < 0:
        raise ValueError("Directory date in future: " + date.isoformat())
    table = tables[0]
    blocks = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    if (not blocks or len(blocks) != table.count("<tr") or "</tbody>" not in table
            or cells(blocks[0]) != COLUMNS):
        raise ValueError("Incomplete table or changed clinic columns")
    rows, skipped = [], []
    for index, block in enumerate(blocks[1:], 1):
        fields = cells(block)
        try:
            name, address, phone, suburb, postcode = fields
            if (not name or not suburb or any("\ufffd" in value for value in fields)
                    or len(re.findall(r"<t[dh]\b", block)) != 5
                    or not re.fullmatch("[0-9]{4}", postcode)
                    or (phone and not re.fullmatch(r"[0-9 ()-]+", phone))
                    or (phone and len(re.sub(r"\D", "", phone)) != 10)):
                raise ValueError
        except ValueError:
            skipped.append(f"row {index}: {fields[0] if fields else 'unknown'}")
            continue
        rows.append(dict(name=name, address=address or None, phone=phone or None,
                         suburb=suburb, postcode=postcode))
    if not rows:
        raise ValueError("No verifiable clinics")
    return date.isoformat(), rows, skipped


def lookup(args):
    if args.postcode is not None and not re.fullmatch("[0-9]{4}", args.postcode):
        raise InputError("Expected a four-digit postcode")
    suburb = suburb_key(args.suburb)
    practice = plain(args.name)
    if (args.suburb is not None and not suburb) or (args.name is not None and not practice):
        raise InputError("Expected a non-empty name or suburb")
    body, _, final = nzfetch.fetch_bytes(URL, allowed_hosts=[HOST], max_bytes=2_000_000,
                                        expect_json=False)
    if final.partition("#")[0].removesuffix("/") != URL.removesuffix("/"):
        raise ValueError("Unexpected source page redirect")
    page = body.decode("utf-8", "replace")
    date, rows, skipped = parse(page)
    matches = []
    for row in rows:
        if args.postcode and row["postcode"] != args.postcode:
            continue
        location = suburb_key(row["suburb"])
        if suburb and suburb not in (location, re.sub(r" \([^()]+\)$", "", location)):
            continue
        if not practice or matches_practice(practice, row["name"]):
            matches.append(row)
    meta = provenance(URL, "NSW Health", licence=LICENCE, latest_data=date)
    meta.update(warning=NOTE, total_rows=len(rows) + len(skipped), returned=len(matches), paging_complete=True,
                skipped=skipped, skipped_count=len(skipped), partial=bool(skipped))
    if (datetime.now(ZoneInfo("Australia/Sydney")).date() - datetime.fromisoformat(date).date()).days > 365:
        meta["warning"] += " Directory over a year old. Entries may be stale."
    if not matches:
        if skipped:
            return error_envelope(6, "No verified match in partial results. Clinics unknown.", meta)
        return error_envelope(2, "No matching clinic", meta)
    return result_envelope(matches, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--suburb")
    parser.add_argument("--name", help="Practice name substring")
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
        prefix = {4: "network error: ", 5: "network error: ", 6: "Cannot verify clinic listings: "}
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
            print(f"NSW Health | {URL} | page {meta['latest_data']} | retrieved {meta['retrieved_at']}")
            print(f"{meta['returned']} of {meta['total_rows']} rows in one table. {meta['warning']}")
            print(LICENCE)
            for row in data["results"]:
                print(*(value or "unknown" for value in row.values()), sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
