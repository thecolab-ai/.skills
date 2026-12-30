#!/usr/bin/env python3
"""Find NZSO performance times for personal non-commercial use."""
import unicodedata
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
import nztime

URL = "https://www.nzso.co.nz/events"
OWNER = "New Zealand Symphony Orchestra"


def fetch_text(url):
    raw, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={"www.nzso.co.nz"}, timeout=15, max_bytes=2000000)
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


def field(pattern, card):
    match, = re.findall(pattern, card)
    text = " ".join(html.unescape(match).split())
    if not text or "\ufffd" in text:
        raise ValueError("Unreadable performance field")
    return text


def performance(card):
    slug = field(r'href="/events/([a-z0-9-]+)" class="performance-list-card-image-wrapper', card)
    title = field(r'<h3 [^>]*data-sort-name=""[^>]*>([^<]*)</h3>', card)
    kind = field(r'<p [^>]*data-filter-event-type=""[^>]*>([^<]*)</p>', card)
    place = field(r'</p><p data-text-trim="" class="body1-1">([^<]+)</p>', card)
    label = field(r'card-header"><p [^>]+>([^<]+)</p>', card)
    schedule = field(r'data-sort-schedule="">([^<]+)</div>', card)
    local = datetime.strptime(schedule, "%Y-%m-%d %I:%M %p").replace(tzinfo=nztime.NZ)
    date_text, clock = label.rsplit(", ", 1)
    if date_text != f"{local:%a}, {local.day} {local:%b}":
        raise ValueError("Calendar label conflicts with performance date")
    shown = datetime.strptime(clock, "%I:%M%p")
    start = local.replace(hour=shown.hour, minute=shown.minute)
    note = "Displayed time differs from sort time. Verify on programme page." if start != local else None
    badges = re.findall(r'<div class="event_status"><p[^>]*>([^<]+)</p>', card)
    composers = re.findall(r'data-filter-composers=""[^>]*>([^<]*)</div>', card)
    composer_label = html.unescape(composers[0]).strip() if composers else ""
    row = dict(title=title, location=place, event_type=kind, starts_nz=start.isoformat(), time_note=note,
               composers=composer_label or None,
               listing_label=html.unescape(badges[0]) if badges else None, url=URL + "/" + slug)
    if (len(composers) != card.count("data-filter-composers=") or len(composers) > 1
            or "\ufffd" in composer_label):
        row.update(composers=None, composer_unreadable=True)
    return row


def parse(markup, skipped=None):
    if re.search(r"<(?:title|h1)\b[^>]*>[^<]*\b(?:maintenance|unavailable|access denied|unable to load)\b",
                 markup, re.I):
        raise ValueError("Source unavailable")
    published = field(r"<!-- Last Published: ([^<]+?) \(", markup)
    stamp = datetime.strptime(published, "%a %b %d %Y %H:%M:%S GMT%z")
    markup = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", markup, flags=re.I | re.S)
    if "</html>" not in markup or 'class="w-pagination-next' in markup or re.search(
            r"""\brel\s*=\s*['"]?next\b|[?&]page=""", markup, re.I):
        raise ValueError("Incomplete or paginated NZSO page")
    _, tail = markup.split('id="performance-schedule-list"')
    listing, _ = tail.split('id="performance-schedule-grid"')
    parts = listing.split('class="performance-list-item ')[1:]
    if not parts:
        # Even populated pages include a hidden "No events found" message.
        if (re.search(r'<div id="performance-schedule-list">\s*</div>\s*'
                      r'<div id="performance-schedule-grid">\s*</div>', markup)
                and not re.search(r"performance-(?:list|grid)-item|data-sort-schedule=|/events/|"
                                  r"unavailable|unable to load|maintenance", markup, re.I)):
            return [], stamp
        raise ValueError("No verifiable NZSO performance cards")
    if listing.count('<div class="performance-list-card">') > len(parts) or listing.count("data-sort-schedule=") > len(parts):
        raise ValueError("Missing or incomplete list cards")
    rows = []
    for index, card in enumerate(parts, 1):
        try:
            if card.count('<div class="performance-list-card">') != 1:
                raise ValueError("Missing card")
            rows.append(performance(card))
        except ValueError:
            title = re.search(r"<h3[^>]*>([^<]+)", card)
            if skipped is not None:
                skipped.append(html.unescape(title[1]) if title else f"performance #{index}")
    if not rows:
        raise ValueError("No verifiable performances")
    if len({(r["url"], r["starts_nz"]) for r in rows}) != len(rows):
        raise ValueError("Duplicate performance")
    return sorted(rows, key=lambda r: r["starts_nz"]), stamp


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--city", help="Exact English or Māori city label")
    parser.add_argument("--query", help="Part of a programme title, event type or composer label")
    parser.add_argument("--month", help="NZ year and month YYYY-MM")
    parser.add_argument("--json", action="store_true")
    retry = None
    skipped = []
    try:
        args = parser.parse_args(argv)
        city, term = (fold((x or "").strip()) for x in (args.city, args.query))
        if (args.city is not None and not city or args.query is not None and not term
                or not any((city, term, args.month))):
            raise Invalid("Supply a city, query or month and omit empty filters")
        if args.month is not None and not re.fullmatch(r"[1-9]\d{3}-(?:0[1-9]|1[012])", args.month):
            raise Invalid("Use YYYY-MM")
        rows, stamp = parse(fetch_text(URL), skipped)
        now = nztime.now()
        if stamp > now:
            raise ValueError("Future page timestamp")
        candidates = [r for r in rows if (not city or city == fold(r["location"])
                      or any(city == fold(part) for part in re.split(r"\s+[-–—]\s+", r["location"])))
                      and r["starts_nz"].startswith(args.month or "")]
        unreadable = any(r.get("composer_unreadable") for r in candidates)
        matches = [r for r in candidates if any(term in fold(r[key]) for key in ("title", "event_type", "composers"))]
        if not matches and (skipped or unreadable):
            raise ValueError("Incomplete schedule. Cannot establish a match")
        if rows and not matches:
            raise Invalid("No matching performance on the NZSO list")
        meta = provenance(URL, OWNER, licence="Personal non-commercial use only", latest_data=stamp.isoformat())
        meta.update(total=len(rows) + len(skipped), returned=len(matches), paging_complete=True, as_of_nz=now.date().isoformat(),
                    warning="NZSO list view only. May include past dates and outdated ticket labels. "
                            "Check the programme link for changes, venues and availability.")
        if skipped:
            meta.update(skipped=skipped, skipped_count=len(skipped))
        if unreadable:
            meta["warning"] += " Some composer labels are unreadable. Composer matches may be incomplete."
        if not rows:
            meta["warning"] += " No performances listed. Programme availability unknown."
        elif all(r["starts_nz"][:10] < now.date().isoformat() for r in matches):
            meta["warning"] += " All returned performances are in the past."
        return result_envelope(matches, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = str(exc), exc.retry_after
    except (ValueError, KeyError, TypeError) as exc:
        code, message = 6, f"Cannot verify NZSO listings: {exc}"
    meta = provenance(URL, OWNER)
    if skipped:
        meta.update(skipped=skipped, skipped_count=len(skipped))
    return error_envelope(code, message, meta, retry_after=retry)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    meta = data["meta"]
    if meta.get("skipped") and "--json" not in argv:
        print(f"Skipped {meta['skipped_count']} performances:", ", ".join(meta["skipped"]), file=sys.stderr)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, URL, "retrieved", meta["retrieved_at"])
        print("Page published {latest_data} | {returned} of {total} | NZ date {as_of_nz}".format(**meta))
        print(meta["licence"], meta["warning"])
        for r in data["results"]:
            print(r["starts_nz"], r["location"], r["title"], r["event_type"], r["composers"] or "",
                  r["listing_label"] or "", r["time_note"] or "", r["url"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
