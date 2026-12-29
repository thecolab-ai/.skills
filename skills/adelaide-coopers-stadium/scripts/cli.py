#!/usr/bin/env python3
"""Read Coopers Stadium's event calendar by date or event title."""
import argparse
from datetime import date, datetime
import html
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import unicodedata
import nzfetch
from source_markup import visible_html

URL = "https://www.coopersstadium.com.au/events/"
OWNER = "Coopers Stadium"
ZONE = "Australia/Adelaide"
NOTICE = ("Venue times are approximate and may change. The listing time covers only the first start. "
          "Use event details for match order. Do not infer it from title order. Past listings may remain.")


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, **options)
    if not final or final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Unexpected redirect to a different resource")
    return body.decode("utf-8")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def one(pattern, text):
    matches = re.findall(pattern, text, re.S)
    if len(matches) != 1:
        raise ValueError("Missing or repeated event field")
    return matches[0]


def clean(value):
    return " ".join(html.unescape(value).split())


def matches(query, title):
    def normalise(value):
        value = re.sub(r"\b(men|women)s\b", r"\1", plain(value))
        return re.sub(r"\b(?:versus|vs)\.?(?= |$)", "v", value)

    term, name = normalise(query), normalise(title)
    # Do not match "Men" inside "Women". A combined title can name both
    # home teams together or put each in a separate pairing.
    if term == "men" or term.startswith("men "):
        term, name = " " + term, " " + name
    # Expand both ends of a combined fixture together. Replacing just the
    # home team could invent a women's match against the men's side.
    pairings = [name]
    if "men & women" in name and "men & women" not in term:
        pairings = [name.replace("men & women", team) for team in ("men", "women")]
        if " v " not in term:
            pairings.append(name)
    for pairing in pairings:
        neutral = re.sub(r"\badelaide united (?:men & women|men|women) v ", "adelaide united v ", pairing)
        if term in pairing or term in neutral:
            return True
    return False


def event(card, zone):
    slug, title = one(r'<h6 class="card-title">\s*<a href="https://www\.coopersstadium\.com\.au/events/([a-z0-9-]+)/">([^<]+)</a>\s*</h6>', card)
    title = clean(title)
    day = clean(one(r'<p class="card-subtitle">([^<]+)</p>', card))
    start = clean(one(r'<div class="card-text">\s*<p>\s*([^<]+?) Coopers Stadium\s*</p>', card))
    local = datetime.strptime(day + " " + start, "%A %d %b %Y %I:%M%p").replace(tzinfo=zone)
    if (not title or "\ufffd" in title or local.strftime("%A") != day.split()[0]
            or local.utcoffset() != local.replace(fold=1).utcoffset()):
        raise ValueError("Invalid title or conflicting time")
    return dict(title=title, slug=slug, first_start=local.isoformat(timespec="minutes"),
                label=day + " – " + start, url=URL + slug + "/")


def schedule(page, row):
    title = clean(one(r'<h1 class="mb-0">([^<]+)</h1>', page))
    canonical = one(r'<link rel="canonical" href="([^"]+)"', page)
    if ("</html>" not in page or canonical.removesuffix("/") != row["url"].removesuffix("/")
            or plain(title) != plain(row["title"])):
        raise ValueError("Event does not match the calendar")
    stamp = datetime.fromisoformat(one(r'<meta property="article:modified_time" content="([^"]+)"', page))
    if stamp.tzinfo is None or stamp > datetime.now(stamp.tzinfo):
        raise ValueError("Invalid page update time")
    block = one(r'<h4 class="wp-block-heading"><strong>When</strong></h4>(.*?)</section>', page)
    paragraphs = re.findall(r"<p\b[^>]*>(.*?)</p>", block, re.S)
    if len(paragraphs) != 3 or "\ufffd" in block:
        raise ValueError("Missing or changed event schedule")
    if clean(re.sub(r"<br\s*/?>", " ", paragraphs[0])) != row["label"] + " Coopers Stadium":
        raise ValueError("Schedule date, time or venue differs from calendar")
    lines = [clean(line) for line in re.split(r"<br\s*/?>", paragraphs[1])]
    note = clean(paragraphs[2])
    if not lines or "approximate" not in note or any("<" in s for s in [note, *lines]):
        raise ValueError("Changed schedule text")
    times = [datetime.strptime(s.split(" – ")[0], "%I:%M%p").time() for s in lines]
    if (times != sorted(times) or any(not re.fullmatch(r"\d{1,2}:\d{2}[ap]m – .+", s, re.I)
                                      or len(re.findall(r"\d+:\d+[ap]m", s, re.I)) != 1 for s in lines)):
        raise ValueError("Inconsistent running times")
    starts = [t for t, line in zip(times, lines) if "first half" in line.casefold()]
    if starts and (starts[0] != datetime.fromisoformat(row["first_start"]).time()
                   or len(starts) != sum("second half" in s.casefold() for s in lines)):
        raise ValueError("Inconsistent running times")
    caution = None
    if "match start" in lines[-1].casefold() and any("second half" in s.casefold() for s in lines):
        caution = "Venue labels a time after the second half as match start. Verify directly."
    # The introduction may explicitly give the playing order even when the
    # later kick-off has no team label. Keep it separate from the times.
    intro = re.search(r'<h3 class="wp-block-heading"><strong>Event Details</strong></h3>'
                      r'((?:\s*<p class="wp-block-paragraph">.*?</p>)+)', page, re.S)
    details = []
    if intro:
        for paragraph in re.findall(r"<p[^>]*>(.*?)</p>", intro[1], re.S):
            value = clean(re.sub("<[^>]+>", "", paragraph))
            if value.casefold().startswith("know before you go"):
                break
            if value:
                details.append(value)
    return dict(event_details=details, running_times=lines, timing_note=note, caution=caution, page_modified=stamp.isoformat())


def parse(page, today, zone):
    page = visible_html(page)
    main = one(r"<main>(.*?)</main>", page)
    if ("</html>" not in page or 'id="post-loop"' not in main or "event-items" not in main
            or re.search(r"""\brel\s*=\s*(?:['"](?:[^'"]*?\s)?)?next\b|class="[^"]*pagination|load[ -]more""", page, re.I)):
        raise ValueError("Incomplete or paginated venue calendar")
    marker = '<div class="card post-card full-width-image is-link">'
    prefix, *cards = main.split('<div class="col-6 col-md-3 d-flex align-items-stretch">')
    if not cards or marker in prefix or any(card.count(marker) > 1 for card in cards):
        raise ValueError("Unverified event card count")
    rows, skipped, seen = [], [], set()
    for pos, card in enumerate(cards, 1):
        try:
            if marker not in card:
                raise ValueError("Unrecognised event card")
            row = event(card, zone)
            key = row["slug"]
            if key in seen:
                raise ValueError("Duplicate event")
            seen.add(key)
            rows.append(row)
        except ValueError as exc:
            title = re.search(r'<h6 class="card-title">(.*?)</h6>', card, re.S)
            text = html.unescape(re.sub("<[^>]+>", "", title[1])).strip() if title else None
            if not text:
                slug = re.search(r'/events/([a-z0-9-]+)/', card)
                text = slug[1] if slug else f"card {pos}"
            skipped.append(dict(position=pos, title=text, reason=str(exc)))
    if not rows:
        raise ValueError("No verifiable remaining dates")
    return rows, skipped


def fetch(url):
    return fetch_text(url, allowed_hosts=["www.coopersstadium.com.au"], timeout=15, max_bytes=1_500_000)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--date", help="Adelaide calendar date YYYY-MM-DD")
    group.add_argument("--find", help="team or title substring")
    group.add_argument("--schedule", help="calendar slug for the venue running times")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER)
    try:
        args = parser.parse_args(argv)
        if args.date is not None:
            try:
                if date.fromisoformat(args.date).isoformat() != args.date:
                    raise ValueError
            except ValueError:
                raise Invalid("Choose a calendar date YYYY-MM-DD")
        if args.find is not None and not plain(args.find):
            raise Invalid("Enter a nonblank search term")
        if args.schedule is not None and not re.fullmatch("[a-z0-9-]+", args.schedule):
            raise Invalid("Choose a schedule slug from the calendar")
        zone = ZoneInfo(ZONE)
        today = datetime.now(zone).date()
        rows, skipped = parse(fetch(URL), today, zone)
        results = [r for r in rows if (not args.date or args.date == r["first_start"][:10])
                   and (not args.find or matches(args.find, r["title"]))
                   and (not args.schedule or args.schedule == r["slug"])]
        meta = provenance(URL, OWNER)
        meta.update(timezone=ZONE, listed=len(rows) + len(skipped), returned=len(results),
                    paging_complete=True, partial=bool(skipped), skipped=skipped, calendar=URL,
                    skipped_count=len(skipped), notice=NOTICE, update_date=None)
        if all(r["first_start"][:10] < today.isoformat() for r in rows):
            meta["notice"] += " Stale calendar. All listed events have passed."
        if not results:
            if skipped:
                raise ValueError("Unreadable cards prevent verification of this search")
            raise Invalid("No matching events among readable listings. Dates beyond this page are unknown.")
        if args.schedule:
            row, = results
            meta["source_url"] = row["url"]
            row.update(schedule(fetch(row["url"]), row))
            meta.update(provenance(row["url"], OWNER, latest_data=row["page_modified"]))
            meta["update_date"] = row["page_modified"]
        return result_envelope(results, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Australia/Adelaide time zone data required", provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"Network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, OverflowError) as exc:
        return error_envelope(6, f"Cannot verify venue listings: {exc}", meta)


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    else:
        if m.get("partial"):
            print("Partial, skipped", m["skipped_count"], *m["skipped"], file=sys.stderr if "error" in data else sys.stdout)
        if "error" in data:
            print(data["error"]["message"], file=sys.stderr)
            return data["error"]["code"]
        print(OWNER, m["source_url"], "retrieved", m["retrieved_at"], "| modified", m["update_date"] or "unknown")
        print(m["returned"], "of", m["listed"], "events | full page read |", ZONE)
        print(m["notice"])
        for row in data["results"]:
            print(row["title"], row["first_start"], row["slug"], row["url"], sep=" | ")
            if "running_times" in row:
                print(*row["event_details"], *row["running_times"], row["timing_note"], sep="\n")
                if row["caution"]:
                    print(row["caution"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
