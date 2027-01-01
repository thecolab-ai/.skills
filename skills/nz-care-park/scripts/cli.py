#!/usr/bin/env python3
"""Read Care Park NZ's finder or one location's published parking tables."""
import argparse
from collections import Counter
import html
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "Care Park New Zealand"
INDEX = "https://www.carepark.co.nz/find-a-care-park/"
COLUMNS = ["Hours", "Drive-up", "Online"]
NOTICE = ("Rate effective dates and current availability unknown. Keep all conditions, including any "
          "event or permit limits. Blank and dash prices are unknown. On-site signs govern parking.")


class InputError(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, **options)
    if not final or final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Unexpected redirect to a different resource")
    return body.decode("utf-8")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def text(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def single(pattern, source):
    item, = re.findall(pattern, source, re.S)
    return item


def fetch(url):
    page = fetch_text(url, allowed_hosts={"www.carepark.co.nz"}, timeout=14, max_bytes=1_000_000)
    require("</html>" in page.lower(), "Truncated page")
    canonical = re.findall(r'<link rel="canonical" href="([^"]+)"', page)
    require({link.removesuffix("/") for link in canonical} == {url.removesuffix("/")}, "Unexpected location")
    edited, = set(re.findall(r'"dateModified":"([^"]+)"', page))
    instant = datetime.fromisoformat(edited.replace("Z", "+00:00"))
    require(instant.tzinfo and instant <= datetime.now(timezone.utc) + timedelta(minutes=5), "Invalid page edit")
    clean = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.S | re.I)
    require(not re.search(r"""rel\s*=\s*['"]?next\b|[?&]page=""", clean, re.I), "Unexpected pagination")
    return clean, edited


def locations(page, skipped):
    count = int(single(r'<span class="cspml_the_count_map\d+">(\d+)</span>\s*Result\(s\)', page))
    anchor = r'<a href="' + re.escape(INDEX) + r'([^"]*)"[^>]*title="[^"]*"[^>]*>(.*?)</a>'
    matches = list(re.finditer(anchor, page, re.S))
    address = r'<span class="find_care_park_listing_item-address">(.*?)</span>'
    require(len(matches) == count >= len(re.findall(address, page, re.S)), "Incomplete location list")
    require(count > 0, "No verifiable location list")
    slugs = Counter(m[1] for m in matches)
    parks = {}
    for i, match in enumerate(matches):
        path, name = match.groups()
        slug = path.removesuffix("/")
        end = matches[i+1].start() if i+1 < count else len(page)
        places = re.findall(address, page[match.end():end], re.S)
        place = text(places[0]) if len(places) == 1 else None
        if not re.fullmatch("[a-z0-9-]+/", path) or slugs[path] > 1 or not text(name) or not place:
            skipped.append(dict(position=i+1, name=text(name) or f"Park {i+1}", reason="Invalid or duplicate location"))
            continue
        parks[slug] = dict(park=slug, name=text(name), address=place, url=INDEX + slug + "/")
    require(parks, f"No verified parks. Skipped {len(skipped)}: {skipped}")
    return parks


DELETED = r"<(?:del|s|strike)\b|line-through"


def bands(table, title, skipped):
    labels = [text(x) for x in re.findall(r"<th\b[^>]*>(.*?)</th>", table, re.S)]
    require(labels == COLUMNS, "Rate headings changed")
    # Keep opening tags because an entire row can be struck through.
    rows = re.findall(r"<tr\b[^>]*>.*?</tr>", table, re.S)
    require(len(rows) == len(re.findall(r"<tr\b", table)) > 1 and "<th " in rows[0], "Incomplete rate rows")
    require(not re.search(DELETED, rows[0], re.I), "Deleted rate heading")
    require(len(re.findall(r"<td\b", table)) == sum(len(re.findall(r"<td\b", r)) for r in rows[1:]),
            "Rate cells outside data rows")
    result = []
    for pos, row in enumerate(rows[1:], 1):
        cells = re.findall(r'<td data-label="([^"]+)"[^>]*>(.*?)</td>', row, re.S)
        duration = text(cells[0][1]) if cells and cells[0][0] == "Hours" else ""
        if (len(re.findall(r"<td\b", row)) != 3 or [k for k, _ in cells] != COLUMNS
                or not duration or not any(text(v) for _, v in cells[1:]) or re.search(DELETED, row, re.I)):
            skipped.append(dict(section=title, position=pos, name=duration or f"Band {pos}",
                                reason="Ambiguous or missing rate cells"))
            continue
        drive, online = (text(v) for _, v in cells[1:])
        result.append(dict(band=duration, drive_up=drive or None, online=online or None))
    return result


def rates(page, skipped):
    name = text(single(r"<h1>(.*?)</h1>", page))
    address = text(single(r'<p class="cp-stitch-hero-address">(.*?)</p>', page)).lstrip("⌖ ")
    opening = single(r'<div class="parking-details">(.*?)</div>', page)
    hours = text(opening)
    schedule = []
    for pos, row in enumerate(re.findall(r"<tr\b[^>]*>(.*?)</tr>", opening, re.S), 1):
        cells = [text(cell) for cell in re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)]
        if len(cells) != 2 or not all(cells):
            skipped.append(dict(position=pos, name=cells[0] if cells else f"Day {pos}", reason="Unclear day hours"))
            continue
        schedule.append(dict(day=cells[0], hours=cells[1]))
    more = text(single(r'<div class="cp-stitch-info-content">(.*?)</section>', page))
    require(name and address and hours.startswith("Opening Hours:") and more, "Missing parking details")
    panel = single(r'id="parking_rates">(.*?)<div class="cp-stitch-side-stack">', page)
    cards = re.split(r'<div class="card cp-stitch-rate-card[^"]*">', panel)
    require(not text(cards[0]) and len(cards)-1 == panel.count("<h2"), "Incomplete rate sections")
    require(len(cards) > 1, "Missing rate sections")
    require(panel.count("<table") == page.count("cp-stitch-rates-table"), "Unexpected price table")
    sections = []
    for pos, card in enumerate(cards[1:], 1):
        titles = re.findall(r'<span class="cp-stitch-rate-title">(.*?)</span>', card, re.S)
        title = text(titles[0]) if len(titles) == 1 else ""
        if not title or card.count('<div class="card-body cp-stitch-rate-body">') != 1:
            heading = re.search(r"<h2\b[^>]*>(.*?)</h2>", card, re.S)
            label = text(heading[1]) if heading else None
            skipped.append(dict(position=pos, name=label or f"Section {pos}", reason="Missing title or rate body"))
            continue
        body = single(r'<div class="card-body cp-stitch-rate-body">(.*)', card)
        tables = re.findall(r"<table\b.*?</table>", body, re.S)
        require(len(tables) == card.count("<table") <= 1, "Unexpected table structure")
        note = text(body.replace(tables[0], "") if tables else body)
        outside_rows = re.sub(r"<tr\b[^>]*>.*?</tr>", "", card, flags=re.S)
        if not (note or tables) or re.search(DELETED, outside_rows, re.I):
            skipped.append(dict(position=pos, name=title, reason="Missing or deleted terms"))
            continue
        entries = bands(tables[0], title, skipped) if tables else []
        if tables and not entries:
            continue
        sections.append(dict(title=title, conditions=note or None, bands=entries))
    priced = any(s["bands"] or "$" in (s["conditions"] or "") for s in sections)
    monthly_enquiries = all(
        s["title"] == "Monthly Parking" and re.search(r"\bcontact\b", s["conditions"] or "", re.I)
        for s in sections
    )
    require(sections and (priced or monthly_enquiries),
            f"No verified rates or monthly enquiries. Skipped {len(skipped)}: {skipped}")
    return dict(name=name, address=address, opening_text=hours, weekly_hours=schedule,
                more_information=more), sections, len(cards)-1


def read(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("park", nargs="?", help="park slug from the finder (omit to list)")
    group.add_argument("--search", help="Filter the finder by name or address")
    parser.add_argument("--json", action="store_true")
    url = INDEX
    try:
        args = parser.parse_args(argv)
        term = plain(args.search)
        if args.search is not None and not term:
            raise InputError("Enter a park name or address")
        if args.park is not None and not re.fullmatch("[a-z0-9-]+", args.park):
            raise InputError("Use the exact park slug from the directory")
        finder, date = fetch(INDEX)
        skipped = []
        parks = locations(finder, skipped)
        total = len(parks) + len(skipped)
        details = {}
        if args.park:
            if args.park not in parks:
                require(not skipped, f"Unverified park. Skipped {len(skipped)}: {skipped}")
                raise InputError("Unknown Care Park slug. Omit it for the directory.")
            url = parks[args.park]["url"]
            page, date = fetch(url)
            details, rows, total = rates(page, skipped)
            details.update(park=args.park, currency="NZD", time_zone="Pacific/Auckland",
                           rate_effective_date=None, notice=NOTICE)
        else:
            rows = [r for r in parks.values() if not term or term in plain(r["name"]) or term in plain(r["address"])]
            if not rows:
                require(not skipped, f"Unverified search. Skipped {len(skipped)}: {skipped}")
                raise InputError("No matching name or address in the finder")
        meta = provenance(url, OWNER, latest_data=date, licence="All rights reserved")
        meta.update(**details, date_basis="Web page edit only. Listing and price ages unknown.",
                    total=total, returned=len(rows), paging_complete=True, search=args.search,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)
        return result_envelope(rows, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, OverflowError) as exc:
        return error_envelope(6, f"Cannot verify Care Park listings or rates: {exc}", provenance(url, OWNER))


def show(data):
    m = data["meta"]
    print(f"© {OWNER} | {m['source_url']} | retrieved {m['retrieved_at']}")
    print("{returned} of {total} | page edited {latest_data} | {date_basis}".format(**m))
    if m["partial"]:
        print("Skipped", m["skipped_count"], m["skipped"])
    if "park" not in m:
        for location in data["results"]:
            print("{park} | {name} | {address}".format(**location))
        return
    print("{name} | {address} | {opening_text} | NZD | Pacific/Auckland".format(**m))
    print(m["notice"])
    print(m["more_information"])
    for row in data["results"]:
        print(row["title"], row["conditions"] or "")
        for band in row["bands"]:
            print(f"  {band['band']} | Drive-up {band['drive_up'] or 'unknown'} | Online {band['online'] or 'unknown'}")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = read(argv)
    code = data.get("error", {}).get("code", 0)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif code:
        print(data["error"]["message"], file=sys.stderr)
    else:
        show(data)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
