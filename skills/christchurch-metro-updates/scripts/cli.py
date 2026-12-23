#!/usr/bin/env python3
"""Read the detours and service changes posted by Metro Christchurch."""
import argparse
import json
import re
import sys
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from xml.etree.ElementTree import TreeBuilder

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ

URL = "https://www.metroinfo.co.nz/timetables/updates/"
PUBLISHER = "Metro Christchurch (Environment Canterbury)"
LICENCE = "Metro website: personal, informational and non-commercial use only without written permission"


class InvalidInput(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


class Board(HTMLParser):
    """Keep the main element only. A truncated group cannot be treated as complete."""
    def __init__(self):
        super().__init__()
        self.tree = TreeBuilder()
        self.stack = []
        self.root = None

    def handle_starttag(self, tag, attrs):
        if not self.stack and tag != "main":
            return
        if tag == "main" and (self.stack or self.root is not None):
            raise ValueError("Unexpected second Metro board")
        if tag in ("p", "br", "li"):
            self.tree.data(" ")
        self.tree.start(tag, dict(attrs))
        if tag in ("br", "img", "input", "hr", "source", "wbr"):
            self.tree.end(tag)
        else:
            self.stack.append(tag)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)

    def handle_data(self, data):
        if self.stack:
            self.tree.data(data)

    def handle_endtag(self, tag):
        if not self.stack:
            return
        if self.stack.pop() != tag:
            raise ValueError("Unexpected Metro board markup")
        self.tree.end(tag)
        if tag == "main":
            self.root = self.tree.close()


def text(node):
    return " ".join("".join(node.itertext()).split())


def elements(node, cls):
    return [e for e in node.iter() if cls in e.get("class", "").split()]


def one(items, field):
    if len(items) != 1:
        raise ValueError(f"Expected one Metro {field}")
    return items[0]


def link(anchor):
    href = anchor.get("href", "").strip()
    url = urljoin(URL, href)
    parts = urlsplit(url)
    if not href or parts.scheme != "https" or not parts.hostname or parts.username is not None:
        raise ValueError("Unexpected notice link")
    return url


def parse_notice(row, today):
    title_block = one(elements(row, "route-update-info-title"), "notice heading")
    title = text(one(elements(title_block, "m0"), "title"))
    kind = one(list(title_block.iter("img")), "notice type").get("alt")
    body = one(elements(row, "route-update-content"), "notice body")
    detail = text(body)
    timetable = one([link(a) for a in row.iter("a") if "#updates_" in a.get("href", "")], "timetable")
    if not (title and detail and kind in ("Detour", "Service change")
            and timetable.startswith("https://www.metroinfo.co.nz/timetables/")
            and re.search(r"#updates_\d+$", timetable)):
        raise ValueError("Malformed Metro notice")
    dates = [text(e) for e in elements(row, "route-duration")]
    if len(dates) != 2 or not dates[1]:
        raise ValueError("Expected Starts and Ends cells")
    start = datetime.strptime(dates[0], "%d %B %Y").date() if dates[0] else None
    end = None if dates[1] == "Until further notice" else datetime.strptime(dates[1], "%d %B %Y").date()
    if start and end and end < start:
        raise ValueError("Metro end date precedes start date")
    return dict(title=title, kind=kind, starts=start.isoformat() if start else None,
                ends=end.isoformat() if end else dates[1], end_date_passed=bool(end and end < today),
                details=detail, links=list(dict.fromkeys(link(a) for a in body.iter("a"))),
                timetable_url=timetable)


def parse_board(page, today):
    parser = Board()
    parser.feed(page)
    parser.close()
    root = parser.root
    if root is None or root.find(".//a[@rel='next']") is not None or elements(root, "pagination"):
        raise ValueError("Missing, incomplete or paginated Metro board")
    menu = one(root.findall(".//select[@name='quick-select']"), "route selector")
    options = [e.get("value") for e in menu.iter("option") if e.get("value")]
    groups = elements(root, "route-updates")
    if not groups or [g.get("id") for g in groups] != options or len(options) != len(set(options)):
        raise ValueError("Metro route list is missing or disagrees with the notices")
    records = []
    for group in groups:
        code = text(one(elements(group, "route-indicator"), "route code"))
        headings = [text(h) for h in elements(group, "route-update-header-item")]
        rows = elements(group, "row-item")
        if (not code or group.get("id") != "route" + code or not rows or not headings
                or not headings[0] or headings[1:] != ["Starts", "Ends"]):
            raise ValueError("Incomplete route group or unexpected date columns")
        for row in rows:
            records.append(dict(route=code, route_name=headings[0], source_url=URL + "#route" + code,
                                **parse_notice(row, today)))
    if (len(records) != len(elements(root, "route-update-content"))
            or len(records) != len(elements(root, "route-update-info-title"))
            or len(records) != len({r["timetable_url"] for r in records})):
        raise ValueError("Missing or repeated Metro notice")
    return records


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    updates = parser.add_subparsers(required=True).add_parser("updates", allow_abbrev=False)
    updates.add_argument("--route", help="Board code, e.g. 5, Or (Orbiter) or ROL (84 and 85)")
    updates.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.route is not None and not args.route.strip():
        raise InvalidInput("Route must not be blank")
    page = nzfetch.fetch_text(URL, allowed_hosts={"www.metroinfo.co.nz"}, timeout=10, max_bytes=2_000_000)
    rows = parse_board(page, datetime.now(NZ).date())
    codes = list(dict.fromkeys(row["route"] for row in rows))
    matches = rows
    if args.route:
        code = args.route.strip().casefold()
        matches = [r for r in rows if code == r["route"].casefold()
                   or (code == "orbiter" and r["route_name"].startswith("Orbiter "))
                   or (code in ("84", "85") and r["route_name"].startswith("84 and 85 "))]
        if not matches:
            raise InvalidInput("Route absent from this board. Listed codes: " + ", ".join(codes)
                               + ". Absence does not confirm normal service.")
    warnings = ["Posted notices only. Dates are local and may include future changes. Check the text for times."]
    if any(r["starts"] is None for r in matches):
        warnings.append("Some Starts cells are blank. See the notice titles and details.")
    if any(r["end_date_passed"] for r in matches):
        warnings.append("Some posted end dates have passed. Treat these notices as historical.")
    meta = provenance(URL, PUBLISHER, licence=LICENCE)
    meta.update(timezone="Pacific/Auckland", route_codes=codes, board_total=len(rows),
                matched=len(matches), complete=True, warnings=warnings)
    return result_envelope(matches, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        payload = run(argv)
    except (ValueError, nzfetch.FetchError) as exc:
        code = 6
        if isinstance(exc, InvalidInput):
            code = 2
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        payload = error_envelope(code, str(exc), provenance(URL, PUBLISHER, licence=LICENCE),
                                 retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], file=sys.stderr)
    else:
        meta = payload["meta"]
        print(f"{PUBLISHER} | {URL} | retrieved {meta['retrieved_at']}")
        print(f"{meta['matched']} of {meta['board_total']} notices | Pacific/Auckland")
        for warning in meta["warnings"]:
            print(warning)
        for row in payload["results"]:
            print(f"\n{row['route_name']} | {row['kind']} | {row['title']}")
            print(f"Starts {row['starts'] or 'unknown'} | Ends {row['ends']}")
            print(row["details"])
            print(*row["links"], row["timetable_url"], sep="\n")
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
