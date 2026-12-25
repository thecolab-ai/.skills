#!/usr/bin/env python3
"""Check Battery World Australia trading hours and branch services."""
import argparse
import html
import json
import re
import sys
from datetime import datetime
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

ROOT = "https://www.batteryworld.com.au/stores/battery-world-"
DAYS = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()
NOTE = ("Store-local time. No update date. Holiday dates lack years and may be stale or incomplete. "
        "Current hours and service availability unknown. Missing listings do not rule out a service.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def require(value, message):
    if not value:
        raise ValueError(message)


def plain(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def one(pattern, text):
    matches = re.findall(pattern, text, re.S)
    require(len(matches) == 1, "Missing or ambiguous product field")
    return matches[0]


def weekly(section, spec):
    structured = {}
    for entry in spec:
        day = entry["dayOfWeek"]
        times = [entry["opens"], entry["closes"]]
        require(day in DAYS and day not in structured and all(
            re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", t) for t in times), "Changed store metadata")
        structured[day] = " to ".join(times)
    require(structured, "No structured hours")
    content = re.sub(r'<p class="holidayhourtext">.*?</p>', "", section, flags=re.S)
    lines = [plain(line) for line in re.split(r"<br\s*/?>|</p>", content) if plain(line)]
    require(lines and lines[0] == "Operating Hours", "Missing operating hours")
    rows = []
    for index, line in enumerate(lines[1:], 1):
        match = re.fullmatch(r"(\w+)(?: to (\w+))? (Closed|[0-9:]+[ap]m to [0-9:]+[ap]m)", line)
        require(match and match[1] in DAYS and (not match[2] or match[2] in DAYS), "Changed regular hours")
        start = DAYS.index(match[1])
        end = DAYS.index(match[2] or match[1])
        require(start == len(rows) and start <= end, "Unordered or missing weekday")
        shown = match[3]
        normal = None if shown == "Closed" else " to ".join(
            datetime.strptime(x, "%I:%M%p").strftime("%H:%M") for x in shown.split(" to "))
        for day in DAYS[start:end+1]:
            other = structured.get(day)
            rows.append(dict(day=day, displayed=shown, structured_24h=other,
                             conflict=other != normal if other is not None else None))
        if len(rows) == 7:
            break
    require(len(rows) == 7, "Incomplete weekly schedule")
    return rows, lines[index+1:]


def holidays(section):
    rows = []
    for line in re.split(r"<br\s*/?>", section):
        if not plain(line):
            continue
        match = re.fullmatch(r"(\w+) (\d{1,2}/\d{1,2})\s*:\s*(.+)", plain(line))
        require(match and match[1] in DAYS, "Unrecognised holiday row")
        datetime.strptime(match[2] + "/2000", "%d/%m/%Y")
        rows.append(dict(day=match[1], day_month=match[2], displayed=match[3]))
    require(rows and len(rows) == len({row["day_month"] for row in rows}), "Missing or duplicate holiday data")
    return rows


def parse(text, url):
    require("</html>" in text and "\ufffd" not in text, "Incomplete branch page")
    empty_page.whole_list(text)
    require('<h1 itemprop="name">' in text, "Unknown branch or missing store heading")
    data = empty_page.no_error(json.loads(one(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', text)))
    page = re.sub(r"<(script|style|svg)\b[^>]*>.*?</\1>", "", text, flags=re.S | re.I)
    title = plain(one(r'<h1 itemprop="name">([^<]+)</h1>', page))
    place = data["address"]
    address = plain(one(r'<section class="store-details-address">.*?<span>(.*?)</span>', page))
    require(title and title == data["name"] and one(r'rel="canonical" href="([^"]+)"', page) == url
            and data["@id"] == url + "#store" and place["addressCountry"] == "AU"
            and address.endswith(place["addressRegion"] + " " + place["postalCode"]), "Wrong branch or address")
    sections = re.findall(r'<section class="store-details-opening-hours">(.*?)</section>', page, re.S)
    require(len(sections) in (1, 2) and len(sections) == page.count('class="store-details-opening-hours"')
            and ("Holiday Trading Hours" in page) == (len(sections) == 2), "Changed trading hour sections")
    rows, extra = weekly(sections[0], data["openingHoursSpecification"])
    special = holidays(sections[1]) if len(sections) == 2 else None
    labels, terms = one(r'<div class="row services-section">(.*?)<div class="conditions col-sm-12">'
                        r'(.*?)</div>', page)
    services = [plain(a).removeprefix("• ").strip() for a in re.findall(r'<a\b[^>]*>(.*?)</a>', labels, re.S)]
    require(services and all(services) and len(services) == labels.count("•") and plain(terms)
            and "Conditions apply" in plain(terms), "Missing service labels or conditions")
    conflicts = [r["day"] for r in rows if r["conflict"]]
    return rows, dict(branch=title, address=address, conflict_days=conflicts, regular_notes=extra,
                      holiday_hours=special, services=services, service_conditions=plain(terms),
                      total_services=len(services), total_days=len(rows), latest_data=None,
                      total_holidays=len(special) if special else None, timezone="store local",
                      paging_complete=True, note=NOTE)


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("branch", help="Branch slug after battery-world- or full branch link")
    parser.add_argument("--json", action="store_true")
    url = ROOT
    retry = None

    def metadata():
        return provenance(url, "Battery World Australia", licence="© Battery World Australia Pty Ltd.")

    try:
        slug = parser.parse_args(argv).branch.removeprefix(ROOT)
        if not re.fullmatch("[a-z0-9][a-z0-9-]{0,95}", slug):
            raise InputError("Supply the Battery World branch slug or link")
        url += slug
        page = nzfetch.fetch_text(url, allowed_hosts={"www.batteryworld.com.au"}, timeout=14, max_bytes=1_000_000, same_page=True)
        rows, info = parse(page, url)
        doc = result_envelope(rows, dict(metadata(), **info))
        code = 0
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        retry = exc.retry_after
        if isinstance(exc, nzfetch.Blocked):
            code, message = 4, f"network error: blocked: {exc}"
        elif exc.status == 404 and not exc.limited:
            code, message = 2, "Branch not found (HTTP 404)"
        elif isinstance(exc, (nzfetch.UnexpectedReply, nzfetch.ResponseTooLarge)):
            code, message = 6, f"Unexpected response: {exc}"
        else:
            code, message = 5, f"network error: {exc}"
    except (ValueError, KeyError, TypeError, RecursionError) as exc:
        code, message = 6, f"Cannot verify Battery World branch: {exc}"
    if code:
        doc = error_envelope(code, message, metadata(), retry_after=retry)
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif code:
        print(f"Error: {message} ({url})", file=sys.stderr)
    else:
        meta = doc["meta"]
        print(f"{url} • {meta['retrieved_at']} • {NOTE}")
        print(meta["branch"], meta["address"])
        for row in rows:
            print(row["day"], row["displayed"], "metadata", row["structured_24h"] or "unlisted",
                  "CONFLICT" if row["conflict"] else "")
        for line in meta["regular_notes"]:
            print(line)
        print("Holiday rows (day/month):", len(meta["holiday_hours"]) if meta["holiday_hours"] else "unknown")
        for row in meta["holiday_hours"] or []:
            print(row["day"], row["day_month"], row["displayed"])
        print(meta["total_services"], "listings:", " | ".join(meta["services"]))
        print(meta["service_conditions"])
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
