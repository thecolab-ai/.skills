#!/usr/bin/env python3
"""Read published Ruapehu Mountain Transport Tongariro Alpine Crossing shuttle schedules."""
import argparse
from datetime import date, datetime
import xml.etree.ElementTree as ET
import html
import re
import json
from pathlib import Path
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


URL = "https://www.ruapehumountaintransport.co.nz/"
OWNER = "Ruapehu Mountain Transport"
LICENCE = "Copyright Ruapehu Mountain Transport. No open licence identified."
PAGES = ("summer", "timetable")
INDEX = URL + "sitemap.xml"
NOTICE = ("Actual service and season dates unknown. Never combine schedules. "
          "Confirm with Ruapehu Mountain Transport. Sitemap dates show edits only, "
          "not which timetable applies. Fares and conditions come from Summer only.")


def edit_dates(xml, today):
    root = ET.fromstring(xml)
    dates = {}
    for page in PAGES:
        stamp, = [e.findtext("{*}lastmod") for e in root.findall("{*}url")
                  if e.findtext("{*}loc") == URL + page]
        if not stamp or date.fromisoformat(stamp) > today:
            raise ValueError("Missing or future shuttle page date")
        dates[page] = stamp
    return dates


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def one(lines, start):
    prefix = plain(start)
    value, = [line for line in lines if plain(line).startswith(prefix)]
    return value


def clock_key(value):
    # Preserve the published spelling in results, but compare 7am and 7.00am equally.
    return value.replace(".00", "")


def clocks(raw, period, name, skipped):
    values = []
    seen = set()
    for position, value in enumerate(re.split(", | and ", raw), 1):
        if not re.fullmatch(r"\d{1,2}(?:\.\d{2})?" + period, value):
            raise ValueError("Unexpected shuttle time layout")
        if clock_key(value) in seen or not re.fullmatch(r"(?:[1-9]|1[0-2])(?:\.[0-5]\d)?" + period, value):
            skipped.append(f"{name} {period} time {position} ({value})")
            continue
        values.append(value)
        seen.add(clock_key(value))
    if not values:
        raise ValueError("No verifiable shuttle times")
    return values


def schedule(page, name, stamp, skipped):
    page = re.sub(r"<!--.*?-->|<(template|script|style)\b[^>]*>.*?</\1>", "", page, flags=re.I | re.S)
    if (page.count("</html>") != 1 or "\ufffd" in page
            or re.search(r"""\brel\s*=\s*(?:["'][^"'<>]*\bnext\b|next\b)|[?&]page=""", page, re.I)):
        raise ValueError("Incomplete shuttle page")
    main, = re.findall(r"<main\b[^>]*>(.*?)</main>", page, re.S)
    if re.search(r"service unavailable|temporarily unavailable|unable to load|under maintenance", page, re.I):
        raise ValueError("Shuttle page unavailable")
    blocks = re.findall(r"<(p|h[1-4])\b[^>]*>(.*?)</\1>", main, re.S)
    lines = [" ".join(html.unescape(re.sub(r"<[^>]*>", " ", body)).split()) for _, body in blocks]
    lines = [s for s in lines if s]
    one(lines, "Tongariro Alpine Crossing")
    days = one(lines, "Shuttles run ")
    origin = one(lines, "Departs National Park n Ride")
    pickup = one(lines, "Return Departs Ketetahi")
    start = lines.index(origin)
    end = lines.index(pickup)
    outbound, _, extra = lines[start + 1].partition(" Note: ")
    policy = lines[end + 1]
    if ("except for Christmas Day" not in days or "return shuttles" not in policy
            or "booking" not in policy or not lines[end + 3].startswith(("Any transport", "Note for beginner"))):
        raise ValueError("Missing operating or return conditions")
    row = dict(page=name, url=URL + name, page_modified=stamp, service_days=days,
               outward_stop=origin, outward_times=clocks(outbound, "am", name, skipped),
               return_stop=pickup, return_times=clocks(lines[end + 2], "pm", name, skipped), return_note=policy)
    for i, line in enumerate(lines):
        if i not in (start + 1, end + 2) and re.search(r"\b\d{1,2}[.:]\d{2}\s*[ap]m", line, re.I):
            raise ValueError("Unexpected additional time")
    if name == "summer":
        if (lines[start + 2] != lines[end + 3] or end != start + 3
                or "extra cost" not in lines[start + 2] or "Accommodation" not in extra):
            raise ValueError("Changed summer shuttle notes")
        adult, youth = [line for line in lines if "$" in line]
        if not adult.startswith("ADULT $") or not youth.startswith("YOUTH $"):
            raise ValueError("Fare labels changed")
        fares = []
        for line, age in ((adult, r"age \d+\+"), (youth, r"Age \d+\s*[-\u2010-\u2015\u2212]\s*\d+")):
            if re.fullmatch(r"[A-Z]+ \$\d+(?:\.\d\d)? \(" + age + r"\)", line):
                fares.append(line)
            else:
                skipped.append("summer " + line.split()[0] + " fare")
        if not fares:
            raise ValueError("No verifiable fares")
        notes = [one(lines, "Shuttle Transport Services from National Park"), extra, lines[start + 2],
                 one(lines, "You must first book your walk on the DOC website before booking a shuttle."),
                 one(lines, "Bookings Bookings"), one(lines, "Cancellations, refunds and fees"),
                 one(lines, "Children Passengers"), one(lines, "Departure points and times"),
                 one(lines, "Track closure"), one(lines, "Pricing All prices")]
        if not all(token in " ".join(notes) for token in ("Mangatepopo", "Minimum", "accompanied",
                                                          "will not run", "NZ dollars", "GST")):
            raise ValueError("Incomplete summer fare or travel conditions")
        notes.extend(line for line in lines if plain(line).startswith("ticket purchase locations "))
        row.update(fares_nzd=fares, conditions=notes)
    elif end != start + 2 or extra or lines[0] != "Timetable":
        raise ValueError("Unexpected timetable layout")
    return row


def fetch(url):
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"www.ruapehumountaintransport.co.nz"}, timeout=15)
    # The summer page declares the home page as canonical and both publish the same schedule.
    if final not in (url, url + "/") and not (url == URL + "summer" and final == URL):
        raise ValueError("Redirect changed the shuttle page associated with the sitemap date")
    return raw.decode("utf-8")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--json", action="store_true")
    url = INDEX
    try:
        args = parser.parse_args(argv)
        today = datetime.now(NZ).date()
        dates = edit_dates(fetch(url), today)
        rows = []
        skipped = []
        for name in PAGES:
            url = URL + name
            rows.append(schedule(fetch(url), name, dates[name], skipped))
    except InputError as exc:
        code, message, retry = 2, str(exc), None
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = f"network error: {exc}", exc.retry_after
    except (ValueError, IndexError, ET.ParseError) as exc:
        code, message, retry = 6, f"Cannot verify both shuttle pages: {exc}", None
    else:
        conflict = any(
            {clock_key(v) for v in rows[0][key]} != {clock_key(v) for v in rows[1][key]}
            for key in ("outward_times", "return_times")
        ) or any(
            plain(rows[0][key]).rstrip(".") != plain(rows[1][key]).rstrip(".")
            for key in ("service_days", "return_note"))
        warning = ("Published schedules conflict. " if conflict else "") + NOTICE
        if skipped:
            warning += f" Incomplete comparison. Skipped {len(skipped)} records: " + ", ".join(skipped)
        if (today - date.fromisoformat(min(dates.values()))).days > 365:
            warning += " A schedule page is over a year old and may be outdated."
        meta = provenance(URL + "summer", OWNER, licence=LICENCE, latest_data=max(dates.values()))
        meta.update(total=len(rows), returned=len(rows), paging_complete=True, timezone="Pacific/Auckland",
                    skipped_count=len(skipped), skipped_rows=skipped, schedule_conflict=conflict,
                    warning=warning, date_source=INDEX)
        if args.json:
            print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
        else:
            print(f"{OWNER} | {len(rows)} schedules | Pacific/Auckland | Retrieved {meta['retrieved_at']}")
            print(warning)
            for row in rows:
                print(row["url"], "modified", row["page_modified"])
                print(row["service_days"])
                print(row["outward_stop"], *row["outward_times"])
                print(row["return_stop"], *row["return_times"])
                print(row["return_note"])
            print("Summer page only (NZD)", *rows[0]["fares_nzd"], *rows[0]["conditions"], sep="\n")
        return 0
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(url, OWNER, licence=LICENCE), retry_after=retry)))
    else:
        print(f"{url} | {message}", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
