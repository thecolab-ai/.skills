#!/usr/bin/env python3
"""Read the current two-day Love Port Stephens departure board."""
import html
import unicodedata
import argparse
from datetime import datetime, timedelta, timezone
from html import unescape
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

URL = "https://loveps.com.au/departures/"
FERRY = "https://loveps.com.au/tea-gardens-ferry/"
ZONE = "Australia/Sydney"
OWNER = "Love Port Stephens"
LICENCE = "No open licence found"
NOTICE = ("Scheduled listings only. The board may omit earlier departures and services. "
          "Board update time does not establish operator confirmation, seats or boarding point.")
OUTAGE_MESSAGE = "Live departure information is temporarily unavailable"
OUTAGE_NOTICE = OUTAGE_MESSAGE + ". Please check again shortly."
# HTML rel is a space-separated list of link types.
PAGING = re.compile(
    r"""(?<![\w-])rel\s*=\s*(?:["'](?:[^"']*\s)?)?next(?=["'\s/>])"""
    r"""|\bhref\s*=\s*["']?[^"'<>\s]*[?&](?:amp;)?page=\d""", re.I
)


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"loveps.com.au"}, timeout=15,
                                         max_bytes=500_000 if url == FERRY else 1_500_000)
    target = urlsplit(final)
    source = urlsplit(url)
    if (target.scheme != source.scheme or target.hostname != source.hostname or target.query
            or target.path.removesuffix("/") != source.path.removesuffix("/")):
        raise ValueError("Redirect changed the requested page")
    return body.decode("utf-8", "replace")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class BoardUnavailable(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(cell):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", cell)).split())


def display_times(table, today):
    """Match the visible departure columns to the events in the structured list."""
    headers = [clean(cell) for cell in re.findall(r"<th\b[^>]*>(.*?)</th>", table, re.S)]
    if headers != ["Operator", "Cruise / Vessel", "Duration", "Key Features", "Pricing (AUD)",
                   "Today's Departure Times", "Next Scheduled Departures"]:
        raise ValueError("Unexpected departure columns")
    body, = re.findall(r"<tbody>(.*?)</tbody>", table, re.S)
    groups = re.findall(r"<tr>(.*?)</tr>", body, re.S)
    if re.sub(r"<tr>.*?</tr>", "", body, flags=re.S).strip() or body.count("<tr") != len(groups):
        raise ValueError("Missing or changed departure rows")
    displayed = {}
    duplicates = set()
    count = 0
    for group in groups:
        operator, service, duration, _, _, current, upcoming = re.findall(r"<td>(.*?)</td>", group, re.S)
        service = clean(re.sub(r"<a .*?</a>", "", service, flags=re.S))
        name, _, vessel = service.partition(" · ")
        duration = clean(duration)
        for offset, cell in enumerate((current, upcoming)):
            for entry in re.split(r"<br\s*/?>", cell):
                text = clean(entry)
                if text in ("", "—", "No departure listed today"):
                    continue
                count += 1
                label = text.removesuffix(" (sold out)")
                try:
                    if re.fullmatch(r"\d{1,2}:\d{2} [ap]m", label):
                        day = today + timedelta(days=offset)
                        dt = datetime.combine(day, datetime.strptime(label, "%I:%M %p").time())
                    else:
                        dt = datetime.strptime(label, "%d %b %Y %I:%M %p")
                except ValueError:
                    # An unparseable time cannot corroborate a scheduled event.
                    continue
                key = clean(operator), name, dt
                if key in displayed:
                    duplicates.add(key)
                    continue
                details = dict(vessel=vessel or None, duration=None if duration == "Not listed" else duration or None)
                if label != text:
                    details["board_label"] = "sold out"
                displayed[key] = details
    return displayed, count, duplicates


def departure_key(event, today, zone):
    start = datetime.fromisoformat(event["startDate"])
    if (start.tzinfo is None or start.utcoffset() != start.astimezone(zone).utcoffset()
            or (start.date() - today).days not in (0, 1)):
        raise ValueError("Departure outside board dates or wrong UTC offset")
    operator = event["organizer"]["name"].strip()
    service = event["name"].strip()
    return (operator, service, start.replace(tzinfo=None)), start


def departure(event, key, start, now, displayed):
    if event["@type"] != "Event":
        raise ValueError("Unexpected event type")
    if event["eventStatus"].rsplit("/", 1)[-1] != "EventScheduled":
        raise ValueError("Unexpected event status")
    operator, service, _ = key
    if not operator or not service or key not in displayed:
        raise ValueError("Unverified operator, service or time")
    return dict(operator=operator, service=service, departure=start.isoformat(),
                already_due=start <= now, **displayed[key])


def parse(page, now, skipped=None):
    zone = ZoneInfo(ZONE)
    today = now.astimezone(zone).date()
    table, = re.findall(r"<!-- live-departures:start -->(.*?)<!-- live-departures:end -->", page, re.S)
    if PAGING.search(page):
        raise ValueError("Paged departure board")
    if re.fullmatch(rf"<p>\s*{re.escape(OUTAGE_NOTICE)}\s*</p>", table.strip()):
        raise BoardUnavailable(OUTAGE_NOTICE)
    # A CSS override can reveal hidden DOM text, and aria-hidden only affects accessibility.
    # A contradictory board is unsafe to quote when we cannot resolve its visibility.
    board_text = " ".join(empty_page.read(table).lines(include_hidden=True))
    if OUTAGE_MESSAGE.casefold() in board_text.casefold():
        raise ValueError("Temporary-outage notice mixed with other board content")
    stamp = None
    if "Last Updated:" in table:
        stamp, = re.findall(r'Last Updated: <time datetime="([^"]+)">', table)
        updated = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        if updated.tzinfo is None or updated > now + timedelta(minutes=1):
            raise ValueError("Future or invalid departure board time")
        today = updated.astimezone(zone).date()
    raw, = re.findall(r'<script type="application/ld\+json" id="json-ld-departures">(.*?)</script>', page, re.S)
    listing = json.loads(raw)
    items = listing["itemListElement"]
    if (listing["@type"] != "ItemList" or listing["url"] != URL or not isinstance(items, list)
            or type(listing["numberOfItems"]) is not int or len(items) != listing["numberOfItems"]):
        raise ValueError("Incomplete departure board")
    displayed, count, duplicates = display_times(table, today)
    if count != len(items):
        raise ValueError("Inconsistent departure counts")
    if not items:
        if not stamp or re.search(r"unavailable|unable to load|failed to load|access denied", table, re.I):
            raise ValueError("Unverified empty departure board")
        return stamp, []
    rows = []
    seen = set()
    for index, item in enumerate(items, 1):
        if isinstance(item, dict) and item.get("position", index) != index:
            raise ValueError("Unexpected event order")
        event = item.get("item") if isinstance(item, dict) else None
        key = None
        try:
            key, start = departure_key(event, today, zone)
            if not isinstance(item, dict) or item.get("@type") != "ListItem" or "position" not in item:
                raise ValueError("Malformed list item")
            if key in duplicates:
                raise ValueError("Duplicate displayed departure")
            rows.append(departure(event, key, start, now, displayed))
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            if skipped is None:
                raise
            name = event.get("name") if isinstance(event, dict) else None
            skipped.append(f"{name or 'Unnamed'} (event {index}, {exc})")
        # A cancellation must not disappear behind a scheduled copy of the same event.
        if key is not None and key not in duplicates:
            if key in seen:
                raise ValueError("Duplicate departure event")
            seen.add(key)
    if not rows:
        raise ValueError("No verifiable scheduled departures")
    return stamp, rows


def ferry_rule():
    page = fetch_text(FERRY)
    if PAGING.search(page):
        raise ValueError("Paged ferry FAQ")
    raw, = re.findall(r'<script type="application/ld\+json" id="json-ld-tea-gardens-ferry">(.*?)</script>',
                      page, re.S)
    faq, = (entry for entry in json.loads(raw)["@graph"] if entry["@type"] == "FAQPage")
    answer, = (q["acceptedAnswer"]["text"] for q in faq["mainEntity"]
               if q["name"] == "Does the ferry operate every day?")
    if not answer.strip():
        raise ValueError("No ferry service rule")
    return answer


def lookup(args, meta):
    term = plain(args.match or "")
    if args.match is not None and not term:
        raise InputError("Supply a nonblank service, vessel or operator")
    page = fetch_text(URL)
    now = datetime.now(timezone.utc)
    skipped = []
    stamp, rows = parse(page, now, skipped)
    today = now.astimezone(ZoneInfo(ZONE)).date()
    selected_date = (today + timedelta(days=int(args.day == "tomorrow"))).isoformat() if args.day else None
    matches = [r for r in rows if (not selected_date or r["departure"].startswith(selected_date))
               and (term in plain(r["operator"]) or term in plain(r["service"]) or term in plain(r["vessel"]))]
    meta.update(board_updated=stamp, retrieved_at=now.isoformat().replace("+00:00", "Z"),
                timezone=ZONE, local_today=today.isoformat(), selected_date=selected_date,
                total=len(rows), matched=len(matches), paging_complete=True, notice=NOTICE)
    if not stamp:
        meta["notice"] += " Board update time missing. Confirm departures with the operator."
    else:
        updated = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        if now - updated > timedelta(minutes=15) or updated.astimezone(ZoneInfo(ZONE)).date() != today:
            meta["notice"] += " Older board. Listed times may be out of date."
    if skipped:
        meta.update(partial=True, skipped=skipped, skipped_count=len(skipped), paging_complete=False)
        meta["notice"] += f" Skipped {len(skipped)}: {', '.join(skipped)}."
        if not matches:
            raise ValueError("No verified match on a partial board. " + meta["notice"])
    if not rows:
        meta["notice"] += " No departures listed. Operating status unknown."
        return result_envelope([], meta)
    if not matches:
        raise InputError("No matching board entries. Other or earlier services may exist.")
    if any("tea gardens ferry" in r["operator"].casefold() for r in matches):
        meta["ferry_faq_url"] = FERRY
        meta["ferry_operating_days"] = ferry_rule()
        meta["ferry_faq_updated"] = None
        meta["ferry_faq_retrieved_at"] = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        meta["notice"] += (" Ferry times can contradict the operating days FAQ, including holiday closures."
                           " Report both and treat any conflicting sailing as unconfirmed.")
    return result_envelope(matches, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--match", help="operator, vessel or service fragment", default=None)
    parser.add_argument("--day", choices=("today", "tomorrow"))
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=LICENCE)
    try:
        payload = lookup(parser.parse_args(argv), meta)
    except InputError as exc:
        payload = error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        payload = error_envelope(3, f"Missing time zone {ZONE}", meta)
    except BoardUnavailable as exc:
        payload = error_envelope(5, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        payload = error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        payload = error_envelope(6, f"Cannot verify departures: {exc}", meta)
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], file=sys.stderr)
    else:
        print(meta["notice"])
        if "ferry_operating_days" in meta:
            print("Ferry FAQ (undated)", FERRY, "retrieved", meta["ferry_faq_retrieved_at"])
            print(meta["ferry_operating_days"])
        print(OWNER, URL, LICENCE)
        print("Board updated", meta["board_updated"], "retrieved", meta["retrieved_at"])
        print(f"{meta['matched']}/{meta['total']} listed departures in {ZONE}")
        for row in payload["results"]:
            details = [row["departure"], row["operator"], row["service"]]
            if row["vessel"]:
                details.append("Vessel " + row["vessel"])
            if row["duration"]:
                details.append("Duration " + row["duration"])
            if row.get("board_label"):
                details.append("(sold out)")
            if row["already_due"]:
                details.append("(time reached)")
            print(" | ".join(details))
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
