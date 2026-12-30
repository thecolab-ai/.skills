#!/usr/bin/env python3
"""Find Triple R events on a Melbourne calendar date."""
import unicodedata
import argparse
from datetime import date, datetime
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qsl, urlsplit
from zoneinfo import ZoneInfo
from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "www.rrr.org.au"
URL = "https://" + HOST + "/events"
OWNER = "Triple R Broadcasters Ltd"
ZONE = "Australia/Melbourne"
NOTE = ("Published cards only. Times assumed Melbourne local. Date ranges may include days without sessions. "
        "No independent total, update time, cancellation or availability check.")


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    # Compare decoded pairs including repeats, allowing reordered or re-encoded parameters.
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.netloc.lower().removesuffix(":443") != expected.netloc
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")
            or sorted(parse_qsl(actual.query, keep_blank_values=True, errors="strict"))
            != sorted(parse_qsl(expected.query, keep_blank_values=True, errors="strict"))):
        raise ValueError("Redirect changed the source or request parameters")
    return body.decode("utf-8", "replace")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class WrongDay(ValueError):
    pass


class NextLinks(HTMLParser):
    def __init__(self, page):
        super().__init__()
        self.urls = []
        self.feed(page)
        self.close()

    def handle_starttag(self, tag, attrs):
        if any(key == "rel" and "next" in (value or "").lower().split() for key, value in attrs):
            self.urls.append(dict(attrs).get("href"))


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    return " ".join(html.unescape(re.sub("<[^>]+>", " ", text)).split())


def fetch(url):
    page = fetch_text(url, allowed_hosts={HOST}, timeout=15, max_bytes=1500000)
    page = re.sub(r"<!--.*?-->|<script\b[^>]*>.*?</script>", "", page, flags=re.I | re.S)
    if "</html>" not in page or "\ufffd" in page:
        raise ValueError("Incomplete Triple R response")
    return page


def single_day_labels(day):
    short = f"{day:%A}, {day.day} {day:%B}"
    return short, f"{short} {day.year}"


def check_date(label, day):
    if " – " not in label:
        if label not in single_day_labels(day):
            if re.fullmatch(r".+, \d{1,2} \w+(?: \d{4})?", label):
                raise WrongDay("Event date disagrees with calendar day")
            raise ValueError("Unreadable event date")
        return day, day
    first, last = label.split(" – ")
    # Short ranges borrow the end month and/or the year of the calendar day.
    if len(last.split()) == 2:
        last += f" {day.year}"
    if len(first.split()) == 1:
        first += " " + " ".join(last.split()[1:])
    if len(first.split()) == 2:
        first += f" {day.year}"
    begin, end = [datetime.strptime(s, "%d %B %Y").date() for s in (first, last)]
    if not begin <= day <= end:
        raise WrongDay("Date outside published range")
    return begin, end


def empty_calendar(page, day):
    echo, = re.findall('<input class="calendar__hidden-input" name="date" type="hidden" value="([^"]+)"', page)
    if echo != day.isoformat():
        raise ValueError("Wrong day returned")
    if "events-index__no-results" not in page:
        return False
    panels = re.findall(r'<div class="events-index__no-results\b[^"]*">(.*?)</div>', page, re.S)
    reset = '<p class="t-center t-medium"><a href="/events">Show all events</a></p>'
    if (len(panels) != 1
            or clean(panels[0].strip().removesuffix(reset)) != "Sorry, there are no events matching these filters."
            or re.search(r"unavailable|unable to load|failed to load|maintenance|\berror\b", page, re.I)
            or any(marker in page for marker in ('card__title', 'card__text', 'class="hide-from-all" data-content=',
                                                  'pagination')) or NextLinks(page).urls):
        raise ValueError("Unverified empty calendar")
    return True


def cards(page, day, number):
    if empty_calendar(page, day):
        if number > 1:
            raise ValueError("Calendar pager advertised a missing page")
        return [], False, []
    parts = page.split('<div class="card__text">')[1:]
    count = len(parts)
    if (not count or page.count('class="card__title"') > count
            or page.count('class="hide-from-all" data-content=') != count):
        raise ValueError("Empty or incomplete calendar. Listings unknown")
    rows, skipped = [], []
    for pos, part in enumerate(parts, 1):
        # A bad heading can still have a usable identifier. Ignore links on the next thumbnail.
        heading = part.split("</h1>", 1)[0].split('class="hide-from-all"', 1)[0]
        identifier = re.search(r'href="/events/([a-z0-9-]+)"', heading)
        try:
            # A conflicting calendar date is fatal even if the link is unusable.
            info, = re.findall(r'<span class="card__meta">(.*?)</span>', part, re.S)
            items = [clean(x) for x in re.findall(r'<div class="d-block">(.*?)</div>', info, re.S)]
            if not items:
                items = [clean(info)]
            check_date(items[0], day)
            category = clean(part.split("<h1")[0])
            (slug, name), = re.findall(
                r'<h1 class="card__title"><a class="card__anchor" href="/events/([a-z0-9-]+)">'
                r'(.*?)</a></h1><span class="card__meta">', part, re.S)
            if not category or not clean(name) or len(items) > 2 or not all(items) or clean(info) != " ".join(items):
                raise ValueError("Unexpected event card")
        except WrongDay:
            raise
        except (ValueError, IndexError):
            skipped.append(identifier[1] if identifier else f"Page {number} card {pos}")
            continue
        rows.append(dict(title=clean(name), slug=slug, calendar=category, date_label=items[0],
                         venue=items[1] if len(items) == 2 else None, event_url=URL + "/" + slug))
    if not rows:
        raise ValueError("No readable cards on calendar page")
    next_links = NextLinks(page).urls
    nav = re.findall(r'<nav class="pagination-nav">(.*?)</nav>', page, re.S)
    if not nav:
        if count > 40 or number > 1 or "pagination" in page or next_links:
            raise ValueError("Missing calendar pager")
        # A full first page without a pager needs a separate check for overflow.
        return rows, None if count == 40 else False, skipped
    pager, = nav
    current, = re.findall(r'pagination__anchor--current" href="([^"]+)"', pager)
    base = f"/events?date={day}&amp;page="
    links = re.findall(r'href="([^"]+)"', pager)
    pages = [int(x.removeprefix(base)) for x in links if x.startswith(base)]
    more = max(pages) > number
    expected = [f"/events?date={day}&page={number+1}"] if more else []
    if (current != base + str(number) or len(links) != len(pages)
            or next_links != expected or NextLinks(pager).urls != expected or (more and count != 40)):
        raise ValueError("Changed calendar pagination")
    return rows, max(pages) if more else False, skipped


def details(page, row, day):
    title, = re.findall(r'<h1 class="event__title">(.*?)</h1>', page, re.S)
    when, = re.findall(r'>When</h2><p class="event__details-copy">(.*?)</p>', page, re.S)
    where = re.findall(r'>Where</h2><div class="event__venue-address-details">'
                       r'<span class="event__details-copy">(.*?)</span>', page, re.S)
    if (clean(title) != row["title"] or len(where) > 1 or page.count('class="event__details"') != 1 + len(where)
            or not clean(when) or (row["venue"] and (not where or row["venue"] not in clean(where[0])))):
        raise ValueError("Event details disagree with calendar")
    label = row["date_label"]
    if " – " in label:
        dates = re.findall(r"\b[0-9]{1,2} [A-Z][a-z]+(?: [0-9]{4})?", clean(when))
        if len(dates) != 2:
            raise ValueError("Cannot verify event date range")
        if check_date(" – ".join(dates), day) != check_date(label, day):
            raise ValueError("Event date range disagrees with calendar")
    elif not clean(when).endswith(single_day_labels(day)):
        raise ValueError("Event day disagrees with calendar")
    row.update(when=clean(when), where=clean(where[0]) if where else None)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("date", help="Melbourne date YYYY-MM-DD")
    parser.add_argument("--title", help="part of event title")
    parser.add_argument("--venue", help="part of venue on the card")
    parser.add_argument("--calendar", help="part of calendar label, e.g. Arts Diary or Gig Guide")
    parser.add_argument("--event", help="exact slug to read When and Where")
    parser.add_argument("--json", action="store_true")
    url, retry = URL, None
    try:
        args = parser.parse_args(argv)
        try:
            day = date.fromisoformat(args.date)
            if day.isoformat() != args.date:
                raise ValueError
        except ValueError:
            raise Invalid("Use YYYY-MM-DD")
        filters = {"title": args.title, "venue": args.venue, "calendar": args.calendar}
        if any(v is not None and not plain(v) for v in [*filters.values(), args.event]):
            raise Invalid("Use nonblank filters")
        url += "?date=" + args.date
        rows, skipped = [], []
        last_advertised = 1
        for number in range(1, 6):
            batch, more, unreadable = cards(fetch(url + (f"&page={number}" if number > 1 else "")), day, number)
            rows.extend(batch)
            skipped.extend(unreadable)
            if more is None and not empty_calendar(fetch(url + "&page=2"), day):
                raise ValueError("Cannot verify end of calendar without a pager")
            if not more:
                if number < last_advertised:
                    raise ValueError("Calendar stopped before the last advertised page")
                break
            last_advertised = max(last_advertised, more)
        total = len(rows) + len(skipped)
        if more or len({r["slug"] for r in rows}.union(skipped)) != total:
            raise ValueError("Over five pages or repeated event. Calendar incomplete")
        matches = [r for r in rows if (not args.event or r["slug"] == args.event)
                   and all(not v or plain(v) in plain(r[k] or "") for k, v in filters.items())]
        if total and not matches:
            if skipped:
                raise ValueError("No verified match. Unreadable cards: " + ", ".join(skipped))
            raise Invalid("No matching cards for this day. Other events unknown")
        if args.event and matches:
            details(fetch(matches[0]["event_url"]), matches[0], day)
        meta = provenance(url, OWNER, licence="No open licence identified", latest_data=args.date)
        meta.update(timezone=ZONE, past_date=day < datetime.now(ZoneInfo(ZONE)).date(),
                    total=total, returned=len(matches), pages=number, paging_finished=True, note=NOTE,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)
        if not total:
            meta["note"] += " No events listed for this date. Other events unknown."
        return result_envelope(matches, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code, message, retry = (4 if isinstance(exc, nzfetch.Blocked) else 5), str(exc), exc.retry_after
    except (ValueError, KeyError, IndexError) as exc:
        code, message = 6, f"Could not verify Triple R listings ({exc})"
    return error_envelope(code, message, provenance(url, OWNER), retry_after=retry)


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(m["source_url"], data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, m["source_url"], "retrieved", m["retrieved_at"])
        print("Past date" if m["past_date"] else "Calendar date", m["latest_data"], ZONE,
              f"{m['returned']}/{m['total']} over {m['pages']} page(s)")
        print(m["note"])
        if m["partial"]:
            print("Partial results. Unreadable cards", m["skipped_count"], ", ".join(m["skipped"]))
        for row in data["results"]:
            print(row["calendar"], row["title"], row["date_label"], row["venue"] or "venue unknown",
                  row["event_url"], sep=" | ")
            if "when" in row:
                print(row["when"], row["where"] or "location unknown", sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
