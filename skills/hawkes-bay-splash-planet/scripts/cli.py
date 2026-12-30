#!/usr/bin/env python3
"""Read Splash Planet's summer timetable or usual summer ride rules in Hastings."""
import argparse
from datetime import datetime, timedelta
from html import unescape
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ

HOST = "www.splashplanet.co.nz"
BASE = "https://" + HOST
URLS = {"hours": BASE + "/hours", "rules": BASE + "/plan-your-day/ride-restrictions"}
LICENCE = "Splash Planet and respective providers retain copyright. See page footer."
DASH = r"[-\u2010-\u2015\u2212]"
DATE_RANGE = re.compile(r"(\w+) (\d{1,2})(?: (\w+))?\s*" + DASH + r"\s*(\w+) (\d{1,2}) (\w+)")
TIME = r"(?:1[0-2]|[1-9])(?:[.:][0-5]\d)?[ap]m"
TIME_RANGE = re.compile(rf"\b{TIME}\s*{DASH}\s*{TIME}\b", re.I)


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sections(page, title):
    require(f"<title>{title} | Splash Planet</title>" in page and "</html>" in page
            and not re.search(r'pagination|rel\s*=\s*["\']?next\b|[?&]page=|load more', page, re.I),
            "Wrong or incomplete Splash Planet page")
    (body,) = re.findall(r"<!-- ElementalArea \| Start -->(.*?)<!-- ElementalArea \| End -->", page, re.S)
    require(body.count("content-element__content") == 1 and
            not re.search(r"<(?:script|table|del|strike|s|iframe)\b|line-through", body, re.I),
            "Changed or ambiguous content area")

    def lines(fragment):
        fragment = re.sub(r"<(?:br\b[^>]*|/p)>", "\n", fragment, flags=re.I)
        text = unescape(re.sub(r"<[^>]*>", " ", fragment))
        return [" ".join(line.split()) for line in text.splitlines() if line.strip()]

    parts = re.split(r"<h3\b[^>]*>(.*?)</h3>", body, flags=re.I | re.S)
    return lines(parts[0]), [(" ".join(lines(h)), lines(p)) for h, p in zip(parts[1::2], parts[2::2])]


def verified(rows, skipped, meta):
    require(rows, "No verifiable records")
    if skipped:
        meta.update(partial=True, skipped_count=len(skipped), skipped=skipped)
        meta["note"] += f" Incomplete. Skipped {len(skipped)}: " + ", ".join(skipped)
    return rows


def hours(page, today, meta):
    intro, blocks = sections(page, "Hours")
    (heading, lines), = blocks
    require(not intro and "SUMMER SEASON" in heading and "SPLASH PLANET" in heading, "Unknown season")
    require(lines, "Missing summer timetable")
    # The year appears in the final February notice. Use it to validate the
    # weekday labels across New Year, leaving the publisher's date text intact.
    (year,) = set(re.findall(r"\b20\d\d\b", " ".join(lines)))

    def day(weekday, number, month):
        parsed = datetime.strptime(f"{number} {month} {year}", "%d %B %Y").date()
        if parsed.month >= 7:
            parsed = parsed.replace(year=parsed.year - 1)
        require(parsed.strftime("%A") == weekday, "Weekday conflicts with season year")
        return parsed

    rows = []
    end = None
    for line in lines:
        match = DATE_RANGE.fullmatch(line)
        if match:
            first, d1, m1, last, d2, m2 = match.groups()
            start = day(first, d1, m1 or m2)
            require(end is None or start == end + timedelta(days=1), "Gap or overlap in timetable")
            end = day(last, d2, m2)
            require(start <= end, "Reversed timetable dates")
            rows.append({"period": line, "start_date": start.isoformat(), "end_date": end.isoformat(),
                         "notices": []})
        else:
            require(rows and not re.match(r"[A-Za-z]+day \d+\b", line),
                    "Missing or changed date heading")
            rows[-1]["notices"].append(line)
    require(rows and "November" in rows[0]["period"] and end.month == 2 and
            year in " ".join(rows[-1]["notices"]),
            "Incomplete summer schedule")
    require(today <= end <= today + timedelta(days=366), "Expired or implausible summer schedule")
    meta.update(latest_data=f"{rows[-1]['period']} {year}",
                note="Published summer periods only. Check every exception. Live opening and capacity unknown.")
    valid, skipped = [], []
    for row in rows:
        if row["notices"] and TIME_RANGE.search(row["notices"][0]):
            valid.append(row)
        else:
            skipped.append(row["period"])
    return verified(valid, skipped, meta)


def rules(page, meta):
    intro, blocks = sections(page, "Ride Restrictions")
    require("usual summer operations" in " ".join(intro), "Unrecognised scope for ride rules")
    heights, weights, bands, supervision, ratios, closing = blocks
    for (heading, lines), prefix in zip(blocks, ("Height Restrictions", "Weight Restrictions",
            "SPECTATOR Access Wristbands", "Supervision Rules", "Ratio", "Rides and slides close")):
        require(heading.startswith(prefix) and lines, "Missing or changed restriction section")
    require("slide" in " ".join(bands[1]).lower()
            and "caregiver" in " ".join(supervision[1]).lower()
            and "adult" in " ".join(ratios[1]).lower()
            and re.search(rf"\b{TIME}\b", closing[0], re.I)
            and "Queue management" in closing[1][0], "Incomplete ride rules")
    skipped = []
    for heading, lines in (heights, weights):
        valid = []
        for index, line in enumerate(lines, 1):
            if heading == heights[0]:
                expected = "cm+" in line or "Children aged" in line or "Height charts" in line
            else:
                units = len(re.findall(r"kg\b", line, re.I))
                expected = units == line.lower().count("kg") and units >= (2 if "double dipper" in line.lower() else 1)
            if expected and all(re.search(r"(?:^|\s)[1-9]\d*$", line[:unit.start()])
                                for unit in re.finditer(r"cm\+|kg\b", line, re.I)):
                valid.append(line)
            else:
                label = re.split(r"\d|cm\+|kg\b", line, maxsplit=1)[0].strip()
                skipped.append(f"{heading} #{index} {label}")
        lines[:] = valid
    require(any("cm+" in line for line in heights[1]) or weights[1], "Unrecognised ride limits")
    meta.update(note="Undated usual summer rules only. Current restrictions and ride availability unknown.")
    rows = [{"section": heading, "notices": lines} for heading, lines in blocks[:-1] if lines]
    # The remaining paragraphs are promotional links. Keep the queue notice with the closing time.
    queue = closing[1][0].split(" We recommend", 1)[0]
    rows.append({"section": closing[0], "notices": [queue]})
    return verified(rows, skipped, meta)


def lookup(argv, today=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("command", choices=URLS)
    parser.add_argument("--json", action="store_true")
    url = URLS["hours"]

    def source():
        return provenance(url, "Splash Planet", licence=LICENCE)

    try:
        args = parser.parse_args(argv)
        url = URLS[args.command]
        body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=10, max_bytes=300_000)
        require(final == url, "Unexpected Splash Planet redirect")
        page = body.decode("utf-8")
        meta = source()
        rows = (hours(page, today or datetime.now(NZ).date(), meta) if args.command == "hours"
                else rules(page, meta))
        meta.update(total=len(rows), paging_complete=True, time_zone="Pacific/Auckland")
        return result_envelope(rows, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), source())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"network error: {exc}", source(), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify Splash Planet data: {exc}", source())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print("{publisher} | {source_url} | retrieved {retrieved_at}".format(**meta))
        print("{total} sections | {time_zone} | {note}".format(**meta))
        for row in data["results"]:
            if "period" in row:
                print("{period} ({start_date} to {end_date})".format(**row))
            else:
                print(row["section"])
            for line in row["notices"]:
                print("  " + line)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
