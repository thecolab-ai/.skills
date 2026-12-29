#!/usr/bin/env python3
"""Read the Hahei Park and Ride timetable and conditions."""
import argparse
from datetime import date, datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
import nztime  # noqa: E402

HOST = "www.cathedralcoveparkandride.co.nz"
SOURCE = f"https://{HOST}/home"
SITEMAP = f"https://{HOST}/sitemap.xml"
OWNER = "Cathedral Cove Park & Ride"
NOTE = ("NZD, Pacific/Auckland. Page edit date only. Scheduled service to the walkway entrance. "
        "Current operation and track access unknown. Wait times are estimates.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch(url):
    raw, _, final = nzfetch.fetch_bytes(url, expect_json=False,
                                      allowed_hosts={HOST}, timeout=15, max_bytes=1500000)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != expected.scheme or actual.hostname != expected.hostname
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")
            or actual.query != expected.query):
        raise ValueError("Redirect changed the requested page or filters")
    return raw.decode("utf-8")


def modified(xml):
    entries = ET.fromstring(xml).findall("{*}url")
    entry, = [e for e in entries if e.findtext("{*}loc") == SOURCE]
    stamp, = entry.findall("{*}lastmod")
    day = date.fromisoformat(stamp.text or "")
    if day > nztime.now().date():
        raise ValueError("Future page edit")
    return day.isoformat()


def parse(page):
    page = re.sub(r"<!--.*?-->|<(script|style|svg)\b.*?</\1>", "", page, flags=re.I | re.S)
    if "</html>" not in page or re.search(r"""rel\s*=\s*['"]?next|next page""", page, re.I):
        raise ValueError("Incomplete or paginated page")
    main, = re.findall(r"<main\b.*?</main>", page, re.S)
    if re.search(r"service unavailable|down for maintenance", main, re.I):
        raise ValueError("Service page unavailable")
    unsafe = re.compile(r"</?(?:del|strike|s|template)\b|\shidden(?=[\s=>])|display\s*:\s*none|"
                        r"visibility\s*:\s*hidden|line-through|�", re.I)
    paragraphs = re.compile(r"<(p|h[1-6])\b[^>]*>(.*?)</\1>", re.S)
    # A hidden container can affect several paragraphs, including shared rules.
    if unsafe.search(html.unescape(paragraphs.sub("", main))):
        raise ValueError("Hidden or unreadable service container")
    lines, damaged = [], set()
    for match in paragraphs.finditer(main):
        line = " ".join(html.unescape(re.sub("<[^>]+>", "", match[2])).split())
        if unsafe.search(html.unescape(match[0])):
            damaged.add(len(lines))
        if line or len(lines) in damaged:
            lines.append(line)
    start = lines.index("CATHEDRAL COVE PARK & RIDE") + 1
    end, = [i + 1 for i, t in enumerate(lines) if "no parking at the top of the hill" in t]
    (ticket, weather, payment, web, machine, cash, fare, frequency, *seasons,
     stop, parking, destination, hill) = lines[start:end]
    if any(start - 1 <= i < start + 8 or end - 4 <= i < end for i in damaged):
        raise ValueError("Hidden or unreadable service information")
    location = unicodedata.normalize("NFC", stop).replace("Hāhei", "Hahei")
    if not ("day of use" in ticket and "driver may not accept" in ticket
            and "weather watch/warning" in weather and "shuttle may not be operating." in weather
            and payment.startswith("How to purchase tickets?")
            and web == "From the link on this website above"
            and "ticket machine" in machine and "driver" in cash
            and re.fullmatch(r"How much are the tickets\? Adults \$\d+(?:\.\d{2})? return, children "
                             r"\(\d+ years and under\) are free\. Tickets are for the return trip\.", fare)
            and frequency.startswith("What is the bus timetable?") and re.search(r"\d+ minutes", frequency)
            and "public holidays" in frequency and "Christmas" in frequency
            and "Hahei Visitor Car Park" in location and "Hahei Beach Road" in location and "bus stop" in stop
            and "free parking" in parking and "lookout" in destination and "walkway" in destination
            and "no parking" in hill and seasons):
        raise ValueError("Changed fare, service or travel conditions")
    details = dict(ticket_rule=ticket, weather=weather.split(" Please call")[0],
                   payment=["Operator website", machine, cash], fare=fare.split("? ", 1)[1],
                   service=frequency.split("? ", 1)[1],
                   pickup=stop.split("? ", 1)[1].replace(", click here for Google Maps", ""),
                   dropoff=destination, hill_parking=hill)
    # This is the walk after the shuttle, not part of the bus timetable.
    walk_lines = [line for i, line in enumerate(lines) if i >= end and i not in damaged]
    estimates = [m[1] for line in walk_lines
                 if (m := re.match(r"^It[’']s a ([1-9]\d* minute walk each way)[,.]", line))]
    mentions = sum(line.casefold().count("walk each way") for line in walk_lines)
    details["walk_estimate"] = estimates[0] if mentions == len(estimates) == 1 else None
    rows, skipped, covered = [], [], set()
    for pos, line in enumerate(seasons, 1):
        try:
            if start + 8 + pos - 1 in damaged:
                raise ValueError
            period, hours = line.split(": ")
            start_date, end_date = [
                datetime.strptime(re.sub(r"(?<=\d)(?:st|nd|rd|th) ", " ", day) + " 2000", "%d %B %Y").timetuple().tm_yday
                for day in period.split(" to ")
            ]
            opens, closes = [datetime.strptime(t, "%I%p") for t in hours.split(" to ")]
            if opens >= closes or start_date == end_date:
                raise ValueError
        except ValueError:
            skipped.append(f"Timetable line {pos}")
            continue
        # A leap year includes every possible calendar day, including 29 February.
        if start_date > end_date:
            end_date += 366
        days = {1 + (d - 1) % 366 for d in range(start_date, end_date + 1)}
        if days & covered:
            raise ValueError("Overlapping shuttle seasons")
        covered.update(days)
        rows.append(dict(period=period, hours=hours))
    if len(covered) != 366 and not skipped:
        raise ValueError("Incomplete year in daily timetable")
    if not rows:
        raise ValueError("No verifiable hours")
    return rows, details, skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--json", action="store_true")
    try:
        parser.parse_args(argv)
        day = modified(fetch(SITEMAP))
        rows, details, skipped = parse(fetch(SOURCE))
        meta = provenance(SOURCE, OWNER, latest_data=day)
        note = NOTE
        if (nztime.now().date() - date.fromisoformat(day)).days > 365:
            note = "Page edit over a year old. " + note
        meta.update(date_source=SITEMAP, note=note, conditions=details, total=len(rows) + len(skipped),
                    returned=len(rows), skipped=skipped, skipped_count=len(skipped),
                    partial=bool(skipped), paging_complete=True)
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(SOURCE, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), provenance(SOURCE, OWNER), retry_after=exc.retry_after)
    except (ValueError, IndexError, ET.ParseError) as exc:
        return error_envelope(6, f"Cannot verify shuttle information. {exc}", provenance(SOURCE, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], SOURCE, m["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, SOURCE, "updated", m["latest_data"], "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "timetable entries on one page.", m["note"])
        if m["partial"]:
            print("Partial.", *m["skipped"])
        for row in data["results"]:
            print(row["period"], row["hours"])
        for label, detail in m["conditions"].items():
            if detail is None:
                continue
            print(label.replace("_", " ").capitalize(), " | ".join(detail) if isinstance(detail, list) else detail)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
