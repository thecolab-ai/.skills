#!/usr/bin/env python3
"""Find Victorian premises in the latest monthly liquor licence spreadsheet."""
import argparse
import io
import json
import re
import sys
import time
import xml.etree.ElementTree as ET
import zipfile
import zlib
from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.vic.gov.au"
INDEX = "https://www.vic.gov.au/victorian-liquor-licences-location"
ZONE = "Australia/Melbourne"
CREDIT = "© Copyright State Government of Victoria. CC BY 4.0 with exceptions."
SHEET = "xl/worksheets/sheet1.xml"
NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
FIELDS = {
    "A": ("licence_number", "Licence Number"),
    "C": ("trading_as", "Trading As"),
    "D": ("category", "Licence Category"),
    "E": ("trading_hours", "Trading Hours"),
    "F": ("patron_capacity", "Patron Capacity (if applicable)"),
    "J": ("suburb", "Suburb"),
    "K": ("postcode", "Postcode"),
    "L": ("council", "Council"),
}
NOTE = ("Monthly snapshot. Trading Hours can be a category. Actual opening times, "
        "current status and full conditions are unknown.")


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def arguments(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--venue", help="part of Trading As")
    parser.add_argument("--number", help="eight-digit licence number")
    parser.add_argument("--suburb", help="exact suburb")
    parser.add_argument("--postcode", help="four-digit postcode")
    parser.add_argument("--limit", type=int, default=20, help="first 1 to 100 matches in report order")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if not any((args.venue, args.number, args.suburb, args.postcode)):
        raise InvalidInput("Use --venue, --number, --suburb or --postcode")
    if args.number is not None and not re.fullmatch("[0-9]{8}", args.number):
        raise InvalidInput("Use an eight-digit licence number")
    if args.postcode is not None and not re.fullmatch("[0-9]{4}", args.postcode):
        raise InvalidInput("Use a four-digit postcode")
    if not 1 <= args.limit <= 100 or any(s is not None and not s.strip() for s in (args.venue, args.suburb)):
        raise InvalidInput("Use non-blank filters and --limit from 1 to 100")
    return args


def latest(page, today):
    if not re.search(r"</body>\s*</html>\s*$", page, re.I) or re.search(r'rel="next"', page):
        raise ValueError("Incomplete or paged report listing")
    links = [tag for tag in re.findall(r"<a\b[^>]*>", page, re.I)
             if "rpl-document__link" in tag or ".xls" in tag.lower()]
    if not links:
        raise ValueError("Missing licence reports")
    # The publisher lists newest first. Never silently skip an unfamiliar first link.
    reports = {}
    for link in links[:3]:
        title = re.search(r'aria-label="Victorian liquor licences[^"]*?(\d{1,2} [A-Za-z]+ 20\d\d) File type: Excel', link, re.I)
        path = re.search(r'href="(/sites/default/files/\d{4}-\d{2}/[\w.%+-]+\.xlsx)"', link, re.I)
        if not title or not path:
            raise ValueError("Unexpected licence download link")
        stamp = datetime.strptime(title[1], "%d %B %Y").date()
        if stamp in reports:
            raise ValueError("Ambiguous monthly report")
        reports[stamp] = urljoin(INDEX, path[1])
    stamp = max(reports)
    if not 0 <= (today - stamp).days <= 62:
        raise ValueError(f"Stale or future monthly report dated {stamp}")
    return stamp, reports[stamp]


def cells(row, n):
    values = {}
    for c in row.findall(NS + "c"):
        col = c.get("r", "").rstrip("0123456789")
        if col not in FIELDS:
            continue
        if c.get("r") != f"{col}{n}" or col in values or c.get("t") != "inlineStr":
            raise ValueError(f"Unexpected cell in licence row {n}")
        text = c.find(f"{NS}is/{NS}t")
        if text is None:
            raise ValueError(f"Missing text in licence row {n}")
        values[col] = (text.text or "").strip() or None
    return values


def licences(source, stamp):
    seen = set()
    ended = False
    expected = 1
    for _, row in ET.iterparse(source):
        if row.tag != NS + "row":
            continue
        n = int(row.get("r", "0"))
        if n != expected:
            raise ValueError("Missing or repeated worksheet row")
        expected += 1
        if ended:
            raise ValueError("Unexpected rows after licence list")
        if n == 3:
            if cells(row, n).get("A") != f"Current Victorian Liquor Licences as of {stamp:%d/%m/%Y}":
                raise ValueError("Workbook and listing dates disagree")
        elif n == 5:
            if cells(row, n) != {key: title for key, (_, title) in FIELDS.items()}:
                raise ValueError("Licence columns changed")
        elif n >= 6:
            if not len(row):
                ended = True
            else:
                values = cells(row, n)
                if values.keys() != FIELDS.keys() or not values["D"] or not values["E"]:
                    raise ValueError(f"Missing licence fields in row {n}")
                number = values["A"]
                if not re.fullmatch("[0-9]{8}", number or "") or number in seen:
                    raise ValueError(f"Invalid or duplicate licence number in row {n}")
                seen.add(number)
                yield {name: values[col] for col, (name, _) in FIELDS.items()}
        row.clear()
    if not seen or not ended:
        raise ValueError("Empty or incomplete licence sheet")


def rows(blob, stamp):
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        sheets = [p for p in archive.namelist() if p.startswith("xl/worksheets/") and p.endswith(".xml")]
        if sheets != [SHEET] or archive.getinfo(SHEET).file_size > 70_000_000:
            raise ValueError("Unexpected worksheets or size")
        with archive.open(SHEET) as stream:
            yield from licences(stream, stamp)


def matches(row, args):
    return ((not args.number or row["licence_number"] == args.number)
            and (not args.postcode or row["postcode"] == args.postcode)
            and (not args.suburb or args.suburb.strip().casefold() == (row["suburb"] or "").casefold())
            and (not args.venue or args.venue.strip().casefold() in (row["trading_as"] or "").casefold()))


def read(argv, today=None):
    meta = provenance(INDEX, "Liquor Control Victoria", licence=CREDIT)
    try:
        args = arguments(argv)
        page = nzfetch.fetch_text(INDEX, allowed_hosts={HOST}, timeout=15, max_bytes=4_000_000)
        stamp, url = latest(page, today or datetime.now(ZoneInfo(ZONE)).date())
        meta.update(source_url=url, listing_url=INDEX, latest_data=stamp.isoformat(), time_zone=ZONE, note=NOTE)
        time.sleep(2)
        blob, _, _ = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=30, max_bytes=10_000_000)
        hits = []
        matched = total = 0
        for row in rows(blob, stamp):
            total += 1
            if matches(row, args):
                matched += 1
                if len(hits) < args.limit:
                    hits.append(row)
        meta.update(total=total, matched=matched, returned=len(hits), truncated=matched > len(hits), paging_complete=True)
        if not hits:
            raise InvalidInput("No match in this monthly snapshot. Current licence status unknown.")
        return result_envelope(hits, meta)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Australia/Melbourne zone data", meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, ET.ParseError, zipfile.BadZipFile, zlib.error, RuntimeError, EOFError) as exc:
        return error_envelope(6, f"Invalid licence report: {exc}", meta)


def main(argv):
    result = read(argv)
    m = result["meta"]
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], file=sys.stderr)
    else:
        print(f"Liquor Control Victoria | {m['latest_data']} | {m['source_url']} | retrieved {m['retrieved_at']}")
        print(f"{CREDIT}\n{NOTE} Times are local to Victoria.")
        print(f"Showing {m['returned']} of {m['matched']} matches from {m['total']} licences")
        for r in result["results"]:
            print(" | ".join(f"{label}: {r[key] or 'unknown'}" for key, label in FIELDS.values()))
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
