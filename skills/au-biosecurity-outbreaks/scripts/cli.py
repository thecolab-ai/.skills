#!/usr/bin/env python3
"""Search the national index of Australian biosecurity response notices."""
import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
SOURCE_URL = "https://www.outbreak.gov.au/current-outbreaks"
PUBLISHER = "Department of Agriculture, Fisheries and Forestry"
LICENCE = "Commonwealth of Australia. CC BY 4.0 unless otherwise stated."
STATES = {"ACT": "Australian Capital Territory", "NSW": "New South Wales",
          "NT": "Northern Territory", "QLD": "Queensland", "SA": "South Australia",
          "TAS": "Tasmania", "VIC": "Victoria", "WA": "Western Australia"}
KINDS = {"Pest", "Disease", "Weed"}
TOPICS = {"Environment", "Marine", "Plant", "Aquatic", "Animal"}
NOTE = ("Dates describe index entries. Current field conditions and local restrictions are unknown. "
        "No listing does not establish absence. Check the linked authority for updates.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def local_date():
    return datetime.now(ZoneInfo("Australia/Sydney")).date()


def tags(group, allowed):
    labels = [(node.text or "").strip() for node in group.findall("./ul/li/span")]
    if (not labels or len(set(labels)) != len(labels) or not set(labels) <= set(allowed)
            or len(labels) != len(group.findall(".//li"))):
        raise ValueError("Missing or unexpected response tag")
    return labels


def read_row(body, today):
    try:
        row = ET.fromstring(body.replace("&nbsp;", " "))
    except ET.ParseError as exc:
        raise ValueError("Malformed response row") from exc
    links = row.findall("./div/h3/a")
    groups = row.findall('.//div[@class="news-tag"]/div')
    times = row.findall("./div/span/strong/time")
    if len(links) != 1 or len(groups) != 3 or len(times) != 1 or "Updated:" not in body:
        raise ValueError("Missing title, tags or date")
    title = " ".join("".join(links[0].itertext()).split())
    path = links[0].get("href", "")
    if not title or not re.fullmatch(r"/current-(?:outbreaks|responses)/[a-z0-9-]+", path):
        raise ValueError("Unexpected response link or title")
    stamp = datetime.fromisoformat(times[0].get("datetime", ""))
    day = datetime.strptime((times[0].text or "").strip(), "%d %B %Y").date()
    if stamp.tzinfo is None or day != stamp.date() or day > today:
        raise ValueError("Conflicting or future response date")
    kinds = tags(groups[1], KINDS)
    if len(kinds) != 1:
        raise ValueError("Unexpected response type")
    return dict(title=title, states=tags(groups[0], STATES.values()), kind=kinds[0],
                topics=tags(groups[2], TOPICS), listed_updated=day.isoformat(),
                over_90_days_old=(today - day).days > 90, url="https://www.outbreak.gov.au" + path)


def parse(page, today):
    marker = "view-id-current_responses "
    content, end, _ = page.partition(marker)[2].partition("</main>")
    counts = re.findall(r"<b>([0-9]+)</b> results? found\.", content)
    if not end or page.count(marker) != 1 or len(counts) != 1:
        raise ValueError("Missing or changed response index")
    if re.search(r'pager__|rel=["\x27]next|[?&]page=\d', content):
        raise ValueError("Unexpected pagination in the response index")
    blocks = re.findall(r'<div class="views-row">.*?<div class="views-field views-field-body">'
                        r'.*?</div></div></div>', content, re.S)
    if not blocks or len(blocks) != int(counts[0]) or len(blocks) != content.count('class="views-row"'):
        raise ValueError("Empty or incomplete response listing")
    rows = [read_row(block, today) for block in blocks]
    if len({r["url"] for r in rows}) != len(rows):
        raise ValueError("Repeated response listing")
    return rows


def lookup(state=None, search=None):
    if search is not None and not search.strip():
        raise InputError("Supply a non-empty search term")
    page = nzfetch.fetch_text(SOURCE_URL, allowed_hosts={"www.outbreak.gov.au"}, timeout=12, max_bytes=500_000)
    rows = parse(page, local_date())
    term = (search or "").strip().casefold()
    results = [r for r in rows if (not state or STATES[state] in r["states"])
               and term in r["title"].casefold()]
    if not results:
        raise InputError("No matching index entry. Local conditions unknown. Omit filters to list all responses.")
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE, latest_data=max(r["listed_updated"] for r in rows))
    meta.update(total_listed=len(rows), returned=len(results), paging_complete=True, note=NOTE)
    return result_envelope(results, meta)


def display(data):
    meta = data["meta"]
    print(f"{PUBLISHER} | {meta['returned']}/{meta['total_listed']} response listings")
    print(f"{SOURCE_URL} | retrieved {meta['retrieved_at']}")
    print(NOTE)
    for row in data["results"]:
        flag = " (over 90 days old)" if row["over_90_days_old"] else ""
        print(f"{row['title']} | {row['kind']} | {', '.join(row['topics'])}")
        print(f"  {', '.join(row['states'])} | listing updated {row['listed_updated']}{flag} | {row['url']}")
    print(LICENCE)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--state", choices=STATES, type=str.upper, help="state or territory abbreviation")
    parser.add_argument("--search", help="case-insensitive substring in the response title")
    parser.add_argument("--json", action="store_true", help="emit JSON")
    try:
        args = parser.parse_args(argv)
        data = lookup(args.state, args.search)
    except (nzfetch.FetchError, ValueError, ZoneInfoNotFoundError) as exc:
        if isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError):
            code = 5
        elif isinstance(exc, ZoneInfoNotFoundError):
            code = 3
        else:
            code = 2 if isinstance(exc, InputError) else 6
        message = f"network error: {exc}" if code in (4, 5) else str(exc)
        if "--json" in argv:
            meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
            print(json.dumps(error_envelope(code, message, meta, retry_after=getattr(exc, "retry_after", None))))
        else:
            print(f"Outbreak: {message}", file=sys.stderr)
        return code
    if args.json:
        print(json.dumps(data, ensure_ascii=False))
    else:
        display(data)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
