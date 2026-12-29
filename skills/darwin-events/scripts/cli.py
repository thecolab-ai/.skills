#!/usr/bin/env python3
"""Find dated public City of Darwin event listings over one to seven days."""
import html
import unicodedata
import argparse
from datetime import date, datetime, timedelta, timezone
from html import unescape
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qsl, urlencode, urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://www.darwin.nt.gov.au"
PAGE = ROOT + "/community/things-to-do/whats-on"
ZONE = timezone(timedelta(hours=9, minutes=30), "ACST")
NOTE = ("Council listings starting in this window only. Times unknown when the card shows a different "
        "session date. Check each link for changes, exceptions and cancellations.")
ROW = '<div class="theme-template-views-row views-row">'
DAY = '<div class="views-field views-field-field-date-smart-value">'
SIZE = 20
MAX_PAGES = 10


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


def clean(value):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", value)).split())


def card(block, occurrence):
    title = re.search(r'<h3>\s*<a href="(/explore/whats-on/[\w%-]+)"[^>]*>(.*?)</a>\s*</h3>', block, re.S)
    address = re.search(r'<p class="address"[^>]*>(.*?)</p>', block, re.S)
    stamps = re.findall(r'<time datetime="([^"]+)"', block)
    if not title or not clean(title[2]) or len(stamps) != 2 or not address or not clean(address[1]):
        raise ValueError("Missing or changed Darwin listing fields")
    start, end = map(datetime.fromisoformat, stamps)
    if any(t.utcoffset() != ZONE.utcoffset(None) for t in (start, end)) or end < start:
        raise ValueError("Unexpected event time or offset")
    # Allow inline links without reading through to another field's items.
    category_field = re.search(r'<div class="[^"]*\bfield--name-field-event-category\b[^"]*">\s*'
                               r'((?:<div class="field__item">(?:[^<]|<(?!/?div\b))*</div>\s*)+)</div>', block)
    categories = []
    if category_field:
        items = re.findall(r'<div class="field__item">(.*?)</div>', category_field[1], re.S)
        categories = [label for label in map(clean, items) if label]
    preview = re.search(r'<div class="[^"]*\bfield--name-body\b[^"]*">(.*?)</div>', block, re.S)
    # Recurring cards often carry the first session's clock and date in the time tags.
    matches = start.date() == occurrence
    return dict(title=clean(title[2]), address=clean(address[1]), url=ROOT + title[1],
                categories=categories, preview=clean(preview[1]) if preview else None,
                listed_date=occurrence.isoformat(), start=start.isoformat() if matches else None,
                end=end.isoformat() if matches else None)


def params(first, until):
    return {"field_date_smart_value": first.isoformat(), "field_date_smart_end_value": until.isoformat()}


def parse(text, first, until, page):
    text = re.sub(r"<!--.*?-->|<(script|style|template|noscript)\b.*?</\1>", "", text, flags=re.I | re.S)
    forms = re.findall(r'<form\b[^>]*data-drupal-selector="views-exposed-form-events-block-1"[^>]*>'
                       r'(.*?)</form>', text, re.S)
    if (len(forms) != 1 or "</html>" not in text or any(
            re.findall(fr'<input\b[^>]*name="{key}" value="([^"]*)"', forms[0]) != [value]
            for key, value in params(first, until).items())):
        raise ValueError("Incomplete calendar or unconfirmed date filter")
    sections = text.split(ROW)[1:]
    marker = '<p class="no-results">No results for your criteria</p>'
    if marker in text:
        form = text.split('data-drupal-selector="views-exposed-form-events-block-1"', 1)[1]
        panel = form.partition("</form>")[2]
        if (page or sections or not panel.lstrip().startswith(marker) or text.count(marker) != 1
                or DAY in text or "node--type-event " in text
                or re.search(r"""class=['"]pager|rel\s*=\s*['"]?next\b|[?&]page="""
                             r"|unavailable|unable to load|under maintenance", unescape(text), re.I)):
            raise ValueError("Inconsistent empty council listing")
        return [], False
    if not sections or len(sections) != text.count(DAY) or len(sections) != text.count("node--type-event "):
        raise ValueError("Incomplete council listings")
    rows = []
    for section in sections:
        if section.count(DAY) != 1:
            raise ValueError("Missing or repeated occurrence date")
        body, _, tail = section.partition(DAY)
        day = re.match(r'<span class="field-content">([^<]+)</span></div></div>', tail)
        if not day:
            raise ValueError("Missing occurrence date")
        try:
            occurrence = datetime.strptime(day[1], "%d %b %Y").date()
        except ValueError:
            occurrence = None
        if occurrence is not None and not first <= occurrence < until:
            raise ValueError("Council returned a listing outside the requested dates")
        if occurrence is not None:
            try:
                rows.append(card(body, occurrence))
                continue
            except ValueError:
                pass
        # Keep the raw position for pager size, order and split-date checks.
        heading = re.search(r"<h3>(.*?)</h3>", body, re.S)
        rows.append(dict(listed_date=occurrence.isoformat() if occurrence else None,
                         title=clean(heading[1]) if heading else None, url=None,
                         reason="Unverifiable event fields" if occurrence else "Unreadable occurrence date"))
    if len(rows) > SIZE:
        raise ValueError("Unexpected number of event rows")
    pager = re.search(r'<nav class="pager".*?</nav>', text, re.S)
    if page or 'class="pager"' in text:
        if not pager:
            raise ValueError("Missing council pager")
        nav = unescape(pager[0])
        def link(i):
            return "?" + urlencode({**params(first, until), "page": i})
        if f'href="{link(page)}" title="Current page"' not in nav:
            raise ValueError("Unexpected council page")
        more = 'rel="next"' in nav
        if more:
            if len(rows) != SIZE or f'href="{link(page+1)}" title="Go to next page" rel="next"' not in nav:
                raise ValueError("Incomplete page or changed next link")
        elif not page or any(int(i) > page for i in re.findall(r'&page=(\d+)"', nav)):
            raise ValueError("Missing next page link")
    else:
        if re.search(r"""rel\s*=\s*['"]?next\b|[?&]page=""", unescape(text), re.I):
            raise ValueError("Unrecognised council pager")
        if len(rows) == SIZE:
            raise ValueError("Full page without pager. Completeness unknown.")
        more = False
    return rows, more


def fetch_page(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"www.darwin.nt.gov.au"}, timeout=18, max_bytes=2000000,
                                         expect_json=False)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.netloc != expected.netloc
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")
            or sorted(parse_qsl(actual.query, keep_blank_values=True))
            != sorted(parse_qsl(expected.query, keep_blank_values=True))):
        raise ValueError("Unexpected calendar redirect")
    return body.decode("utf-8", "replace")


def window(first, until, urls):
    rows, boundaries = [], set()
    last_date = None
    for page in range(MAX_PAGES):
        if len(urls) >= MAX_PAGES:
            raise ValueError("Too many pages. Narrow the date range.")
        query = params(first, until)
        if page:
            query["page"] = page
        url = PAGE + "?" + urlencode(query)
        urls.append(url)
        text = fetch_page(url)
        batch, more = parse(text, first, until, page)
        dates = [r["listed_date"] for r in batch if r["listed_date"]]
        if dates:
            if last_date == dates[0]:
                boundaries.add(last_date)
            if dates != sorted(dates) or last_date and dates[0] < last_date:
                raise ValueError("Reordered council listings")
            last_date = dates[-1]
        rows.extend(batch)
        if not more:
            return rows, sorted(boundaries)
    raise ValueError("Too many pages. Narrow the date range.")


def listings(first, until):
    urls = []
    rows, boundaries = window(first, until, urls)
    # Drupal can change the order of tied rows between requests, dropping
    # a different event where another is repeated. Re-read just those dates.
    rechecked = boundaries if (until - first).days > 1 else []
    for day in rechecked:
        start = date.fromisoformat(day)
        daily, _ = window(start, start + timedelta(days=1), urls)
        if not daily:
            raise ValueError("A split date disappeared during verification")
        previous = [r for r in rows if r["listed_date"] == day]
        if any(r not in daily for r in previous if r["url"]) and all(r["url"] for r in daily):
            raise ValueError("Inconsistent listings on a split date")
        rows = [r for r in rows if r["listed_date"] != day] + daily
    unique, skipped = {}, []
    for row in sorted(rows, key=lambda r: r["listed_date"] or ""):
        if not row["url"]:
            skipped.append(row)
            continue
        key = row["url"], row["listed_date"], row["start"]
        if key in unique:
            if unique[key] != row:
                raise ValueError("Conflicting copies of a listing")
            skipped.append(dict(row, reason="Repeated listing"))
        else:
            unique[key] = row
    return list(unique.values()), urls, rechecked, skipped


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--date", help="first date YYYY-MM-DD, default today in Darwin")
    parser.add_argument("--days", type=int, choices=range(1, 8), default=1)
    parser.add_argument("--find", help="part of title, venue address or council category")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = plain(args.find) if args.find is not None else ""
        if args.find is not None and not term:
            raise InputError("Supply a non-empty event or venue search")
        today = datetime.now(ZONE).date()
        try:
            first = date.fromisoformat(args.date) if args.date is not None else today
            until = first + timedelta(days=args.days)
        except (ValueError, OverflowError):
            raise InputError("Supply a valid date YYYY-MM-DD")
        if first < today or args.date is not None and args.date != first.isoformat():
            raise InputError("Use today or a future date YYYY-MM-DD in Darwin")
        rows, urls, rechecked, skipped = listings(first, until)
        found = [r for r in rows if term in plain(r["title"]) or term in plain(r["address"])
                 or any(term in plain(label) for label in r["categories"])]
        if not found and skipped:
            raise ValueError("No verified match in partial council results. Some listings could not be confirmed.")
        if rows and not found:
            raise InputError("No event, venue or category matched in this window")
        meta = provenance(urls[0], "City of Darwin")
        meta.update(pages=urls, paging_complete=not skipped, partial=bool(skipped),
                    skipped_count=len(skipped), skipped=skipped, rechecked_dates=rechecked,
                    total_listings=len(rows), returned=len(found),
                    first_date=first.isoformat(), last_date=(until-timedelta(days=1)).isoformat(),
                    time_zone="Australia/Darwin (ACST, UTC+09:30)", source_updated=None, note=NOTE)
        if not rows:
            meta["note"] += " No events listed for these dates. Other events may be on."
        data = result_envelope(found, meta)
    except (nzfetch.FetchError, ValueError) as exc:
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message = f"Council network error: {exc}"
        else:
            code = 2 if isinstance(exc, InputError) else 6
            message = str(exc)
        data = error_envelope(code, message, provenance(PAGE, "City of Darwin"),
                              retry_after=getattr(exc, "retry_after", None))

    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"City of Darwin · {urls[0]} · retrieved {meta['retrieved_at']} · update date unknown")
        print(f"{len(found)} of {len(rows)} listings · {len(urls)} pages checked · ACST · {meta['note']}")
        if rechecked:
            print("Rechecked split dates:", ", ".join(rechecked))
        if skipped:
            print("Partial results. Other events may be missing. Skipped", len(skipped))
            for row in skipped:
                print(row["listed_date"] or "Unknown date", row["title"] or "Unknown title", row["reason"], row["url"] or "")
        for r in found:
            when = f"{r['start']} to {r['end']}" if r["start"] else r["listed_date"] + " (time unknown)"
            print(f"{when} · {r['title']} · {r['address']} · {r['url']}")
            if r["categories"]:
                print("  " + " · ".join(r["categories"]))
            if r["preview"]:
                print("  Council preview · " + r["preview"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
