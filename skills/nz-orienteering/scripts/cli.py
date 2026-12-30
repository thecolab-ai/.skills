#!/usr/bin/env python3
"""Find events in the Orienteering NZ calendar."""
import argparse
from collections import Counter
import html
import json
import re
import sys
import unicodedata
from datetime import datetime
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

PAGE = "https://www.orienteering.org.nz/events/"
OWNER = "Orienteering New Zealand"


def fetch_text(url):
    raw, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts=["www.orienteering.org.nz"], timeout=12, max_bytes=1500000)
    if final.split("#", 1)[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirect changed the requested source")
    return raw.decode("utf-8", "replace")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fold(text):
    return plain(text)


def clean(cell):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", cell)).split())


def day(label):
    value = datetime.strptime(label, "%a %d %b %Y").date()
    if label[:3] != value.strftime("%a"):
        raise ValueError("Day of week disagrees with event date")
    return value.isoformat()


def event(cells):
    icons, dates, title, place, club = cells
    types = [clean(t) for t in re.findall(r"""<img [^>]*alt=['"]([^'"]+)['"]""", icons)]
    if not all(types) or len(types) != icons.count("<img") or (not types and clean(icons) != "No Categories"):
        raise ValueError("Changed event types")
    labels = clean(dates).split(" - ")
    start, end = day(labels[0]), day(labels[-1])
    if len(labels) > 2 or end < start:
        raise ValueError("Invalid date range")
    links = set(re.findall(r'<a href="([^"]+)"', title))
    if (len(links) != 1 or not re.fullmatch(re.escape(PAGE) + r"[a-z0-9-]+/", next(iter(links)))
            or not clean(title)):
        raise ValueError("Missing or ambiguous event link or title")
    return dict(name=clean(title), start_date=start, end_date=end, types=types or None,
                location=clean(place) or None, club=clean(club) or None, url=links.pop())


def parse(page, skipped=None):
    if ("</html>" not in page or "\ufffd" in page or '<option value="500">All Results' not in page
            or re.search(r"""\brel\s*=\s*['"]?next\b|em-pagination|page-numbers|[?&]pno=|load more""", page, re.I)):
        raise ValueError("Incomplete page or calendar paging changed")
    table, = re.findall(r'<table [^>]*class="events-table">(.*?)</table>', page, re.S)
    sections = re.fullmatch(r"\s*<thead>(.*?)</thead>\s*<tbody>(.*?)</tbody>\s*", table, re.S)
    if not sections or table.count("<tbody") != 1 or table.count("</tbody>") != 1:
        raise ValueError("Calendar sections missing")
    header, body = sections.groups()
    if clean(header) != "Type Date Event Location Club":
        raise ValueError("Changed calendar headings")
    rows = re.findall(r"<tr>(.*?)</tr>", body, re.S)
    if not 0 < len(rows) < 500 or len(rows) != body.count("<tr") or len(rows) != body.count("</tr>"):
        raise ValueError("Empty, incomplete or capped events table")
    events = []
    seen = set()
    for number, row in enumerate(rows, 1):
        # A row can repeat its own link. Check across rows before skipping bad dates.
        cells = re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)
        title_cell = cells[2] if len(cells) == 5 else row
        links = set(re.findall(r'<a href="(' + re.escape(PAGE) + r'[a-z0-9-]+/)"', title_cell))
        if seen.intersection(links):
            raise ValueError("Duplicate event links")
        seen.update(links)
        try:
            if len(cells) != 5 or row.count("<td") != 5:
                raise ValueError("Incomplete event row")
            events.append(event(cells))
        except ValueError:
            if skipped is None:
                raise
            title = re.search(r"<a\b[^>]*>(.*?)</a>", title_cell, re.S)
            name = clean(title[1]) if title else ""
            skipped.append(name or f"Calendar row {number}")
    if not events:
        raise ValueError("No verifiable event rows")
    return events


def select(args, today):
    for field in ("search", "club", "type"):
        arg = getattr(args, field)
        if arg is not None and not fold(arg.strip()):
            raise Invalid(f"Provide a nonempty --{field} value")
    if args.on is not None:
        try:
            if datetime.strptime(args.on, "%Y-%m-%d").date().isoformat() != args.on or args.on < today:
                raise ValueError
        except ValueError:
            raise Invalid("Use YYYY-MM-DD for today or later (NZ)") from None
    page = fetch_text(PAGE)
    skipped = []
    events = parse(page, skipped)
    event_types = {fold(args.type)}
    if event_types.intersection({"mtbo", "mountain bike"}):
        event_types.add("mtb")
    latest = max(r["end_date"] for r in events)
    if latest < today and not skipped:
        raise Invalid("Calendar contains only past dates. Upcoming events unknown.")
    rows = []
    for r in events:
        if r["end_date"] < today or (args.on and not r["start_date"] <= args.on <= r["end_date"]):
            continue
        if args.club and fold(args.club.strip()) != fold(r["club"] or ""):
            continue
        if args.type and event_types.isdisjoint(fold(t) for t in r["types"] or []):
            continue
        if args.search and not any(fold(args.search.strip()) in fold(r[k] or "") for k in ("name", "location")):
            continue
        rows.append(r)
    if not rows and skipped:
        raise ValueError(f"Matches unknown. Skipped {len(skipped)} listings: {', '.join(skipped)}")
    if not rows:
        raise Invalid("No matching upcoming listings. Check club and type labels on the calendar.")
    meta = provenance(PAGE, OWNER, latest_data=latest)
    meta.update(listed=len(events) + len(skipped), skipped=skipped, skipped_count=len(skipped),
                returned=len(rows), paging_complete=True, partial=True,
                warning="Published listings only. Calendar coverage, update date and cancellations unknown.",
                as_of=today, time_zone="Pacific/Auckland")
    if skipped:
        meta["warning"] += f" Skipped {len(skipped)} listings: {', '.join(skipped)}."
    counts = Counter((r["name"], r["start_date"], r["end_date"], r["location"], r["club"]) for r in rows)
    for (name, start, _, _, _), count in counts.items():
        if count > 1:
            meta["warning"] += f" {name} ({start}) has {count} matching listings with distinct links. Check for duplication."
    return result_envelope(rows, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--on", metavar="YYYY-MM-DD", help="day within event (inclusive)")
    parser.add_argument("--club", help="exact club label, e.g. Otago")
    parser.add_argument("--type", help="event tag, e.g. Rogaine (MTBO or mountain bike matches MTB)")
    parser.add_argument("--search", help="part of event name or location")
    parser.add_argument("--json", action="store_true")
    try:
        result = select(parser.parse_args(argv), datetime.now(NZ).date().isoformat())
    except (ValueError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        result = error_envelope(code, str(exc), provenance(PAGE, OWNER), retry_after=getattr(exc, "retry_after", None))

    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], PAGE, file=sys.stderr)
    else:
        meta = result["meta"]
        print(f"{PAGE} | retrieved {meta['retrieved_at']} | {meta['returned']}/{meta['listed']} listings | NZ dates")
        print(meta["warning"])
        for r in result["results"]:
            dates = r["start_date"] if r["start_date"] == r["end_date"] else f"{r['start_date']} to {r['end_date']}"
            print(dates, r["name"], r["location"] or "location unknown", r["club"] or "club unknown",
                  ", ".join(r["types"] or ["type unknown"]), r["url"], sep=" | ")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
