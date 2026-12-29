#!/usr/bin/env python3
"""Read one NZ day of Hamilton Pools' public lane availability timetable."""
import argparse
from datetime import datetime, timedelta, timezone
import html
import json
from pathlib import Path
from urllib.parse import urlsplit
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ, now
from provenance import error_envelope, provenance, result_envelope

HOST = "hamcc.jonasleisure.co.nz"
BASE = "https://" + HOST + "/ResourceAvailability"
CENTRES = {"waterworld": ("Waterworld", "5"), "gallagher": ("Gallagher Aquatic Centre", "6")}
OWNER = "Hamilton City Council via Jonas Leisure"
NOTE = "Spaces left in the lane timetable. Zero does not establish a closure. Availability can change."


import html, re, unicodedata


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InvalidInput(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def require(condition):
    if not condition:
        raise ValueError("Missing or changed timetable, centre or date columns. Availability unknown.")


def unique(pairs):
    # A repeated key makes that group ambiguous. Keep its siblings usable.
    values = {}
    for key, value in pairs:
        values[key] = value if key not in values else None
    return values


def parse(page, centre, current):
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.I | re.S)
    name, number = CENTRES[centre]
    require(page.count("</html>") == 1 and not re.search(r"""rel\s*=\s*['"]?next\b""", page, re.I))
    selected, = re.findall(r'<a class="list-button list-button--selected".*?</a>', page, re.S)
    require(f'href="/ResourceAvailability/{number}"' in selected
            and f'class="list-button__heading">{name}</span>' in selected)
    (raw, display), = re.findall(r'Data retrieved <time datetime="([^"]+)">([^<]+)</time>', page)
    stamp = datetime.strptime(raw, "%Y-%m-%dT%H:%M:%S.%f").replace(tzinfo=NZ)
    require(stamp.strftime("%A, %d %B %Y %I:%M %p").replace(" 0", " ") == display.replace(" 0", " "))
    age = current.astimezone(timezone.utc) - stamp.astimezone(timezone.utc)
    if age < timedelta(minutes=-2):
        raise ValueError("Timetable timestamp in the future. Availability unknown.")
    require(page.count("<facilities") == 1)
    (items, columns), = re.findall(r'<facilities\s+:items="([^"]+)"\s+:date-strings="([^"]+)">\s*</facilities>', page)
    dates = json.loads(html.unescape(columns))
    require(dates == [(stamp.date() + timedelta(days=i)).isoformat() for i in range(7)])
    pools = json.loads(html.unescape(items), object_pairs_hook=unique)
    require(isinstance(pools, dict) and pools)
    return stamp.isoformat(), dates, pools


def clock(label):
    try:
        time = datetime.strptime(label, "%I:%M %p")
    except ValueError:
        return None
    return time.strftime("%H:%M") if time.strftime("%I:%M %p").lstrip("0") == label else None


def slots(pools, column, requested, at):
    valid = [name for name in pools if name.strip() and name.isprintable() and "\ufffd" not in name]
    chosen = valid
    if requested is not None:
        chosen = [p for p in valid if plain(p) == plain(requested)]
        if not chosen and len(valid) != len(pools):
            raise ValueError("Unreadable pool names could match")
        if not chosen:
            raise InvalidInput("Use one exact pool name from " + ", ".join(valid))
    skipped = [f"unreadable pool {i}" for i, name in enumerate(pools, 1) if name not in valid]
    results = []
    for name in chosen:
        groups = pools[name]
        if not isinstance(groups, dict) or not groups:
            skipped.append(name)
            continue
        readings = {}
        for part in sorted({"Morning", "Afternoon", "Evening"} - groups.keys()):
            skipped.append(f"{name} / missing {part}")
        for part, times in groups.items():
            if not isinstance(times, dict) or not part.isprintable() or not part.strip() or "\ufffd" in part:
                skipped.append(f"{name} / {part!r}")
                continue
            if not times:
                skipped.append(f"{name} / {part}")
            for label, counts in times.items():
                time = clock(label)
                if time is None:
                    skipped.append(f"{name} / {part} / {label!r}")
                    continue
                # A short row could have lost any column, shifting all later days.
                value = counts[column] if isinstance(counts, list) and len(counts) == 7 else None
                if time in readings or type(value) is not int or value < 0:
                    readings[time] = None
                else:
                    readings[time] = value
        for time, count in sorted(readings.items()):
            if count is None:
                skipped.append(f"{name} / {time}")
            elif not at or at == time:
                results.append(dict(pool=name, time=time, spaces_left=count))
    if not results and not at:
        raise ValueError("No verifiable timetable for the selected pool or time")
    if not results and skipped:
        raise ValueError("No verifiable slots. Unreadable " + ", ".join(skipped))
    return results, skipped


def fetch_page(url):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={HOST}, timeout=15, max_bytes=500000, expect_json=False)
    requested, landed = urlsplit(url), urlsplit(final)
    if (landed.scheme != "https" or landed.netloc.lower() != requested.netloc.lower()
            or landed.path.rstrip("/") != requested.path.rstrip("/") or requested.query != landed.query):
        raise ValueError("Redirect changed the requested page or filters")
    return body.decode("utf-8", "replace")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("centre", choices=CENTRES, type=str.casefold)
    parser.add_argument("--date", default="today", help="today, tomorrow or YYYY-MM-DD (NZ)")
    parser.add_argument("--pool", help="exact pool name within the centre")
    parser.add_argument("--time", help="one local timetable start, HH:MM in 24-hour time")
    parser.add_argument("--json", action="store_true")
    url = BASE
    try:
        args = parser.parse_args(argv)
        centre, number = CENTRES[args.centre]
        url += "/" + number
        if args.time is not None and not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", args.time):
            raise InvalidInput("Use HH:MM in 24-hour time.")
        if args.date not in ("today", "tomorrow") and not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", args.date):
            raise InvalidInput("Use today, tomorrow or YYYY-MM-DD.")
        page = fetch_page(url)
        current = now()
        stamp, dates, pools = parse(page, args.centre, current)
        today = current.date()
        date = {"today": today.isoformat(), "tomorrow": (today + timedelta(days=1)).isoformat()}.get(args.date, args.date)
        if date not in dates:
            raise InvalidInput(f"Date must be in the published week {dates[0]} to {dates[-1]}.")
        rows, skipped = slots(pools, dates.index(date), args.pool, args.time)
        meta = provenance(url, OWNER, latest_data=stamp,
                          licence="© Hamilton City Council and Jonas Leisure. Personal, informational, non-commercial use.")
        meta.update(centre=centre, date=date, timezone="Pacific/Auckland", dates=dates, time=args.time,
                    pool=args.pool, returned=len(rows), skipped=skipped, skipped_count=len(skipped),
                    total=len(rows) + len(skipped), partial=bool(skipped), paging_complete=True, note=NOTE, no_match=not rows)
        published = datetime.fromisoformat(stamp)
        if published.date() != today or current - published > timedelta(minutes=30):
            meta["note"] = "Stale timetable. Current availability unknown. " + NOTE
        if not rows:
            meta["note"] += " None listed. Lane availability unknown."
        return result_envelope(rows, meta)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, RecursionError) as exc:
        return error_envelope(6, f"Cannot verify lane availability. {exc}", provenance(url, OWNER))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        m = data["meta"]
        print(m["centre"], m["date"], m["timezone"], "as of", m["latest_data"])
        print(m["returned"], "slots returned.", m["note"])
        if m["no_match"]:
            print("No matching time listed.")
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        for row in data["results"]:
            print(row["pool"], row["time"], row["spaces_left"], "spaces left")
        print(m["licence"], m["source_url"], "retrieved", m["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
