#!/usr/bin/env python3
"""Read Australian capital-city XMLTV programmes starting on one local day."""
import html
import unicodedata
import argparse
from datetime import date, datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "XMLTV.net"
BASE = "https://xmltv.net/xml_files/"
GUIDE_HOSTS = {"xmltv.net", "www.xmltv.net"}
DETAILS = {"subtitle": "sub-title", "episode": "episode-num[@system='SxxExx']",
           "category": "category", "rating": "rating/value"}
CITIES = ("Adelaide", "Brisbane", "Canberra", "Darwin", "Hobart", "Melbourne", "Perth", "Sydney")
CACHE = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "au-tv-guide"
NOTE = ("Programmes starting on the local calendar day only. Community listings can include radio, "
        "simulcasts and gaps. Missing listings, feed update time and actual broadcast status unknown.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def check_content(element):
    if (element.text or "").strip() or any((el.tail or "").strip() for el in element):
        raise ValueError(f"Unexpected text in XMLTV {element.tag}")
    if element.tag != "tv":
        for child in element.iter():
            if child is not element and child.tag in ("programme", "channel", "error"):
                raise ValueError(f"Unexpected nested XMLTV {child.tag}")


def field(element, path):
    """Read one plain text field. Ambiguous or nested values are unusable."""
    nodes = element.findall(path)
    if len(nodes) == 1 and not len(nodes[0]) and visible(nodes[0].text):
        return nodes[0].text.strip()
    return None


def extract(raw):
    try:
        root = ET.fromstring(raw)
    except LookupError as exc:
        raise ValueError("Unknown XMLTV encoding") from exc
    if root.tag != "tv" or any(el.tag not in ("channel", "programme") for el in root):
        raise ValueError("Unrecognised XMLTV document")
    check_content(root)
    channels, shows = [], []
    channel_list = root.find("programme") is None
    for c in root.findall("channel"):
        check_content(c)
        if channel_list and any(el.tag not in ("display-name", "lcn", "icon", "url") for el in c):
            raise ValueError("Unrecognised channel list")
        name = c.find("display-name")
        channels.append([c.get("id"), field(c, "lcn"), name.text if name is not None and not len(name) else None])
    for p in root.findall("programme"):
        check_content(p)
        details = {key: value for key, path in DETAILS.items() if (value := field(p, path))}
        if "subtitle" not in details and any(len(s) or visible(s.text) for s in p.findall("sub-title")):
            details["subtitle"] = None  # Unreadable, unlike an absent or blank subtitle.
        if p.find("previously-shown") is not None:
            details["previously_shown"] = True
        shows.append([p.get("channel"), p.get("start"), p.get("stop"), field(p, "title"), details])
    return channels, shows


def stamp(value):
    if not value or not re.fullmatch(r"[0-9]{14} [+-][0-9]{4}", value):
        raise ValueError("Missing or unknown XMLTV offset")
    return datetime.strptime(value, "%Y%m%d%H%M%S %z").astimezone(timezone.utc)


def visible(value):
    return isinstance(value, str) and any(not ch.isspace() and unicodedata.category(ch) != "Cf" for ch in value)


def schedule(data, now):
    channels, shows = data
    by_id, programs, skipped = {}, {}, []
    for index, (key, number, name) in enumerate(channels, 1):
        if not (visible(key) and visible(name) and number and number.isdecimal()) or key in by_id:
            skipped.append(f"Invalid or duplicate channel #{index} {key or '?'} {name or '?'}")
            continue
        by_id[key] = (number, name.strip())
        programs[key] = []
    current_slot = False
    for index, (key, start, stop, title, details) in enumerate(shows, 1):
        if not isinstance(details, dict) or details.get("previously_shown", True) is not True:
            raise ValueError("Invalid cached programme details")
        try:
            a, b = stamp(start), stamp(stop)
            if key not in programs or b <= a or b.year == 9999:
                raise ValueError("Invalid channel or time range")
            # A missing title does not make the rest of a current feed stale.
            current_slot |= a <= now < b
            if visible(title) and "subtitle" in details and details["subtitle"] is None:
                # Keep the known start and title, but a subtitle search may miss it.
                skipped.append(f"Unreadable subtitle for programme #{index} {key} {start} {title}")
                details = details.copy()
                del details["subtitle"]
            if not visible(title) or any(k not in DETAILS or not visible(v)
                                         for k, v in details.items() if k != "previously_shown"):
                raise ValueError("Invalid title or programme details")
        except (ValueError, OverflowError) as exc:
            skipped.append(f"Programme #{index} {key or '?'} {start or '?'} {title or '?'} ({exc})")
            continue
        programs[key].append((a, b, title.strip(), details))
    for key, entries in programs.items():
        # Earliest finish retains the most non-overlapping listings.
        keep = []
        for entry in sorted(entries, key=lambda e: (e[1], e[0])):
            if keep and entry[0] < keep[-1][1]:
                skipped.append(f"Overlapping programme {key} {entry[0]:%Y%m%d%H%M%S %z} {entry[2]}")
            else:
                keep.append(entry)
        programs[key] = keep
    # A gap at retrieval time need not invalidate the day's other listings.
    if not by_id or (shows and not any(programs.values())):
        raise ValueError("Guide has no usable records")
    if shows and not current_slot and not any(items and items[0][0] <= now < items[-1][1] for items in programs.values()):
        raise ValueError("Guide is empty, future or out of date")
    return by_id, programs, skipped


def save(path, payload):
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as tmp:
            try:
                json.dump(payload, tmp)
                tmp.close()
                Path(tmp.name).replace(path)
            finally:
                Path(tmp.name).unlink(missing_ok=True)
    except OSError:
        pass  # A read-only filesystem still permits a fresh lookup.


def load(city, url):
    path = CACHE / (city + ".json")
    now = datetime.now(timezone.utc)
    try:
        saved = json.loads(path.read_text())
        age = now - datetime.fromisoformat(saved["retrieved"])
        if saved["url"] == url and timedelta(0) <= age < timedelta(hours=12) and saved["data"][1]:
            parsed = schedule(saved["data"], now)
            if not parsed[2]:
                return parsed, saved["retrieved"], True
    except (OSError, KeyError, IndexError, ValueError, TypeError, AttributeError, OverflowError):
        pass
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts=GUIDE_HOSTS, timeout=30, max_bytes=20000000)
    if final not in {f"https://{host}{port}/xml_files/{city}.xml"
                     for host in GUIDE_HOSTS for port in ("", ":443")}:
        raise ValueError("Redirect did not preserve the requested city guide")
    now = datetime.now(timezone.utc)
    data = extract(raw)
    parsed = schedule(data, now)
    retrieved = now.isoformat(timespec="seconds")
    if data[1] and not parsed[2]:
        save(path, dict(url=url, retrieved=retrieved, data=data))
    return parsed, retrieved, False


def lookup(args, url):
    zone = ZoneInfo("Australia/" + ("Sydney" if args.city == "Canberra" else args.city))
    try:
        day = date.fromisoformat(args.date) if args.date is not None else datetime.now(zone).date()
        if day == date.min or day.year == 9999 or (args.date is not None and args.date != day.isoformat()):
            raise ValueError
    except ValueError:
        raise Invalid("Supply the local date as YYYY-MM-DD") from None
    if args.channel is None and args.title is None:
        raise Invalid("Select a channel number or a title fragment")
    if args.title is not None and not plain(args.title):
        raise Invalid("Supply a nonblank title")
    if args.channel is not None and not args.channel.isdecimal():
        raise Invalid("Use a channel number from the guide")
    (channels, programs, skipped), retrieved, cached = load(args.city, url)
    midnight = datetime(day.year, day.month, day.day, tzinfo=zone)
    start = midnight.astimezone(timezone.utc)
    end = (midnight + timedelta(days=1)).astimezone(timezone.utc)
    term = plain(args.title) if args.title else ""
    rows, gaps = [], []
    selected = 0
    day_covered = False
    selected_gap = False
    for key, (number, name) in channels.items():
        wanted = args.channel is None or number == args.channel
        through = start
        incomplete = False
        for a, b, title, details in programs[key]:
            if b <= start or a >= end:
                continue
            if a > through:
                incomplete = True
            through = b
            if wanted and a >= start and (not term or term in plain(title) or term in plain(details.get("subtitle"))):
                rows.append(dict(channel=number, name=name, title=title, start=a.astimezone(zone).isoformat(),
                                 stop=b.astimezone(zone).isoformat(), order=a, **details))
        complete = not incomplete and through >= end
        day_covered |= complete
        if not wanted:
            continue
        selected += 1
        if not complete:
            gaps.append(dict(channel=number, name=name))
            # Some declared services have no listings anywhere in a valid city file.
            if programs[key]:
                selected_gap = True
    if not rows and skipped:
        raise ValueError(f"Matching starts unknown. Skipped {len(skipped)} records or fields. " + " | ".join(skipped))
    if not selected:
        raise Invalid("Unknown channel number for this city")
    latest = max((items[-1][1] for items in programs.values() if items), default=None)
    if latest and not rows and (not day_covered or selected_gap):
        raise Invalid("Incomplete guide coverage for the requested day. Matching starts unknown.")
    rows.sort(key=lambda r: (r["order"], int(r["channel"])))
    for row in rows:
        del row["order"]
    meta = provenance(url, OWNER, latest_data=latest.astimezone(zone).isoformat() if latest else None,
                      retrieved_at=retrieved)
    meta.update(city=args.city, local_day=day.isoformat(), timezone=zone.key, cached=cached,
                returned=len(rows), total_matches=len(rows), paging_complete=True, partial_coverage=bool(gaps or skipped),
                skipped_count=len(skipped), skipped_records=skipped,
                selected_channels=selected, channels_with_gaps=gaps, notice=NOTE)
    if not latest:
        meta["notice"] = "No programmes listed. Broadcast schedule unknown. " + NOTE
    elif not rows:
        meta["notice"] = "No matching programme starts listed. " + NOTE
    return result_envelope(rows, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("city", type=lambda s: plain(s).title(), choices=CITIES)
    parser.add_argument("--date", help="local YYYY-MM-DD (default today)")
    parser.add_argument("--channel", help="logical channel number")
    parser.add_argument("--title", help="case-insensitive programme title or subtitle fragment")
    parser.add_argument("--json", action="store_true")
    url = BASE
    try:
        args = parser.parse_args(argv)
        url += args.city + ".xml"
        data = lookup(args, url)
    except Invalid as exc:
        data = error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        data = error_envelope(code, f"Source unavailable. {exc}", provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, OverflowError, ET.ParseError) as exc:
        data = error_envelope(6, f"Unusable XMLTV guide. {exc}", provenance(url, OWNER))
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], url, meta["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, url, "retrieved", meta["retrieved_at"], "cached" if meta["cached"] else "fresh download")
        print("Programme starts", meta["returned"], "on", meta["local_day"], meta["timezone"], "last feed stop", meta.get("latest_data") or "unknown")
        print(meta["notice"])
        if meta["skipped_count"]:
            print("Skipped", meta["skipped_count"], "guide records or fields")
            for record in meta["skipped_records"]:
                print(record)
        for channel in meta["channels_with_gaps"]:
            print("Incomplete day", channel["channel"], channel["name"])
        for row in data["results"]:
            extra = [row[key] for key in DETAILS if key in row]
            if row.get("previously_shown"):
                extra.append("Previously shown")
            print(row["start"], row["stop"], row["channel"], row["name"], row["title"], *extra, sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
