#!/usr/bin/env python3
"""Read the NZ Cruise Association's indicative 2026–27 calls, including cancellations."""
import argparse
from datetime import date, datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
from urllib.parse import parse_qsl, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

OWNER = "New Zealand Cruise Association"
HOST = "newzealandcruiseassociation.com"
PAGE = "https://newzealandcruiseassociation.com/schedules/"
LICENCE = "Copyright New Zealand Cruise Association. No open licence identified."
FIELDS = ["Ship", "Port", "Arrival", "Arrival time", "Departure", "Departure time", "Guests", "Crew"]
WARNING = ("Indicative 2026–27 listings only. NZCA expects changes. Includes past, added and cancelled rows. "
           "No confirmation of actual calls, guest or crew numbers. Times as printed, zone and update date "
           "unspecified. Blank fields are unknown. Overnight markers are preserved.")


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


def fetch_text(url, **options):
    raw, _, final = nzfetch.fetch_bytes(url, **options)
    expected, target = urlsplit(url), urlsplit(final)
    if (target.scheme != "https" or target.netloc.lower() != expected.netloc
            or target.path.removesuffix("/") != expected.path.removesuffix("/")
            or sorted(parse_qsl(target.query, keep_blank_values=True, strict_parsing=True))
            != sorted(parse_qsl(expected.query))):
        raise ValueError("Redirect changed the schedule, script or season sheet")
    return raw.decode("utf-8", "replace")


def script_url(page):
    src, = re.findall(r'<script [^>]*id="nzca-ship-schedule-js" src="([^"]+)"', page)
    url = html.unescape(src)
    if ("</html>" not in page or "ship-schedule-container" not in page
            or not re.fullmatch(r"https://newzealandcruiseassociation\.com/wp-content/"
                                r"litespeed/js/[a-f0-9]+\.js\?ver=[a-f0-9]+", url)):
        raise ValueError("Unexpected NZCA schedule page or script location")
    return url


def sheet_url(script):
    # Read the public season mapping as text only.
    mapping, = re.findall(r"var yearUrls=\{([^}]+)\}", script)
    url, = re.findall(r"'2026-27':'([^']+)'", mapping)
    if not re.fullmatch(r"https://docs\.google\.com/spreadsheets/d/e/[A-Za-z0-9_-]+/"
                        r"pubhtml/sheet\?headers=false&gid=[0-9]+", url):
        raise ValueError("Unexpected public sheet link")
    return url


def day(raw):
    value = datetime.strptime(raw, "%a %d %b %y").date()
    if value.strftime("%a %d %b %y") != raw or value.year not in (2026, 2027):
        raise ValueError("Unexpected season or weekday")
    return value.isoformat()


def count(raw):
    if not raw:
        return None
    if not re.fullmatch(r"(?:[1-9]\d{0,2}(?:,\d{3})+|0|[1-9]\d*)", raw):
        raise ValueError("Unrecognised guest or crew number")
    return int(raw.replace(",", ""))


def record(cells, number):
    ship, port, start, eta, end, etd, guests, crew = cells
    if not ship or not port or not any(c.isalpha() for c in ship) or not any(c.isalpha() for c in port):
        raise ValueError("Missing ship or port")
    for clock in (eta, etd):
        if clock not in ("", "o/n") and not re.fullmatch(r"(?:[01]?\d|2[0-3]):[0-5]\d", clock):
            raise ValueError("Unrecognised time")
    arrival, departure = day(start), day(end)
    if departure < arrival or (departure == arrival and ":" in eta and ":" in etd and etd.zfill(5) < eta.zfill(5)):
        raise ValueError("Departure before arrival")
    notes = re.findall(r"\b(cancelled|added)\b", (ship + " " + port).lower())
    return dict(sheet_row=number, ship=ship, port=port, annotations=notes, arrival_date=arrival,
                arrival_time=eta or None, departure_date=departure, departure_time=etd or None,
                guests=count(guests), crew=count(crew))


def parse(page, gid, today):
    if (page.count("</html>") != 1 or re.search(r"""\brel\s*=\s*['"]?next\b""", page, re.I)
            or f"switchToSheet('{gid}')" not in page):
        raise ValueError("Incomplete, paged or changed schedule")
    bodies = re.findall(r"<tbody>.*?</tbody>", page, re.S)
    if not bodies or len(bodies) != page.count("<table") or len(bodies) != page.count("</table>"):
        raise ValueError("Incomplete sheet tables")
    if page.count('class="grid-chunk"') != len(bodies) - 1:
        raise ValueError("Missing sheet block")
    result, skipped = [], []
    position = 0
    for body in bodies:
        rows = ET.fromstring(body)
        if not len(rows):
            raise ValueError("Empty sheet block")
        for row in rows:
            if (row.tag != "tr" or not len(row) or row[0].tag != "th"
                    or row[0].get("id") != f"{gid}R{position}"
                    or "".join(row[0].itertext()).strip() != str(position + 1)):
                raise ValueError(f"Missing or changed row {position + 1}")
            cells = [" ".join("".join(c.itertext()).split()) for c in row[1:]]
            valid = (len(cells) == len(FIELDS) and all(c.tag == "td" for c in row[1:])
                     and not any("colspan" in c.attrib or "rowspan" in c.attrib for c in row)
                     and not any("\ufffd" in value for value in cells))
            if position == 0:
                if not valid or cells != FIELDS:
                    raise ValueError("Unexpected cruise schedule headings")
            else:
                try:
                    if not valid:
                        raise ValueError("Unreadable or misaligned cells")
                    result.append(record(cells, position + 1))
                except ValueError as exc:
                    # In a short row, locate the arrival column before trusting either label.
                    aligned = len(cells) >= 3 and re.fullmatch(r"\w{3} \d{2} \w{3} \d{2}", cells[2])
                    ship, port = cells[:2] if valid or aligned else ("", "")
                    skipped.append(dict(sheet_row=position + 1, ship=ship, port=port, reason=str(exc)))
            position += 1
    if {r["arrival_date"][:4] for r in result} != {"2026", "2027"}:
        raise ValueError("Incomplete 2026–27 season")
    return result, skipped


def query(args):
    filters = {}
    for key in ("ship", "port"):
        value = getattr(args, key)
        if value is not None:
            value = plain(value)
            if not any(c.isalnum() for c in value):
                raise InputError(f"Enter a {key} name")
            filters[key] = value
    for key in ("arrival", "departure", "on"):
        value = getattr(args, key)
        if value is None:
            continue
        try:
            if date.fromisoformat(value).isoformat() != value:
                raise ValueError
        except ValueError:
            raise InputError(f"Expected --{key} YYYY-MM-DD") from None
    return filters


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--ship", help="substring of the published ship label")
    parser.add_argument("--port", help="substring of the published port label")
    parser.add_argument("--arrival", help="arrival date YYYY-MM-DD as printed")
    parser.add_argument("--departure", help="departure date YYYY-MM-DD as printed")
    parser.add_argument("--on", help="date YYYY-MM-DD within the listed arrival and departure dates, inclusive")
    parser.add_argument("--json", action="store_true")
    url = PAGE
    retry = None
    try:
        args = parser.parse_args(argv)
        filters = query(args)
        url = script_url(fetch_text(PAGE, timeout=15, allowed_hosts={HOST}))
        url = sheet_url(fetch_text(url, timeout=15, allowed_hosts={HOST}))
        sheet = fetch_text(url, timeout=20, allowed_hosts={"docs.google.com"}, max_bytes=3_000_000)
        today = datetime.now(NZ).date()
        rows, skipped = parse(sheet, url.split("gid=")[1], today)
        warning = WARNING
        if max(row["departure_date"] for row in rows) < today.isoformat():
            warning = "Season has ended. Historical calls only. " + warning
        selected = [r for r in rows if all(v in plain(r[k]) for k, v in filters.items())
                    and (not args.arrival or r["arrival_date"] == args.arrival)
                    and (not args.departure or r["departure_date"] == args.departure)
                    and (not args.on or r["arrival_date"] <= args.on <= r["departure_date"])]
        if not selected and skipped:
            raise ValueError(f"No match in readable rows. Unknown for skipped rows {skipped}")
        if not selected:
            raise InputError("No matching rows in the published 2026–27 schedule. Calls unknown.")
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = f"network error: {exc}", exc.retry_after
    except (ValueError, ET.ParseError) as exc:
        code, message = 6, f"Cannot verify NZCA schedule: {exc}"
    else:
        meta = provenance(url, OWNER, licence=LICENCE, latest_data="2026-27")
        meta.update(schedule_page=PAGE, total=len(rows) + len(skipped), returned=len(selected), paging_complete=True,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                    warning=warning, timezone=None, update_date=None)
        if args.json:
            print(json.dumps(result_envelope(selected, meta), ensure_ascii=False))
        else:
            print(OWNER, PAGE, "Retrieved", meta["retrieved_at"], url, sep="\n")
            print(warning)
            print(len(selected), "of", meta["total"], "rows")
            if skipped:
                print("Partial schedule. Skipped", len(skipped), "rows")
                for row in skipped:
                    print(row["sheet_row"], row["ship"], row["port"], row["reason"])
            print(" | ".join(FIELDS))
            for r in selected:
                print(" | ".join(str(r[k]) if r[k] is not None else "unknown" for k in (
                    "ship", "port", "arrival_date", "arrival_time", "departure_date", "departure_time", "guests", "crew")))
        return 0
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(url, OWNER), retry_after=retry)))
    else:
        print(url, message, file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
