#!/usr/bin/env python3
"""Read Hobart City Council multi-storey car park hours and standard fee tables."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "City of Hobart"
BASE = "https://www.hobartcity.com.au/Services/Parking-and-transport/Parking/Car-parks"
PARKS = {"argyle": "Argyle Street", "central": "Hobart Central", "centrepoint": "Centrepoint"}
DAYS = "Sunday Monday Tuesday Wednesday Thursday Friday Saturday".split()
NEXT_PAGE = re.compile(r"""\srel\s*=\s*(?:["'](?:[^"']*\s)?next(?=[\s"'])|next(?=[\s/>]))""", re.I)
STRUCK = re.compile(r"<(?:del|s|strike)\b|line-through", re.I)
DELETED = re.compile(r"<(del|s|strike|span(?=[^>]*line-through))\b[^>]*>.*?</\1>", re.I | re.S)
LICENCE = "City of Hobart. Personal use only. Direct reproduction requires express written consent."
NOTE = ("No effective date stated. Regular hours only. Holiday hours and current access unknown. "
        "Reduced fee schemes and additional after-hours release charges may apply.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def park_name(value):
    name = plain(value).removesuffix(" car park")
    aliases = {"argyle st": "argyle", "centre point": "centrepoint"}
    aliases.update({plain(title): key for key, title in PARKS.items()})
    return aliases.get(name, name)


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split()).replace(" .", ".")


def single(pattern, section):
    matches = re.findall(pattern, section, re.S)
    if len(matches) != 1:
        raise ValueError("Missing or ambiguous parking details")
    return matches[0]


def rates(page, skipped):
    table = single(r"<table\b[^>]*>(.*?)</table>", page)
    rows = re.findall(r"<tr\b[^>]*>.*?</tr>", table, re.S)
    if len(rows) != 10 or table.count("<tr") != len(rows):
        raise ValueError("Changed fee table")
    headers = [text(x) for x in re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", rows[0], re.S)]
    if headers != ["Time", "Cars", "Motorcycles"] or STRUCK.search(rows[0]):
        raise ValueError("Changed fee table or vehicle columns")
    charges = []
    for index, row in enumerate(rows[1:]):
        cells = [text(x) for x in re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)]
        period = f"{index}-{index + 1} hours" if index < 8 else "8+ hours"
        if not cells or re.sub(r"\s*[-\u2010-\u2015\u2212]\s*", "-", cells[0]).casefold() != period:
            raise ValueError("Unexpected duration")
        if (len(cells) != 3 or STRUCK.search(row)
                or not all(re.fullmatch(r"Free|\$\d+(?:\.\d{2})?", x) for x in cells[1:])):
            skipped.append("Standard fees / " + period)
            continue
        charges.append(dict(duration=period, cars=cells[1], motorcycles=cells[2]))
    if not charges:
        raise ValueError("No verifiable standard fees")
    extras = single(r"</table>(.*?)Find more information in the", page)
    match = re.fullmatch(
        r"Overnight fee: (\$[\d]+(?:\.\d{2})?) Public holidays and Sundays First hour: (Free) "
        r"Hourly rate after first hour: (\$\d+(?:\.\d{2})?) per hour Maximum charge: (\$\d+(?:\.\d{2})?)",
        text(extras))
    if not match or STRUCK.search(extras):
        raise ValueError("Missing overnight or special rates")
    overnight, first, hourly, maximum = match.groups()
    return dict(standard=charges, overnight=overnight,
                sundays_and_public_holidays=dict(first_hour=first, per_hour_after_first=hourly, maximum=maximum))


def facility_details(page):
    """Keep the council's qualifications with the access and charging details."""
    intro = page.split("</h1>", 1)[1].split("<table", 1)[0]
    paragraphs = [text(p) for p in re.findall(r"<p\b[^>]*>(.*?)</p>", intro, re.S)]
    details = {}
    for line in paragraphs:
        if line.startswith("Vehicle entry") or "can be accessed by vehicles from" in line:
            details["vehicle_entry"] = line
        elif line.startswith("Pedestrians can access"):
            details["pedestrian_access"] = line
        elif "skybridge" in line:
            details["skybridge"] = line
        elif line.startswith("There are ") and " accessible parking spaces" in line:
            details["accessible_parking"] = line
        bays = re.search(r"\b(\d{1,3}(?:,\d{3})+|\d+) parking bays\b", line)
        if bays:
            details["parking_bays"] = int(bays[1].replace(",", ""))
    sections = {"Electric vehicle (EV) charging stations": "ev_charging",
                "After hours vehicle release": "after_hours_release"}
    for heading, section in re.findall(r"<h2\b[^>]*>(.*?)</h2>(.*?)(?=<h2\b|$)", page, re.S):
        key = sections.get(text(heading))
        if key:
            notes = [text(p) for p in re.findall(r"<p\b[^>]*>(.*?)</p>", section, re.S)]
            if notes:
                details[key] = " ".join(notes)
    return details


def parse(page, park, skipped):
    title = PARKS[park] + " Car Park"
    # Keep the original table markup for detecting withdrawn prices in rates().
    current = DELETED.sub(" ", page)
    if ('</html>' not in page or NEXT_PAGE.search(page)
            or text(single(r"<h1\b[^>]*>(.*?)</h1>", current)) != title):
        raise ValueError("Wrong or incomplete car park page")
    body = text(current.split("</h1>", 1)[1])
    address = single(r" Location (.+?) View Map ", body)
    height = single(r" Height restriction (\d+(?:\.\d+)?) metres Back to top", body)
    summary = single(r" Summary Hours (.*?) Features ", body)
    holiday = None
    if park == "central":
        condition = "Please note: Hobart Central Car Park is closed on public holidays unless otherwise signed."
        if not summary.endswith(condition):
            raise ValueError("Changed Hobart Central holiday condition")
        summary = summary.removesuffix(condition)
        holiday = "Closed unless signed otherwise"
    parts = re.split(r"\b(" + "|".join(DAYS) + r")\b", summary)
    if parts[0] or parts[1::2] != DAYS:
        raise ValueError("Changed weekly timetable")
    hours = {}
    for day, interval in zip(DAYS, parts[2::2]):
        match = re.fullmatch(r"(\d\d:\d\d [AP]M)\s*[-–—]\s*(\d\d:\d\d [AP]M)", interval.strip())
        if not match and re.search(r"\d\d:\d\d [AP]M.*\d\d:\d\d [AP]M", interval):
            raise ValueError("Unexpected hours qualification")
        try:
            if not match:
                raise ValueError
            start, end = [datetime.strptime(t, "%I:%M %p").strftime("%H:%M") for t in match.groups()]
            if start >= end:
                raise ValueError
        except ValueError:
            skipped.append("Hours / " + day)
            continue
        hours[day] = dict(opens=start, closes=end)
    if not hours:
        raise ValueError("No verifiable hours")
    return dict(name=title, address=address, height_limit_metres=float(height), regular_hours=hours,
                public_holiday_opening=holiday, fees_aud=rates(page, skipped), **facility_details(current))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("park", type=park_name, choices=PARKS, help="Short key or quoted car park name")
    parser.add_argument("--json", action="store_true")
    url = BASE
    retry = None
    try:
        args = parser.parse_args(argv)
        url += "/" + PARKS[args.park].replace(" ", "-") + "-Car-Park"
        body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"www.hobartcity.com.au"}, timeout=12,
                                             max_bytes=700_000, expect_json=False)
        if final != url:
            raise ValueError("Unexpected car park redirect")
        skipped = []
        row = parse(body.decode(), args.park, skipped)
        meta = provenance(url, OWNER, licence=LICENCE)
        meta.update(timezone="Australia/Hobart", currency="AUD", listed=1, returned=1, paging_complete=True,
                    warning=NOTE, partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)
        if skipped:
            meta["warning"] += f" Skipped {len(skipped)} unverified entries: " + ", ".join(skipped)
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = f"Fetch failed: {exc}", exc.retry_after
    except ValueError as exc:
        code, message = 6, f"Unverified car park data: {exc}"
    else:
        if args.json:
            print(json.dumps(result_envelope([row], meta), ensure_ascii=False))
        else:
            print(row["name"], row["address"], f"{row['height_limit_metres']} m", sep=" | ")
            print(meta["warning"], "Times in Australia/Hobart.")
            for key in ("vehicle_entry", "pedestrian_access", "skybridge", "parking_bays",
                        "accessible_parking", "ev_charging", "after_hours_release"):
                if key in row:
                    print(key.replace("_", " ").capitalize().replace("Ev ", "EV "), "|", row[key])
            for day, period in row["regular_hours"].items():
                print(day, period["opens"], "-", period["closes"])
            print("Public holidays:", row["public_holiday_opening"] or "unknown")
            print("Standard (AUD) | Cars | Motorcycles")
            fees = row["fees_aud"]
            for fee in fees["standard"]:
                print(fee["duration"], fee["cars"], fee["motorcycles"], sep=" | ")
            print("Overnight", fees["overnight"])
            special = fees["sundays_and_public_holidays"]
            print("Sunday and public holiday rates if open | first hour", special["first_hour"],
                  "| then", special["per_hour_after_first"], "per hour | maximum", special["maximum"])
            print(url, "retrieved", meta["retrieved_at"])
        return 0
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(url, OWNER), retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
