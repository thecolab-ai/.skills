#!/usr/bin/env python3
"""Search the Q Theatre programme and retrieve one show’s published listings."""
import unicodedata
import argparse
from datetime import date, datetime
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from nztime import NZ
import nzfetch

# The rel attribute can contain several space-separated tokens in any order.
NEXT_REL = r"""\srel\s*=\s*(?:["'](?:[^"'<>]*\s)?)?next(?=[\s"'/>])"""
HOST = "www.qtheatre.co.nz"
URL = "https://" + HOST + "/shows"
OWNER = "Q Theatre"
LICENCE = "© Q Theatre. All rights reserved."
ZONE = "Pacific/Auckland"
WARNING = ("Date ranges are programme labels. Individual performances, availability, cancellations "
           "and final ticket cost require confirmation. BF denotes a booking fee.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def verify(page, url):
    # Drupal sometimes emits an HTTP canonical. Only compare it, never fetch it.
    canonical, = re.findall(r'<link rel="canonical" href="([^"]+)"', page)
    if (canonical not in (url, url.replace("https://", "http://", 1)) or "</html>" not in page
            or re.search(NEXT_REL + r"""|pager__|data-drupal-views-infinite-scroll-pager|[?&]page=\d""", page, re.I)):
        raise ValueError("Unverified page or pagination")


def bounds(label):
    # The venue mixes written date ranges, weekdays and single month-first dates.
    month_first = re.fullmatch(r"([A-Za-z]+) (\d{1,2}) (\d{4})", label)
    if month_first:
        label = f"{month_first[2]} {month_first[1]} {month_first[3]}"
    match = re.fullmatch(r"(?:([A-Za-z]+) )?(?:(\d{1,2})(?: ([A-Za-z]+))?\s*[-–]\s*)?"
                         r"(\d{1,2}) ([A-Za-z]+) (\d{4})", label)
    if not match:
        raise ValueError("Unknown date range")
    weekday, start, month, end, last_month, year = match.groups()

    def day(num, text):
        fmt = "%b" if len(text) == 3 else "%B"
        return datetime.strptime(f"{num} {text} {year}", "%d " + fmt + " %Y").date()

    first = day(start or end, month or last_month)
    last = day(end, last_month)
    if first > last or (weekday and weekday not in (first.strftime("%A"), first.strftime("%a"))):
        raise ValueError("Invalid date range")
    return first, last


def programme(page, today):
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.I | re.S)
    verify(page, URL)
    if "We can't find what you are looking for" in page:
        notice, = re.findall(r'<div class="prose mt-5">\s*<p class="lead">(.*?)</p>\s*</div>', page, re.S)
        if (" ".join(notice.split()) != "Sorry. We can't find what you are looking for. You can "
                '<a href="/shows">reset the filters</a> and try again, or use our '
                '<a href="/search">site-wide search</a>.'
                or re.search(r'infinite-scroll-content-wrapper|node--view-mode-short-teaser|slat__title|'
                             r'unavailable|unable to load|maintenance', page, re.I)):
            raise ValueError("Conflicting programme information")
        return [], [], 0
    listing, = re.findall(r'data-drupal-views-infinite-scroll-content-wrapper[^>]*>\s*<div>\s*<ul\b[^>]*>'
                          r'(.*?)</ul>', page, re.S)
    cards = re.findall(r"<li\b[^>]*>(.*?)</li>", listing, re.S)
    teaser = "node--type-event node--view-mode-short-teaser"
    if (not cards or listing.count("<li") != len(cards) or len(cards) != listing.count("</li>")
            or page.count(teaser) != sum(card.count(teaser) for card in cards)):
        raise ValueError("Incomplete programme")
    rows, skipped, seen = [], [], set()
    for pos, card in enumerate(cards, 1):
        try:
            if card.count(teaser) != 1:
                raise ValueError("Unrecognised card")
            title, = re.findall(r'<h2\s+class="slat__title[^"]*">(.*?)</h2>', card, re.S)
            slug, = re.findall(r'<a href="/shows/([a-z0-9-]+)" class="field-group-link slat__link"', card)
            dates, = re.findall(r'<div\s+class="slat__date[^"]*">(.*?)</div>', card, re.S)
            cats = [clean(c) for c in re.findall(r'<div class="field__item">(.*?)</div>', card, re.S)]
            title, dates = clean(title), clean(dates)
            if (not title or not cats or not all(cats) or slug in seen
                    or "\ufffd" in title + dates + "".join(cats)):
                raise ValueError("Bad card")
            start, end = bounds(dates)
            rows.append(dict(title=title, slug=slug, url=URL + "/" + slug, categories=cats,
                             dates=dates, start_date=start.isoformat(), end_date=end.isoformat(),
                             date_range_passed=end < today))
            seen.add(slug)
        except ValueError:
            heading = re.search(r"<h2\b[^>]*>(.*?)</h2>", card, re.S)
            skipped.append(f"Listing {pos}" + (": " + clean(heading[1]) if heading else ""))
    if not rows:
        raise ValueError("No verifiable listings")
    return rows, skipped, len(cards)


def performance(item, row, today):
    (stamp, label), = re.findall(r'<time datetime="([^"]+)">([^<]+)</time>', item)
    value = datetime.fromisoformat(stamp)
    if (value.tzinfo is None or value.astimezone(NZ).isoformat() != stamp or value.second
            or not row["start_date"] <= value.date().isoformat() <= row["end_date"]):
        raise ValueError("Inconsistent performance date")
    clock = str(value.hour % 12 or 12) + (value.strftime(":%M") if value.minute else "")
    expected = value.strftime(f"%a {value.day} %b, ") + clock + ("pm" if value.hour >= 12 else "am")
    if clean(item) != expected or label != expected:
        raise ValueError("Inconsistent displayed time")
    return dict(local_start=stamp, displayed=label, date_passed=value.date() < today)


def child_listing(section):
    # Stop at the matching div, even if a sibling list shares the same section.
    depth = 1
    for tag in re.finditer(r"</?div\b[^>]*>", section, re.I):
        depth += -1 if tag[0].startswith("</") else 1
        if not depth:
            block = section[:tag.start()]
            if block.count("<ul") == block.count("</ul>") == 1:
                listing = re.search(r"<ul\b[^>]*>.*?</ul>", block, re.S)
                if listing:
                    return listing[0]
            break
    return None


def child_shows(page, parent, programme_rows, skipped):
    """Only link events in the dedicated festival/season list, never recommendations."""
    if "events--child" not in page:
        return None
    sections = re.findall(r'<div class="events--child(?: [^"]*)?">(.*?)</section>', page, re.S)
    listing = child_listing(sections[0]) if len(sections) == 1 else None
    if not listing:
        skipped.append("Unverified child show list")
        return None
    cards = re.findall(r"<li\b[^>]*>.*?</li>", listing, re.S)
    if not cards or len(cards) != listing.count("<li") or len(cards) != listing.count("</li>"):
        skipped.append("Incomplete child show list")
        return None
    index = {r["slug"]: r for r in programme_rows}
    seen = {parent["slug"]}
    shows = []
    for pos, card in enumerate(cards, 1):
        label = f"Child show {pos}"
        try:
            heading, = re.findall(r'<h3 class="slat__title [^"]*">(.*?)</h3>', card, re.S)
            label += ": " + clean(heading)
            if re.match(r'<li\b[^>]*(?:\shidden\b|display\s*:\s*none|aria-hidden="true")', card, re.I):
                raise ValueError("Hidden child show")
            slug, = re.findall(r'<a href="/shows/([a-z0-9-]+)" class="field-group-link slat__link flex-row"', card)
            dates, = re.findall(r'<div\s+class="d-inline-block">(.*?)</div>', card, re.S)
            row = index[slug]
            if slug in seen or clean(heading) != row["title"] or clean(dates) != row["dates"]:
                raise ValueError("Unverified child show")
            shows.append(row)
            seen.add(slug)
        except (ValueError, KeyError):
            skipped.append(label)
    return shows or None


def details(page, row, today, programme_rows=()):
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.I | re.S)
    verify(page, row["url"])
    heading, = re.findall(r'<h1 class="page-header mb-0">(.*?)</h1>', page, re.S)
    if clean(heading) != row["title"]:
        raise ValueError("Show title mismatch")
    skipped = []
    children = child_shows(page, row, programme_rows, skipped)
    if children:
        row["child_shows"] = children
    for field in ("price", "duration"):
        source = re.findall(r'<div class="meta--with-icon meta__' + field + r' [^"]*">(.*?)</div>', page, re.S)
        value = clean(source[0]) if len(source) == 1 else ""
        if ("\ufffd" in value or re.search(r"<(?:div|s|strike|del)\b|line-through", "".join(source), re.I)
                or (field == "price" and value and (not re.search(r"\$[0-9]|free|koha", value, re.I)
                                                        or re.search(r"\$(?![0-9])", value)))):
            value = ""
        if not value and (source or f"meta__{field}" in page):
            skipped.append(field)
        row[field] = value or None
    items = re.findall(r'<div\s+class="meta__date-items">(.*?)</div>', page, re.S)
    wrappers = re.findall(r'<div\s+class="meta__date-wrapper">(.*?)</div>\s*</div>\s*</div>', page, re.S)
    if items and (len(wrappers) != 1 or wrappers[0].count("<time ") != len(items)):
        skipped.append("Unverified performance count")
    times, seen = [], set()
    if not items or len(items) != page.count('class="meta__date-items"'):
        skipped.append("Performance list unavailable")
    else:
        for i, item in enumerate(items, 1):
            try:
                entry = performance(item, row, today)
                if entry["local_start"] in seen:
                    raise ValueError("Duplicate time")
                times.append(entry)
                seen.add(entry["local_start"])
            except ValueError:
                skipped.append(f"Time {i}")
    row.update(listed_slots=len(items), times=times or None)
    return skipped


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != expected.scheme or actual.hostname != expected.hostname
            or actual.port not in (None, 443) or actual.username is not None
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")
            or actual.query != expected.query):
        raise ValueError("Source redirected to a different page or query")
    return body.decode("utf-8", "replace")


def fetch(url):
    return fetch_text(url, allowed_hosts={HOST}, timeout=16, max_bytes=2_000_000)


def lookup(args):
    parser = Parser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--title", help="Part of the show title")
    mode.add_argument("--category", help="Exact programme category")
    mode.add_argument("--show", help="Show slug from the programme, to include details")
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        opts = parser.parse_args(args)
        if any(s is not None and not plain(s) for s in (opts.title, opts.category, opts.show)):
            raise Invalid("Supply a non-empty search")
        term = opts.show.strip().casefold() if opts.show else plain(opts.title or opts.category)
        today = datetime.now(NZ).date()
        rows, skipped, total = programme(fetch(URL), today)
        if opts.category:
            matches = [r for r in rows if term in [plain(cat) for cat in r["categories"]]]
        elif opts.show:
            matches = [r for r in rows if term == r["slug"]]
            if matches:
                url = matches[0]["url"]
                skipped.extend(details(fetch(url), matches[0], today, rows))
        else:
            matches = [r for r in rows if term in plain(r["title"])]
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=max((r["end_date"] for r in rows), default=None))
        meta.update(programme_url=URL, timezone=ZONE, currency="NZD", warning=WARNING,
                    local_date=today.isoformat(), total=total, returned=len(matches),
                    skipped=skipped, skipped_count=len(skipped), partial=bool(skipped), paging_complete=True)
        if not total:
            meta["warning"] = "No shows listed. Performance availability unknown. " + WARNING
        elif not matches:
            return error_envelope(6 if skipped else 2, "No verified match in this programme", meta)
        return result_envelope(matches, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, OWNER, licence=LICENCE), retry_after=exc.retry_after)
    except ValueError:
        code, message = 6, "Cannot verify Q Theatre programme, show or paging"
    return error_envelope(code, message, provenance(url, OWNER, licence=LICENCE))

def main(args):
    data = lookup(args)
    meta = data["meta"]
    if "--json" in args:
        print(json.dumps(data, ensure_ascii=False))
    else:
        print("{publisher} | {source_url} | retrieved {retrieved_at}".format(**meta))
        if meta.get("partial"):
            print(f"Partial. Skipped {meta['skipped_count']}:", ", ".join(meta["skipped"]))
        if "error" in data:
            print(data["error"]["message"], file=sys.stderr)
        else:
            print("{returned} of {total} listings on one page | {timezone} | NZD | today {local_date}".format(**meta))
            print(meta["warning"])
            for row in data["results"]:
                print(row["title"], "|", ", ".join(row["categories"]), "|", row["dates"],
                      "(date range passed)" if row["date_range_passed"] else "")
                print(row["slug"], row["url"])
                if "times" in row:
                    print(row["price"] or "price unknown", "|", row["duration"] or "duration unknown")
                    if not row["times"]:
                        print("Individual times unknown")
                    for item in row["times"] or []:
                        print(item["local_start"], item["displayed"], "(date passed)" if item["date_passed"] else "")
                    for child in row.get("child_shows", []):
                        print("Listed show |", child["title"], "|", child["dates"], "|", child["slug"], child["url"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
