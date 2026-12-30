#!/usr/bin/env python3
"""Read NSW Government vehicle ferry operating details and crossing restrictions."""
import argparse
import unicodedata
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "www.nsw.gov.au"
URL = f"https://{HOST}/driving-boating-and-transport/plan-your-trip/planning-tools-and-information/vehicle-ferries"
OWNER = "NSW Government"
RIGHTS = "© State of New South Wales. For current information go to www.nsw.gov.au. CC BY 4.0."
NOTE = ("Published schedules only. Live status, queues and vehicle suitability unknown. "
        "Check Live Traffic NSW for disruptions. Preserve exceptions and any unclear times as printed.")
WITHDRAWN = re.compile(r"<(?:s|strike|del)\b|<[^>]*(?:line-through|\shidden\b|display\s*:\s*none"
                       r"|visibility\s*:\s*(?:hidden|collapse))", re.I)
# Minimum paragraph counts preserve separate breaks, directions and vehicle restrictions.
SECTIONS = {"Berowra Waters": (2, 2), "Lawrence": (1, 2), "Lower Portland": (3, 1),
            "Mortlake": (8, 1), "Sackville": (2, 1), "Speewa": (10, 1), "Webbs Creek": (3, 1),
            "Wisemans": (1, 1), "Wymah": (4, 1)}


class InputError(ValueError):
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


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def paragraphs(section, minimum):
    lines = [text(p) for p in re.findall(r"<p>(.*?)</p>", section, re.S)]
    if len(lines) < minimum or not all(lines) or " ".join(lines) != text(section):
        raise ValueError("Missing or unexpected ferry details")
    return lines


def parse(page, today, meta=None):
    if ("</html>" not in page or "\ufffd" in page
            or re.search(r"""\brel\s*=\s*(?:"[^"]*\bnext\b[^"]*"|'[^']*\bnext\b[^']*'|next\b)""", page, re.I)
            or "Ferry operating times and details" not in text(page)):
        raise ValueError("Incomplete or changed ferry page")
    stamp, = re.findall(r'<meta property="article:modified_time" content="([^"]+)"', page)
    if datetime.strptime(stamp, "%Y-%m-%d").date() > today:
        raise ValueError("Future page date")
    cards = re.findall(r'<div class="nsw-accordion__title is-excluded">([^<]+) ferry</div>'
                       r'<div class="nsw-accordion__content"><div class="nsw-wysiwyg-content">'
                       r'(.*?)</div></div>', page, re.S)
    if (len(cards) != len(SECTIONS) or len(cards) != page.count('class="nsw-accordion__title')
            or {name for name, _ in cards} != set(SECTIONS)):
        raise ValueError("Unexpected or missing ferry")
    rows, skipped = [], []
    for name, body in cards:
        try:
            rows.append(parse_card(name, body))
        except ValueError as exc:
            skipped.append(dict(row=name + " ferry", reason=str(exc)))
    if not rows:
        raise ValueError("No verifiable ferry details")
    overview = re.search(r'<div class="nsw-wysiwyg-content nsw-accordion__overview">(.*?)</div>', page, re.S)
    if meta is not None:
        fare = text(overview[1]) if overview and not WITHDRAWN.search(overview[0]) else None
        meta.update(overview=fare, partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)
    return stamp, rows


def parse_card(name, body):
    hours_min, capacity_min = SECTIONS[name]
    details, *extra = re.split(r"<h[23]>Community update</h[23]>", body)
    if WITHDRAWN.search(details):
        raise ValueError(f"Withdrawn details for {name}")
    updates = []
    for part in extra:
        for path, label in re.findall(r'<a href="(/sites/default/files/[^"]+?\.pdf)"[^>]*>(.*?)</a>', part, re.S):
            updates.append(dict(title=text(label), url=f"https://{HOST}{path}"))
    if re.findall("<h3>(.*?)</h3>", details) != ["Operating times", "Trip duration", "Capacity"]:
        raise ValueError(f"Check headings for {name}")
    location, schedule, trip, capacity = re.split("<h3>.*?</h3>", details)
    hours = paragraphs(schedule, hours_min)
    limits = paragraphs(capacity, capacity_min)
    duration = re.fullmatch(r"([1-9]\d*) minutes\.", text(trip))
    if (not duration or not re.search(r"\d+ cars\b", text(capacity))
            or not re.search(r"\d(?:am|pm)|24 hours", text(schedule))):
        raise ValueError(f"Check units or hours for {name}")
    return dict(name=name + " ferry", crossing=paragraphs(location, 1), operating_times=hours,
                trip_minutes=int(duration[1]), capacity_notes=limits, community_updates=updates)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--match", help="part of ferry name or crossing description")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=RIGHTS)
    try:
        args = parser.parse_args(argv)
        term = plain(args.match)
        if args.match is not None and not term:
            raise InputError("Supply a ferry, river or location fragment")
        body, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={HOST}, timeout=15,
                                             max_bytes=1500000, expect_json=False)
        if final != URL:
            raise ValueError("Unexpected ferry directory redirect")
        page = body.decode("utf-8")
        today = datetime.now(ZoneInfo("Australia/Sydney")).date()
        stamp, rows = parse(page, today, meta)
        selected = [r for r in rows if term in plain(r["name"])
                    or term in plain(" ".join(r["crossing"]))]
        # A place in the directions for another ferry can be an exact ferry name.
        selected.sort(key=lambda r: term != plain(r["name"]))
        meta.update(latest_data=stamp, timezone="Australia/Sydney", listed=len(rows) + meta["skipped_count"],
                    returned=len(selected), paging_complete=True, limitation=NOTE)
        if (today - datetime.strptime(stamp, "%Y-%m-%d").date()).days > 366:
            meta["limitation"] += " Ferry page is over a year old."
        if any(term == plain(item["row"]) for item in meta["skipped"]):
            meta["returned"] = 0
            raise ValueError("Cannot verify the named ferry. Other crossings may mention it.")
        if not selected and meta["partial"]:
            raise ValueError("Skipped ferries may match the filter")
        if not selected:
            raise InputError("No matching ferry name or crossing. Omit --match for the full listing.")
        return result_envelope(selected, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Australia/Sydney time zone", meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta,
                              retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Check vehicle ferry listing ({exc})", meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"{meta['returned']}/{meta['listed']} ferries | {meta['timezone']} | {meta['limitation']}")
        if meta["overview"]:
            print(meta["overview"])
        for row in data["results"]:
            print(row["name"], "|", row["trip_minutes"], "minutes")
            print(*row["crossing"], *row["operating_times"], *row["capacity_notes"], sep="\n")
            for update in row["community_updates"]:
                print(update["title"], update["url"])
        print(f"{RIGHTS}\n{URL} | updated {meta['latest_data']} | retrieved {meta['retrieved_at']}")
    if "--json" not in argv and meta.get("partial"):
        print("Skipped", meta["skipped_count"], meta["skipped"], file=sys.stderr)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
