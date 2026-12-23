#!/usr/bin/env python3
"""Read the Whakapapa summer report and its printed notices together."""
import argparse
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

REPORT = "https://www.whakapapa.com/report"
PRINT = "https://www.whakapapa.com/print-report"
ZONE = "Pacific/Auckland"
NOTE = ("Summer report at the stated update only. Local year inferred from weekday and retrieval date. "
        "Hours are schedules. Access now, safety and conditions after the update are unknown.")
GROUPS = {
    "lifts-facilties": {"Sky Waka gondola", "Whakapapa Shop"},
    "food-drink": {"Knoll Ridge Chalet"},
    "summer-trails": {"Meads Wall Trail", "Waterfall Descent Trail", "Knoll Loop Trail", "Wild West Trail"},
}


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


class InputError(Exception):
    pass


def clean(fragment):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", fragment)).replace("\u200b", " ").split())


def single(pattern, page):
    found = re.findall(pattern, page, re.S)
    if len(found) != 1:
        raise ValueError("Missing or repeated report field")
    return found[0]


def fetch(url):
    page = nzfetch.fetch_text(url, allowed_hosts={"www.whakapapa.com"}, timeout=15, max_bytes=1_000_000)
    if not page.strip().endswith("</html>") or "\ufffd" in page or re.search(r"""rel=['"]next['"]""", page):
        raise ValueError("Incomplete or paged mountain report")
    return re.sub(r"<!--.*?-->", "", page, flags=re.S)


def update(page, printed, now):
    raw = single(r'Report last updated:\s*([^<>]+)</div>', page).strip()
    match = re.fullmatch(r"(\d{1,2}:\d{2})(am|pm) ([A-Z][a-z]{2}) (\d{1,2})(?:st|nd|rd|th) ([A-Z][a-z]{2})", raw)
    if not match:
        raise ValueError("Unrecognised mountain report time")
    time, period, weekday, number, month = match.groups()
    stamp = clean(single(r"<em>Updated (.*?)</em>", printed))
    if stamp != " ".join([raw.split(" ", 1)[1], time, period.upper()]):
        raise ValueError("Main and printed reports have different updates")
    zone = ZoneInfo(ZONE)
    local = now.astimezone(zone)
    # The report omits the year. Test today and yesterday including the weekday.
    for day in (local.date(), local.date() - timedelta(days=1)):
        if day.strftime("%a %b") == f"{weekday} {month}" and day.day == int(number):
            clock = datetime.strptime(time + period, "%I:%M%p").time()
            stamp = datetime.combine(day, clock, tzinfo=zone)
            if stamp.utcoffset() != stamp.replace(fold=1).utcoffset():
                raise ValueError("Ambiguous daylight saving transition")
            if timedelta(0) <= now - stamp.astimezone(timezone.utc) <= timedelta(hours=24):
                return raw, stamp.isoformat()
    raise ValueError("Report time is over 24 hours old, inconsistent or in the future")


def field(name, fragment):
    return clean(single(r'<div class="' + name + r'_[^"]+">(.*?)</div>', fragment))


def listings(page):
    road, _, label = field("areaTitle", page).partition(": ")
    if road != "Bruce Road" or not label.strip():
        raise ValueError("Missing Bruce Road status")
    rows = [dict(section="Road", name="Bruce Road", label=label.strip(),
                 wheel_requirements=field("wheelRequirements", page) or None,
                 details=field("roadContent", page) or None)]
    sections = re.split(r'<h2 id="([^"]+)"[^>]*>(.*?)</h2>', page, flags=re.S)
    for key, names in GROUPS.items():
        matches = [(title, body) for ident, title, body in zip(sections[1::3], sections[2::3], sections[3::3])
                   if key == ident]
        if len(matches) != 1:
            raise ValueError("Expected summer lifts, facilities and trail sections")
        title, body = matches[0]
        blocks = re.split(r'<div class="item_[^"]+">', body)[1:]
        seen = set()
        for block in blocks:
            name, label = field("name", block), field("status", block)
            if not label or name not in names or name in seen or not clean(title):
                raise ValueError("Unexpected summer listing")
            seen.add(name)
            info = field("subInfo", block) if 'class="subInfo_' in block else None
            if key != "summer-trails" and label.lower() == "open" and not info:
                raise ValueError("Missing facility hours")
            rows.append(dict(section=clean(title), name=name, label=label, details=info or None))
        if seen != names:
            raise ValueError("Incomplete summer listing")
    if any(page.count(f'class="{k}_') != len(rows) - 1 for k in ("name", "status", "item")):
        raise ValueError("Changed listing count")
    return rows


def notices(printed, rows):
    body = single(r">\s*SUMMARY\s*</td>(.*?)<nobr>Top of Gondola</nobr>", printed)
    summary = clean(body)
    if not summary:
        raise ValueError("Missing report summary")
    for title, name in (("BRUCE RD", "Bruce Road"), ("Sky Waka gondola", "Sky Waka gondola")):
        status = clean(single(r">\s*" + title + r"\s*</td>\s*<td[^>]*>(.*?)</td>", printed))
        row = next(r for r in rows if r["name"] == name)
        if row["label"].casefold() != status.casefold():
            raise ValueError(f"{name} status differs between reports")
    road_note = clean(single(r">\s*BRUCE RD\s*</td>.*?</tr>\s*<tr>(.*?)</tr>", printed))
    if road_note:
        rows[0]["printed_note"] = road_note
    return summary


def read(argv):
    meta = provenance(REPORT, "Whakapapa")
    try:
        parser = Parser(description=__doc__, allow_abbrev=False)
        parser.add_argument("--json", action="store_true")
        parser.parse_args(argv)
        page = fetch(REPORT)
        printed = fetch(PRINT)
        raw, stamp = update(page, printed, datetime.now(timezone.utc))
        rows = listings(page)
        meta.update(print_source=PRINT, published_time=raw, latest_data=stamp, time_zone=ZONE,
                    note=NOTE, summary=notices(printed, rows), total=len(rows), paging_complete=True)
        return result_envelope(rows, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing New Zealand time zone data", meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta,
                              retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Whakapapa summer report unavailable: {exc}", meta)


def main(argv):
    result = read(argv)
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], file=sys.stderr)
    else:
        meta = result["meta"]
        print(f"Whakapapa | {REPORT} | {PRINT} | retrieved {meta['retrieved_at']}")
        print(f"{meta['latest_data']} {ZONE} | {meta['total']} listings | {NOTE}")
        print("Published summary |", meta["summary"])
        for row in result["results"]:
            print(" | ".join(f"{key}={value or 'unknown'}" for key, value in row.items()))
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
