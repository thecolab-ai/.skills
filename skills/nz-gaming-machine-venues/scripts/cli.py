#!/usr/bin/env python3
"""Read DIA's latest quarterly Class 4 gaming machine venue list."""
import html
import unicodedata
import argparse
import calendar
from collections import Counter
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
from urllib.parse import parse_qs, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
import nztime  # noqa: E402

OWNER = "Department of Internal Affairs"
HOST = "catalogue.data.govt.nz"
SLUG = "class-4-gambling-venue-and-gaming-machine-numbers-quarterly-lists"
URL = f"https://{HOST}/dataset/{SLUG}"
DATASET = "4696194d-ec55-4be9-9077-20b897bb0a9c"
HEADERS = ["Society Name", "Licence Number", "Club Type", "Venue Type", "Venue No", "Venue Name",
           "Venue Physical Address", "Territorial Authority", "Count of EGM", "Count of Jackpot"]
NOTE = "Licensed Class 4 machines at quarter end. Current licensing and operating counts unknown."


def age_warning(days):
    return " The quarterly list is over 185 days old. Check for updates." if days > 185 else ""


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def latest(page, today):
    """Match the public catalogue's visible releases to its JSON-LD downloads."""
    if "</html>" not in page or re.search(r"""rel\s*=\s*['"]?next\b|[?&]page=|pagination|Load more""", page, re.I):
        raise ValueError("Incomplete or paged DIA catalogue")
    raw, = re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S)
    graph = json.loads(raw)["@graph"]
    dataset, = [g for g in graph if g["@type"] == "schema:Dataset"]
    owner, = [g for g in graph if g["@type"] == "schema:Organization"
              and g["@id"] == dataset["schema:publisher"]["@id"]]
    root = f"https://{HOST}/dataset/{DATASET}"
    entries = [g for g in graph if g["@type"] == "schema:DataDownload"]
    parts = re.split(r'<li class="resource-item" data-id="([^"]+)">', page)
    visible = {root + "/resource/" + rid: body for rid, body in zip(parts[1::2], parts[2::2])}
    if (dataset["@id"] != root or dataset["schema:url"] != URL or owner["schema:name"] != OWNER
            or not entries or len(entries) != page.count('class="resource-item"')
            or sorted(g["@id"] for g in entries) != sorted(visible)
            or sorted(g["@id"] for g in entries) != sorted(d["@id"] for d in dataset["schema:distribution"])):
        raise ValueError("Incomplete or unexpected DIA catalogue")
    quarters = {}
    for entry in entries:
        name = entry["schema:name"]
        fmt = entry["schema:encodingFormat"]
        match = re.fullmatch(r"Quarterly List of Venues and GMs - ((?:March|June|September|December) \d{4})", name)
        if (not match or not isinstance(fmt, str) or fmt.lower().lstrip(".") != "xlsx"
                or f'title="{name}"' not in visible[entry["@id"]]):
            raise ValueError("Changed quarterly release format")
        period = datetime.strptime(match[1], "%B %Y").date()
        end = period.replace(day=calendar.monthrange(period.year, period.month)[1])
        if end in quarters:
            raise ValueError("Duplicate quarterly list")
        quarters[end] = entry
    end = max(quarters)
    entry = quarters[end]
    if end > today:
        raise ValueError("Future quarterly list")
    filename = "quarterly-list-of-venues-and-gms-" + end.strftime("%B-%Y").lower() + ".xlsx"
    link = entry["@id"] + "/download/" + filename
    size = entry["schema:contentSize"]
    if (not re.fullmatch(re.escape(root) + r"/resource/[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", entry["@id"])
            or entry["schema:url"] != link or f'href="{link}"' not in visible[entry["@id"]]
            or type(size) is not int or not 0 < size <= 1_000_000):
        raise ValueError("Changed DIA workbook link or file size")
    return end.isoformat(), link, size


def cell_text(cell, strings):
    value = cell.findtext("{*}v")
    if not value or cell.get("t", "n") not in ("n", "s"):
        raise ValueError("Missing or unsupported venue cell")
    if cell.get("t") == "s":
        if not value.isdecimal() or int(value) >= len(strings):
            raise ValueError("Invalid venue text index")
        value = strings[int(value)]
    clean = " ".join(value.replace("_x000D_", " ").split())
    if not clean or "\ufffd" in clean:
        raise ValueError("Blank or damaged venue cell")
    return clean


def read_book(raw):
    with zipfile.ZipFile(io.BytesIO(raw)) as book:
        if (len(book.namelist()) != len(set(book.namelist()))
                or sum(f.file_size for f in book.infolist()) > 10_000_000):
            raise ValueError("Duplicate or oversized workbook parts")
        workbook = ET.fromstring(book.read("xl/workbook.xml"))
        sheet, = workbook.findall(".//{*}sheet")
        if sheet.get("name") != "quarterly-list-of-venues-and-gm" or sheet.get("state", "visible") != "visible":
            raise ValueError("Unexpected venue worksheet")
        strings = ["".join(el.itertext()) for el in ET.fromstring(book.read("xl/sharedStrings.xml"))]
        grid = ET.fromstring(book.read("xl/worksheets/sheet1.xml"))
    rows = grid.findall("./{*}sheetData/{*}row")
    size = grid.find("{*}dimension")
    if (len(rows) < 2 or size is None or size.get("ref") != f"A1:J{len(rows)}"
            or grid.find(".//{*}f") is not None or grid.find(".//{*}mergeCell") is not None):
        raise ValueError("Incomplete or changed venue sheet")
    # A bad count or address does not resolve a duplicate venue identity.
    numbers = Counter()
    for i, row in enumerate(rows[1:], 2):
        for cell in row.findall(f"./{{*}}c[@r='E{i}']"):
            try:
                numbers[cell_text(cell, strings)] += 1
            except ValueError:
                pass  # The row check below reports unreadable cells.
    venues, skipped = [], []
    for i, row in enumerate(rows, 1):
        if row.get("r") != str(i):
            raise ValueError("Missing or shifted venue row")
        name = f"Row {i}"
        try:
            label = row.find(f"./{{*}}c[@r='F{i}']")
            if label is not None:
                name = cell_text(label, strings)
            if (row.get("hidden", "0") != "0"
                    or [cell.get("r") for cell in row] != [col + str(i) for col in "ABCDEFGHIJ"]):
                raise ValueError("Missing, hidden or shifted venue cells")
            values = [cell_text(cell, strings) for cell in row]
            if i == 1:
                if values != HEADERS:
                    raise ValueError("Changed DIA venue columns")
                continue
            society, licence, club, kind, number, venue, address, area, machines, jackpots = values
            if not all(v.isdecimal() for v in (number, machines, jackpots)):
                raise ValueError("Invalid venue number or counts")
            if numbers[number] != 1:
                raise ValueError("Duplicate venue number " + number)
            venues.append(dict(venue_number=number, venue=venue, area=area, address=address,
                               machines=int(machines), jackpots=int(jackpots), society=society,
                               licence_number=licence, club_type=club, venue_type=kind))
        except ValueError as exc:
            if i == 1:
                raise
            skipped.append(dict(name=name, row=i, reason=str(exc)))
    if not venues:
        raise ValueError("No verifiable venues")
    return venues, skipped


def download(url, **kwargs):
    body, _, final = nzfetch.fetch_bytes(url, **kwargs)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != HOST or actual.port not in (None, 443)
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")
            or parse_qs(actual.query, keep_blank_values=True) != parse_qs(expected.query, keep_blank_values=True)):
        raise ValueError("Redirect changed the requested URL or filters")
    return body


def matches_area(area, label):
    if not area:
        return True
    label = plain(label)
    return area == label or (area in ("auckland", "auckland council") and
                             (label == "auckland council" or label.startswith("auckland council ")))


def run(argv):
    meta = provenance(URL, OWNER)
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--venue", help="venue name contains this text")
    parser.add_argument("--area", help="exact territorial authority label or Auckland for all Auckland Council areas")
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if not 1 <= args.limit <= 50 or args.offset < 0:
            raise InputError("Use a limit of 1–50 and a nonnegative offset")
        if any(s is not None and not plain(s) for s in (args.area, args.venue)):
            raise InputError("Provide nonempty filters")
        data = download(URL, allowed_hosts={HOST}, timeout=15, max_bytes=500_000, expect_json=False).decode("utf-8")
        quarter, link, size = latest(data, nztime.now().date())
        meta.update(source_url=link, catalogue_url=URL, latest_data=quarter)
        time.sleep(10)  # Catalogue crawl delay.
        raw = download(link, allowed_hosts={HOST}, timeout=15, max_bytes=1_000_000)
        if len(raw) != size:
            raise ValueError("Workbook size disagrees with catalogue")
        rows, skipped = read_book(raw)
        meta.update(retrieved_at=provenance(link, OWNER)["retrieved_at"], workbook_venues=len(rows) + len(skipped),
                    skipped_count=len(skipped), skipped=skipped)
        area, venue = plain(args.area), plain(args.venue)
        matches = [r for r in rows if matches_area(area, r["area"]) and venue in plain(r["venue"])]
        if not matches:
            if skipped:
                return error_envelope(6, "Cannot verify a match in partial workbook", meta)
            raise InputError("No matching venues. Check the exact area or use part of the venue name.")
        page = matches[args.offset:args.offset + args.limit]
        if not page and args.offset:
            raise InputError(f"Offset outside {len(matches)} matches")
        end = args.offset + len(page)
        age = (nztime.now().date() - datetime.fromisoformat(quarter).date()).days
        notice = NOTE + age_warning(age)
        if skipped:
            notice += " Totals exclude skipped rows."
        meta.update(total=len(matches), returned=len(page), machines_in_matches=sum(r["machines"] for r in matches),
                    offset=args.offset, next_offset=end if end < len(matches) else None,
                    partial=bool(skipped) or len(page) < len(matches), paging_complete=end == len(matches), notice=notice)
        return result_envelope(page, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message = "Access blocked. Try a home connection." if code == 4 else f"network error: {exc}"
        return error_envelope(code, message, meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, IndexError, ET.ParseError, zipfile.BadZipFile,
            RuntimeError, EOFError, zlib.error, OSError) as exc:
        return error_envelope(6, f"Cannot verify DIA quarterly data: {exc}", meta)


def main(argv):
    result = run(argv)
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], file=sys.stderr)
    else:
        meta = result["meta"]
        print(f"{OWNER} | {meta['latest_data']} | retrieved {meta['retrieved_at']}")
        print(meta["source_url"])
        print(meta["notice"])
        if meta["skipped_count"]:
            print("Skipped", meta["skipped_count"], ", ".join(s["name"] for s in meta["skipped"]))
        print(f"{meta['returned']} of {meta['total']} matching venues | {meta['machines_in_matches'] if meta['total'] else 'unknown'} machines "
              f"across matches | next offset {meta['next_offset']}")
        for row in result["results"]:
            print("{venue_number} | {venue} | {area} | {machines} machines | {jackpots} jackpots".format(**row))
            print("  {address} | {society} | licence {licence_number} | {club_type} | {venue_type}".format(**row))
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
