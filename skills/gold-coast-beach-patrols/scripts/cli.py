#!/usr/bin/env python3
"""Read City of Gold Coast beach patrol schedules and undated tower reports."""
import unicodedata
import argparse
import html
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402
from provenance import error_envelope, provenance, result_envelope

INDEX = "https://www.goldcoast.qld.gov.au/Things-to-do/Gold-Coast-beaches/Beach-locations"
FEED = "https://mobileapp.goldcoast.qld.gov.au/v2/discover?categories=beaches"
PUBLISHER = "© Council of the City of Gold Coast"
LICENCE = "Personal or educational information only. No commercial use. Retain the copyright notice."
CAVEAT = ("No source update times. Freshness unknown. Hours are Gold Coast local (AEST, UTC+10). "
          "Reported tower status cannot confirm current patrols, flags, beach closures or swimming safety. "
          "Read all seasonal and surveillance restrictions. Missing reports are unknown.")
OPTIONS = dict(allowed_hosts={"www.goldcoast.qld.gov.au"}, timeout=12, max_bytes=1_000_000)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def text(value):
    return " ".join(html.unescape(re.sub("<[^>]+>", " ", value)).split())


def beaches(page):
    if "</html>" not in page or any(f"<h3>{part} beaches</h3>" not in page
                                   for part in ("Northern", "Central", "Southern")):
        raise ValueError("incomplete beach directory")
    empty_page.whole_list(page)
    links = re.findall(r'<a href="(' + re.escape(INDEX) + r'/[A-Za-z0-9-]+)">([^<>]+)</a>', page)
    rows = [{"beach": text(name), "url": url} for url, name in links]
    if (not rows or len(rows) != page.count(f'href="{INDEX}/')
            or len(set(r["beach"].casefold() for r in rows)) != len(rows)
            or len(set(r["url"] for r in rows)) != len(rows)):
        raise ValueError("missing, changed or duplicate beach links")
    return rows


def schedule(page):
    section = re.search(r"<h2>Swimming</h2>(.*?)<h2>", page, re.S)
    identifier = re.search(r'<div id="beachID" class="([a-z0-9-]+)"', page)
    if not section or not identifier or "</html>" not in page:
        raise ValueError("incomplete beach page")
    empty_page.whole_list(page)
    body = section[1]
    intro = text(body.split("<h3")[0])
    if "not patrolled" in intro.lower() and "tower" not in body.lower() and not re.search(
            r"\b\d{1,2}(?:[:.]\d\d)?\s*(?:am|pm)\b|\bstation\b", text(body), re.I):
        # The council marks each block of beach details for its app. A menu above them leaves two spans open.
        order, = re.findall(r'<div data-parse="true" data-order="(\d+)">\s*<h2>Swimming</h2>', page)
        sentences = re.split(r"(?<=[.!?])\s+", intro)
        notice = next(part for part in sentences if "not patrolled" in part.lower())
        # Only a plain statement about the whole beach counts, not one about a season or a part of it.
        if (not re.fullmatch(r"(?:Note: )?(?:This beach is|The beach is|The beaches are|These beaches are) not patrolled[.!]", notice)
                or re.search(r"\b(?:lifeguards?|patrol locations?|flags)\b", intro, re.I)):
            raise ValueError("unclear patrol coverage")
        empty_page.check(page, region=f'div[data-order="{order}"]', notice=notice,
                         aside=(notice + " Swimming is not recommended.",),
                         beside=(f'div[data-order="{order}"] > p + p', f'div[data-order="{order}"] > h3 + p'),
                         damage=("<span> not closed before </div> in <div>", "<span> not closed before </div> in <span>"))
        return identifier[1], intro, [], 0
    count = re.search(r"\bhas (one|two|three|four|[0-9]+) (?:patrol locations?|patrolled lifeguard towers?)", intro, re.I)
    if not count:
        raise ValueError("unrecognised patrol coverage")
    expected = int({"one": 1, "two": 2, "three": 3, "four": 4}.get(count[1].lower(), count[1]))
    towers = []
    for block in body.split("<h3")[1:]:
        number = re.match(r'[^>]*>Tower ([0-9]+[a-zA-Z]?)</h3>', block)
        detail = re.search(r"<p><strong>(.*?)</strong>\s*<br\s*/?>(.*?)</p>", block, re.S)
        if not number or not detail or block.count("<p") != 1 or not all(text(c) for c in detail.groups()):
            raise ValueError("missing tower location or schedule")
        status = re.search(r'id="tower-([0-9]+[A-Za-z]?)-status"', block)
        if status and status[1].lstrip("0").lower() != number[1].lower():
            raise ValueError("tower number and report ID disagree")
        towers.append({"tower": number[1], "location": text(detail[1]), "schedule": text(detail[2]),
                       "report_id": status[1] if status else None, "reported_status": None})
    if not expected or not towers or len({t["tower"] for t in towers}) != len(towers):
        raise ValueError("incomplete or duplicate tower listings")
    return identifier[1], intro, towers, expected


def reports(data, identifier, towers):
    if not isinstance(data, list) or not data:
        raise ValueError("missing tower status feed")
    entries = [x for x in data if x["shareId"] == "/app/discover/beaches/" + identifier]
    if not entries:
        return
    if len(entries) != 1:
        raise ValueError("ambiguous beach status")
    statuses = entries[0].get("towerStatus", [])
    if not isinstance(statuses, list):
        raise ValueError("unexpected tower reports")
    by_id = {}
    for entry in statuses:
        key, value = entry["id"], entry["status"]
        if not isinstance(key, str) or key in by_id or not isinstance(value, str) or not value.strip():
            raise ValueError("invalid or duplicate tower status")
        by_id[key] = value.strip()
    if by_id.keys() - {t["report_id"] for t in towers}:
        raise ValueError("tower report does not match listed towers")
    for tower in towers:
        tower["reported_status"] = by_id.get(tower["report_id"])


def lookup(args):
    if args.command == "patrol" and not plain(args.beach):
        raise InputError("provide the listed beach name")
    locations = beaches(nzfetch.fetch_text(INDEX, **OPTIONS, same_page=True))
    if args.command == "beaches":
        meta = provenance(INDEX, PUBLISHER, licence=LICENCE)
        meta.update(returned=len(locations), complete=True, caveat="No update date published. Freshness unknown.")
        return result_envelope(locations, meta)
    matches = [x for x in locations if plain(x["beach"]) == plain(args.beach)]
    if not matches:
        raise InputError("unknown beach, use the beaches command for exact names")
    rows, gaps = [], []
    data = None
    available = 0
    for location in matches:
        identifier, notice, towers, expected = schedule(nzfetch.fetch_text(location["url"], **OPTIONS, same_page=True))
        if any(t["report_id"] for t in towers):
            if data is None:
                data = empty_page.no_error(nzfetch.fetch_json(FEED, allowed_hosts={"mobileapp.goldcoast.qld.gov.au"},
                                          timeout=12, max_bytes=1_000_000, same_page=True))
            reports(data, identifier, towers)
        count = sum(t["reported_status"] is not None for t in towers)
        available += count
        prefix = location["beach"] + ": " if len(matches) > 1 else ""
        if expected != len(towers):
            gaps.append(f"{prefix}Partial schedule. Locations mentioned {expected}, towers listed {len(towers)}.")
        if count != len(towers):
            gaps.append(f"{prefix}Partial status. Reports available for {count} of {len(towers)} listed towers.")
        rows.append({"beach": location["beach"], "notice": notice, "towers": towers,
                     "locations_mentioned": expected, "listed_towers": len(towers)})
    meta = provenance(matches[0]["url"] if len(matches) == 1 else INDEX, PUBLISHER, licence=LICENCE)
    meta.update(caveat=CAVEAT, status_source=FEED if data is not None else None,
                reported=available, returned=len(rows), complete=not gaps, gaps=gaps)
    return result_envelope(rows, meta)


def display(payload):
    meta = payload["meta"]
    print(f"{PUBLISHER} | {meta['source_url']} | retrieved {meta['retrieved_at']}")
    print(LICENCE)
    print(meta["caveat"])
    if "gaps" not in meta:
        print(meta["returned"], "listed beaches")
        for location in payload["results"]:
            print(location["beach"], location["url"])
        return
    for gap in meta["gaps"]:
        print(gap)
    if meta["status_source"]:
        print(meta["status_source"])
    for beach in payload["results"]:
        print(beach["beach"], "|", beach["notice"])
        count = sum(t["reported_status"] is not None for t in beach["towers"])
        print(f"Tower status reports {count} of {beach['listed_towers']}")
        for tower in beach["towers"]:
            print(f"\nTower {tower['tower']} | {tower['location']}")
            print(tower["schedule"])
            print("Undated tower report:", tower["reported_status"] or "unknown")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("beaches").add_argument("--json", action="store_true")
    patrol = commands.add_parser("patrol")
    patrol.add_argument("beach", help="exact name from the beaches command")
    patrol.add_argument("--json", action="store_true")
    machine = "--json" in argv
    retry = None
    try:
        payload = lookup(parser.parse_args(argv))
        if machine:
            print(json.dumps(payload, ensure_ascii=False, allow_nan=False))
        else:
            display(payload)
        return 0
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.Blocked as exc:
        code, message, retry = 4, f"network error: {exc}", getattr(exc, "retry_after", None)
    except nzfetch.FetchError as exc:
        code, message = 5, f"network error: {exc}"
    except (ValueError, KeyError, TypeError) as exc:
        code, message = 6, f"patrol data error: {exc}"
    if machine:
        print(json.dumps(error_envelope(code, message, provenance(INDEX, PUBLISHER), retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
