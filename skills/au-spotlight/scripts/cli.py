#!/usr/bin/env python3
"""Read Australian Spotlight store links and published local trading hours."""
import argparse
import html
import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.spotlightstores.com"
ROOT = "https://" + HOST + "/en-au/"
INDEX = ROOT + "sitemap/store/store-sitemap.xml"
SITEMAP_NAMESPACE = "www.sitemaps.org/schemas/sitemap/0.9"
STATES = {
    "australian-capital-territory": ("ACT", "Australia/Sydney"),
    "new-south-wales": ("NSW", "Australia/Sydney"),
    "northern-territory": ("NT", "Australia/Darwin"),
    "queensland": ("QLD", "Australia/Brisbane"),
    "south-australia": ("SA", "Australia/Adelaide"),
    "tasmania": ("TAS", "Australia/Hobart"),
    "victoria": ("VIC", "Australia/Melbourne"),
    "western-australia": ("WA", "Australia/Perth"),
}
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
INDEX_NOTE = "Sitemap links only. Listings may be stale or non-retail. Verify with hours."
HOURS_NOTE = "Store-local times. Special dates lack years. No schedule update date or open-now determination."


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def arguments(argv):
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    search = sub.add_parser("search", help="Find sitemap links", allow_abbrev=False)
    search.add_argument("name", nargs="?", help="Part of the suburb or branch slug")
    search.add_argument("--state", type=str.upper, choices=sorted(s[0] for s in STATES.values()))
    hours = sub.add_parser("hours", help="Read one branch page", allow_abbrev=False)
    hours.add_argument("store_id", type=str.lower, help="Store ID from search, e.g. s002")
    for cmd in (search, hours):
        cmd.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "hours":
        if not re.fullmatch("s[0-9]+", args.store_id):
            raise InputError("Use the store ID from search")
    elif args.name is not None and not args.name.strip():
        raise InputError("Provide a non-empty branch name")
    return args


def require(condition, message):
    if not condition:
        raise ValueError(message)


def store_links(xml):
    root = ET.fromstring(xml)
    ns, _, tag = root.tag.partition("}")
    require(ns.removeprefix("{http://") == SITEMAP_NAMESPACE and tag == "urlset" and len(root),
            "Expected store sitemap")
    ns += "}"
    links = {}
    for entry in root:
        require(entry.tag == ns + "url" and len(entry.findall(ns + "loc")) == 1, "Changed sitemap entry")
        url = entry.findtext(ns + "loc")
        path = url.removeprefix(ROOT + "store/")
        require(path != url, "Unexpected store link")
        # Numeric IDs include vendors outside the branch directory.
        if re.fullmatch(r"(?:[a-z-]+/)?[a-z0-9-]+/[0-9]+", path):
            continue
        match = re.fullmatch(r"([a-z-]+)/([a-z0-9-]+)/(s[0-9]+)", path)
        require(match and match[1] in STATES, "Unknown store path")
        state, zone = STATES[match[1]]
        store_id = match[3]
        require(store_id not in links, "Duplicate store ID")
        modified = entry.findtext(ns + "lastmod")
        require(modified and date.fromisoformat(modified), "Invalid sitemap date")
        links[store_id] = dict(store_id=store_id, slug=match[2], state=state, timezone=zone,
                               sitemap_lastmod=modified, url=url)
    require(links, "No branch links")
    return links, len(root)


def clean(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def table_rows(table):
    rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    require(len(rows) == table.count("<tr"), "Incomplete hours table")
    for row in rows:
        cells = re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)
        require(len(cells) == 2, "Unexpected hours columns")
        hours = clean(cells[1])
        clock = r"(?:1[0-2]|[1-9]):[0-5]\d[ap]m"
        require(re.fullmatch(rf"Closed|{clock} to {clock}", hours), "Unrecognised trading hours")
        yield cells[0], hours


def parse_hours(page, link):
    require(f'data-storeid="{link["store_id"]}"' in page and "</html>" in page,
            "Missing store ID or truncated page")
    require(re.findall(r'<link rel="canonical" href="([^"]+)"', page) == [link["url"]], "Wrong branch page")
    location = re.search(r'<div class="store-detail-desc[^>]*>.*?<h2[^>]*>(.*?)</h2>.*?<ul[^>]*>(.*?)</ul>',
                         page, re.S)
    require(location, "Missing branch address")
    name, address = map(clean, location.groups())
    require(name and re.search(rf'\b{link["state"]} \d{{4}} Australia$', address), "Missing or inconsistent address")
    services = [clean(s) for s in re.findall(r'class="store-service-link-desc">(.*?)</span>', page, re.S)]
    _, heading, body = page.partition("Standard Opening Hours")
    tables = re.findall(r"<table\b[^>]*>(.*?)</table>", body, re.S)
    require(heading and tables and len(tables) == body.count("<table"), "Missing trading hours")
    standard = [(clean(day), times) for day, times in table_rows(tables[0])]
    require([d for d, _ in standard] == DAYS, "Expected seven weekdays")
    special = []
    for table in tables[1:]:
        for label, times in table_rows(table):
            parts = [clean(s) for s in re.findall(r"<div\b[^>]*>(.*?)</div>", label, re.S)]
            require(len(parts) in (2, 3) and re.fullmatch(r"[A-Za-z]+, [A-Za-z]+ \d{1,2}", parts[1]),
                    "Changed special hours date")
            special.append(dict(date_label=parts[1], occasion=parts[2] if len(parts) == 3 else None, hours=times))
    require(("Special Opening Hours" in body) == bool(special), "Incomplete special hours")
    return dict(link, name=name, address=address, standard_hours=dict(standard), special_hours=special or None,
                listed_services=services or None)


def fetch(url):
    return nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=10, max_bytes=2_000_000)


def render(doc):
    meta = doc["meta"]
    print(f"Spotlight Australia • {meta['retrieved_at']} • {meta['source_url']}")
    print(f"{meta['total']} returned • {meta['note']}")
    for row in doc["results"]:
        print(f"{row['store_id']} {row.get('name', row['slug'])} • {row['state']} • {row['url']}")
        print(f"  Sitemap modified {row['sitemap_lastmod']}")
        if "address" in row:
            print(f"  {row['address']} • {row['timezone']}")
            print("  Services: " + ", ".join(row["listed_services"] or ["unknown"]))
            for day, times in row["standard_hours"].items():
                print(f"  {day} {times}")
            print("  Special hours" if row["special_hours"] else "  Special hours unknown")
            for special in row["special_hours"] or []:
                print(f"  {special['date_label']} {special['occasion'] or ''} • {special['hours']}")


def main(argv):
    url = INDEX
    retry = None

    def metadata():
        return provenance(url, "Spotlight Australia", licence="Personal non-commercial use only")

    try:
        args = arguments(argv)
        links, count = store_links(fetch(INDEX))
        if args.command == "search":
            query = "-".join((args.name or "").lower().split())
            rows = [r for r in links.values() if query in r["slug"] and (not args.state or r["state"] == args.state)]
            if not rows:
                raise InputError("No matching store links")
            info = dict(sitemap_entries=count, candidate_links=len(links), note=INDEX_NOTE,
                        latest_data=max(r["sitemap_lastmod"] for r in rows))
        else:
            if args.store_id not in links:
                raise InputError("Store ID absent from sitemap")
            link = links[args.store_id]
            url = link["url"]
            rows = [parse_hours(fetch(url), link)]
            info = dict(index_url=INDEX, note=HOURS_NOTE, latest_data=None)
        doc = result_envelope(rows, dict(metadata(), **info, total=len(rows), paging_complete=True))
        code = 0
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        retry = exc.retry_after
        if isinstance(exc, nzfetch.Blocked):
            code, message = 4, f"network error: blocked: {exc}"
        elif isinstance(exc, (nzfetch.UnexpectedReply, nzfetch.ResponseTooLarge)):
            code, message = 6, f"Store page unavailable: {exc}"
        else:
            code, message = 5, f"network error: {exc}"
    except (ValueError, ET.ParseError) as exc:
        code, message = 6, f"Unexpected Spotlight response: {exc}"
    if code:
        doc = error_envelope(code, message, metadata(), retry_after=retry)
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif code:
        print(f"Error: {message} ({url})", file=sys.stderr)
    else:
        render(doc)
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
