#!/usr/bin/env python3
"""Read one ABC Local Radio capital-city guide day."""
import argparse
import html
import unicodedata
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qs, urlencode, urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

CITIES = ("Sydney", "Melbourne", "Canberra", "Brisbane", "Adelaide", "Perth", "Hobart", "Darwin")
HOST = "www.abc.net.au"
BASE = "https://" + HOST
OWNER = "Australian Broadcasting Corporation"
NOTE = ("ABC guide day, which can extend into the next local date. Times are scheduled. "
        "Actual broadcasts, late changes and guide update time unknown.")
LICENCE = "© ABC. Personal, non-commercial use only."


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def label(s):
    if not isinstance(s, str) or not s.strip() or "\ufffd" in s:
        raise ValueError("Missing or unreadable text")
    return " ".join(s.split())


def local_time(item, field, zone):
    dt = datetime.fromisoformat(label(item.get("raw" + field.title() + "Time")).replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("Missing offset")
    local = dt.astimezone(zone)
    if local.strftime("%I:%M%p").lstrip("0").lower() != item.get(field):
        raise ValueError("Clock disagrees with station time")
    return local


def programme(item, service, zone, day):
    if not isinstance(item, dict):
        raise ValueError("Unreadable item")
    stations = item.get("stationsInfo")
    if not isinstance(stations, list) or not any(isinstance(s, dict) and s.get("papiServiceId") == service
                                                 for s in stations):
        raise ValueError("Station mismatch")
    start = local_time(item, "start", zone)
    end = local_time(item, "end", zone)
    # Bound wall time before overlap checks, allowing a 25-hour autumn day.
    if (start.date() != day or end - start > timedelta(days=1)
            or start.astimezone(timezone.utc) >= end.astimezone(timezone.utc)):
        raise ValueError("Invalid guide date or time interval")
    url = item.get("url")
    if url is not None and (not isinstance(url, str) or not re.fullmatch(r"https?://www\.abc\.net\.au/[^\s]+", url)):
        raise ValueError("Unexpected programme link")
    people = item.get("presenters")
    presenters = []
    if people is not None:
        if not isinstance(people, list) or not all(isinstance(p, dict) for p in people):
            raise ValueError("Unexpected presenter list")
        presenters = [label(p.get("displayName")) for p in people]
    return dict(title=label(item.get("title")), start=start.isoformat(), end=end.isoformat(),
                presenters=presenters or None, programme_url=url)


def parse(feed, service, zone, day, meta):
    if (not isinstance(feed, dict) or set(feed) != {"formattedScheduleArray", "papiServiceIds", "serviceTimezone"}
            or feed["papiServiceIds"] != [service] or feed["serviceTimezone"] != zone.key):
        raise ValueError("Unconfirmed station, time zone or changed response")
    blocks = feed["formattedScheduleArray"]
    if (not isinstance(blocks, list) or not all(isinstance(b, dict) for b in blocks)
            or blocks and [b.get("timeBlockTitle") for b in blocks] != ["Early", "Morning", "Afternoon", "Evening"]):
        raise ValueError("Incomplete guide structure")
    if all(b.get("items") == [] and set(b) == {"timeBlockTitle", "items"} for b in blocks):
        meta.update(total=0, returned=0, skipped=[], skipped_count=0, gaps=[], partial=False,
                    paging_complete=True, guide_start=None, guide_end=None,
                    notice="No programmes listed. Broadcast schedule unknown. " + NOTE)
        return result_envelope([], meta)
    skipped, candidates = [], []
    total = 0
    for block in blocks:
        # A long programme can span a block without any new starts.
        items = block.get("items", [])
        if not isinstance(items, list):
            raise ValueError("Unexpected programme list")
        total += len(items)
        for pos, item in enumerate(items, 1):
            where = f'{block["timeBlockTitle"]} item {pos}'
            try:
                candidates.append((where, programme(item, service, zone, day)))
            except (ValueError, OverflowError) as exc:
                skipped.append(f"{where} ({exc})")
    # Programme IDs can recur after news breaks. Only conflicting intervals are ambiguous.
    candidates.sort(key=lambda pair: datetime.fromisoformat(pair[1]["start"]))
    ambiguous = set()
    for i, (_, row) in enumerate(candidates):
        for j in range(i + 1, len(candidates)):
            if datetime.fromisoformat(candidates[j][1]["start"]) >= datetime.fromisoformat(row["end"]):
                break
            ambiguous.update([i, j])
    rows = []
    for i, (where, row) in enumerate(candidates):
        if i in ambiguous:
            skipped.append(where + " (overlapping times)")
        else:
            rows.append(row)
    if not rows:
        raise ValueError("No verifiable programmes for this station date")
    gaps = [dict(after=a["end"], before=b["start"]) for a, b in zip(rows, rows[1:]) if a["end"] != b["start"]]
    first = datetime.fromisoformat(rows[0]["start"])
    last = datetime.fromisoformat(rows[-1]["end"])
    full_day = last.replace(tzinfo=None) - first.replace(tzinfo=None) == timedelta(days=1)
    meta.update(total=total, returned=len(rows), skipped=skipped, skipped_count=len(skipped), gaps=gaps,
                partial=bool(skipped or gaps or not full_day), paging_complete=True,
                guide_start=rows[0]["start"], guide_end=rows[-1]["end"], notice=NOTE)
    return result_envelope(rows, meta)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("city", type=lambda city: plain(city).title(), help=", ".join(CITIES))
    parser.add_argument("--date", help="Guide day YYYY-MM-DD, default today at the station")
    parser.add_argument("--json", action="store_true")
    url = BASE + "/listen/"
    try:
        args = parser.parse_args(argv)
        if args.city not in CITIES:
            raise Invalid("Choose a capital city from " + ", ".join(CITIES))
        zone = ZoneInfo("Australia/" + ("Sydney" if args.city == "Canberra" else args.city))
        today = datetime.now(zone).date()
        try:
            day = today if args.date is None else datetime.strptime(args.date, "%Y-%m-%d").date()
            if args.date is not None and args.date != day.isoformat():
                raise ValueError
        except ValueError:
            raise Invalid("Use YYYY-MM-DD for the station date") from None
        service = "LOCAL_" + args.city.upper()
        url = BASE + "/core-next/api/schedule?" + urlencode(dict(service=service, date=day.isoformat(),
                                                                 tz=zone.key, ratio="1x1"))
        raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts=[HOST], timeout=15, max_bytes=1_000_000,
                                            accept="application/json,*/*", expect_json=True)
        target = urlsplit(final)
        if (target._replace(query="").geturl().rstrip("/") != BASE + "/core-next/api/schedule"
                or parse_qs(target.query, keep_blank_values=True) != parse_qs(urlsplit(url).query)):
            raise ValueError("Redirect changed the schedule request")
        feed = json.loads(raw.decode("utf-8"))
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=day.isoformat())
        meta.update(city=args.city, timezone=zone.key, local_today=today.isoformat(), service=service,
                    guide_url=BASE + "/" + args.city.lower() + "/station-epg")
        return parse(feed, service, zone, day, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Station time zone data unavailable", provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        if isinstance(exc, nzfetch.UnexpectedReply):
            code = 6
        return error_envelope(code, str(exc), provenance(url, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"ABC schedule unavailable ({exc})", provenance(url, OWNER))


def main(argv):
    doc = lookup(argv)
    m = doc["meta"]
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif "error" in doc:
        print(doc["error"]["message"], file=sys.stderr)
    else:
        print("ABC", m["city"], m["latest_data"], m["timezone"], "retrieved", m["retrieved_at"])
        print(m["guide_url"], m["licence"], m["notice"], sep="\n")
        print(m["returned"], "of", m["total"], "scheduled slots")
        if m["partial"]:
            print("Partial guide. Check coverage and gaps.", *m["skipped"], *m["gaps"])
        for row in doc["results"]:
            print(row["start"], row["end"], row["title"], ", ".join(row["presenters"] or ["presenter unknown"]),
                  row["programme_url"] or "link unknown", sep=" | ")
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
