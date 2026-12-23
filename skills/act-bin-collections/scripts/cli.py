#!/usr/bin/env python3
"""Read the ACT City Services household bin calendar for a suburb."""
import argparse
import calendar
from datetime import datetime, timedelta, timezone
from html import unescape
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://www.cityservices.act.gov.au/recycling-and-waste/bins"
OWNER = "ACT Government City Services"
LICENCE = "© ACT Government. Restricted reuse. https://www.cityservices.act.gov.au/copyright"
SCOPE = ("One calendar month, including past dates. Individual household bins only. "
         "Shared bins and collection completion unknown.")
LABELS = {"generalwastebin": "General waste bin", "greenwastebin": "Green waste bin",
          "recyclingbin": "Recycling bin", "fogobin": "FOGO bin"}


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def one(pattern, text):
    hits = re.findall(pattern, text, re.S)
    if len(hits) != 1:
        raise ValueError("Missing or repeated calendar field")
    return hits[0].strip()


def clean(text):
    return " ".join(unescape(text).split())


def key(text):
    return clean(text).casefold().replace("’", "'").replace(" (", " ").replace(")", "")


def notices(page):
    blocks = re.findall(r'<div class="uikit-page-alerts [^"]*">(.*?)</div>', page, re.S)
    if len(blocks) != page.count('class="uikit-page-alerts') or any("<div" in b for b in blocks):
        raise ValueError("Unrecognised service notice")
    notes = [clean(re.sub("<[^>]+>", " ", b)) for b in blocks]
    if not all(notes):
        raise ValueError("Empty service notice")
    return notes


def events(section, month, today):
    days = calendar.monthrange(month.year, month.month)[1]
    cells = re.findall(r'<td class="date([^"]*)"[^>]*>(.*?)</td>', section, re.S)
    if len(cells) != days or section.count('class="dateLink"') != days:
        raise ValueError("Incomplete month")
    entries = []
    kinds = set()
    for day, (classes, cell) in enumerate(cells, start=1):
        date = month.replace(day=day)
        date_text = one(r'<a class="dateLink" [^>]+SQ_CALENDAR_DATE=([0-9-]+)">', cell)
        if date_text != date.isoformat() or one(r'<a class="dateLink" [^>]+>(\d+)</a>', cell) != str(day):
            raise ValueError("Wrong month, out of order or missing day")
        items = re.findall(r'class="event"><span class="binicon-([^"]+)"></span>([^<]+)</div>', cell)
        if (bool(items) != ("eventDate" in classes.split()) or len(items) != cell.count('class="event"')
                or len(items) != cell.count("binicon-") or len({code for code, _ in items}) != len(items)):
            raise ValueError("Incomplete or repeated bin entry")
        for code, label in items:
            if code not in LABELS or LABELS[code].casefold() != clean(label).casefold():
                raise ValueError("Unrecognised bin type")
            kinds.add(code)
        if items:
            entries.append(dict(date=date_text, day=date.strftime("%A"), past=date < today,
                                bins=[clean(label) for _, label in items]))
    if (len(kinds) != 3 or not {"generalwastebin", "recyclingbin"} <= kinds
            or sum(len(e["bins"]) for e in entries) != section.count('class="event"')):
        raise ValueError("Missing or unexpected monthly bin schedule")
    return entries


def parse(page, query, month, now):
    if "</html>" not in page or "\ufffd" in page:
        raise ValueError("Incomplete household calendar")
    generated = one(r"Page generated: (\d+ \w+ \d{4} \d\d:\d\d:\d\d)", page)
    local = ZoneInfo("Australia/Sydney")
    stamp = datetime.strptime(generated, "%d %B %Y %H:%M:%S").replace(tzinfo=local)
    if not -timedelta(minutes=5) <= now - stamp <= timedelta(hours=24):
        raise ValueError("Stale or future page generation time")
    selector = one(r'<select id="suburb-selector"[^>]*>(.*?)</select>', page)
    options = re.findall(r'<option data-ref="([a-z-]+)" data-collection-day="[^"]+" '
                         r'value="([^"]+)">([^<]+)</option>', selector)
    pieces = re.split(r'<div class="([a-z-]+) calendar-pdf">', page)
    calendars = dict(zip(pieces[1::2], pieces[2::2]))
    if (not options or len(options) + 1 != selector.count("<option")
            or len({key(value) for _, value, _ in options}) != len(options)
            or len(calendars) != len(pieces) // 2 or set(calendars) != {ref for ref, _, _ in options}):
        raise ValueError("Incomplete suburb selector or calendars")
    for suburb in ("dunlop", "lyneham"):
        zones = {key(v) for _, v, _ in options if key(v).startswith(suburb + " ")}
        if zones != {suburb + " north", suburb + " south"}:
            raise ValueError("Missing split suburb zone")
    matched = []
    for ref, value, label in options:
        if key(query) in {key(value), key(value.split(" (")[0]), key(label)}:
            entries = events(calendars[ref], month, now.astimezone(local).date())
            matched.append(dict(zone=clean(label), dates=entries))
    if not matched:
        raise InputError("No matching calendar. Enter a full ACT suburb or zone name.")
    return matched, dict(page_generated=stamp.isoformat(), page_notices=notices(page),
                         total_zones=len(options), matched_zones=len(matched), paging_complete=True)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("suburb", help="full suburb, optionally including the zone")
    parser.add_argument("--next-month", action="store_true")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=LICENCE)
    meta.update(scope=SCOPE, timezone="Australia/Sydney")
    try:
        args = parser.parse_args(argv)
        if not key(args.suburb):
            raise InputError("Supply the full suburb name")
        local = ZoneInfo("Australia/Sydney")
        today = datetime.now(local).date()
        month = today.replace(day=1)
        if args.next_month:
            month = (month + timedelta(days=31)).replace(day=1)
            meta["source_url"] += "?SQ_CALENDAR_VIEW=month&SQ_CALENDAR_DATE=" + month.isoformat()
        page = nzfetch.fetch_text(meta["source_url"], allowed_hosts={"www.cityservices.act.gov.au"},
                                  timeout=15, max_bytes=1_000_000)
        now = datetime.now(timezone.utc)
        meta.update(retrieved_at=now.isoformat().replace("+00:00", "Z"), local_date=today.isoformat(),
                    calendar_month=month.strftime("%Y-%m"))
        if today != now.astimezone(local).date():
            raise ValueError("Local date changed during retrieval. Retry.")
        rows, info = parse(page, args.suburb, month, now)
        meta.update(info)
        payload = result_envelope(rows, meta)
    except InputError as exc:
        payload = error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        payload = error_envelope(3, "Australia/Sydney time zone data required", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        payload = error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except ValueError as exc:
        payload = error_envelope(6, f"Cannot verify collection calendar: {exc}", meta)
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], meta["source_url"], meta["retrieved_at"], file=sys.stderr)
    else:
        print(f"{OWNER} · {meta['source_url']}\n{LICENCE}\nRetrieved {meta['retrieved_at']}")
        print(f"{len(rows)} of {meta['total_zones']} zones · Canberra as of {today} · {SCOPE}")
        for note in meta["page_notices"]:
            print(note)
        for row in rows:
            print(row["zone"])
            for item in row["dates"]:
                print(item["date"], item["day"], ", ".join(item["bins"]), "(past)" if item["past"] else "")
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
