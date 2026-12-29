#!/usr/bin/env python3
"""Read the livestock sales on one month of the Saleyards Australia calendar."""
import unicodedata
import argparse
import calendar
from collections import Counter
from datetime import date, datetime, timezone
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qsl, urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "saleyardsaustralia.com.au"
URL = f"https://{HOST}/my-calendar/"
OWNER = "Saleyards Australia Limited"
RIGHTS = "© Saleyards Australia Limited. All rights reserved."
NOTE = ("Calendar listings only. Times as displayed, time zone unknown. Machine offsets unreliable. "
        "No publication or update date. Recurring dates, cancellations and sale status unconfirmed.")
STATES = {"nsw": "new south wales", "vic": "victoria", "qld": "queensland",
          "sa": "south australia", "wa": "western australia", "tas": "tasmania",
          "nt": "northern territory", "act": "australian capital territory"}


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


def same_request(url, final):
    expected, actual = urlsplit(url), urlsplit(final)
    return (actual.scheme == expected.scheme and actual.netloc == expected.netloc
            and actual.path.removesuffix("/") == expected.path.removesuffix("/")
            and sorted(parse_qsl(actual.query, keep_blank_values=True)) ==
            sorted(parse_qsl(expected.query, keep_blank_values=True)))


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def matches(row, term):
    if term in STATES or term in STATES.values():
        state = plain(row["state"])
        return STATES.get(term, term) == STATES.get(state, state)
    if re.fullmatch(r"[0-9]{4}", term):
        return row["postcode"] == term
    for key in ("title", "venue", "locality", "state", "street"):
        value = plain(row[key])
        if term in value or term in value.replace(" & ", " and "):
            return True
    return False


def field(pattern, body):
    value, = re.findall(pattern, body, re.S)
    if re.search(r"<span\b", value, re.I):
        raise ValueError("Nested span could truncate calendar field")
    value = clean(value)
    if not value:
        raise ValueError("Empty label")
    return value


def sale(body, day, layout):
    if "\ufffd" in body or re.search(r"<(?:del|s|strike)\b|line-through", body, re.I):
        raise ValueError("Withdrawn or unreadable event")
    key = field(rf"<article id='mc_{layout}_{day[-2:]}_(\d+)-{layout}-\1'", body)
    title = field(r'<div class="event-title-container">(.*?)</div>', body)
    start = field(r"<span class='event-time dtstart'>\s*<time [^>]+>(.*?)</time>", body)
    datetime.strptime(start, "%I:%M %p")
    end = None
    if "end-time" in body or "time-separator" in body:
        end = field(r"<span class='end-time dtend'>\s*<time [^>]+>(.*?)</time>", body)
        datetime.strptime(end, "%I:%M %p")
    classes = field(r"<article [^>]*class='([^']+)'", body).split()
    recurring = True if "recurring" in classes else False if "nonrecurring" in classes else None
    prefix = start + ": "
    if not title.startswith(prefix) or not title[len(prefix):]:
        raise ValueError("Title and time disagree")
    if field(r"data-modal-title='([^']+)'", body) != title[len(prefix):]:
        raise ValueError("Conflicting event titles")
    shown = field(r"<span class='mc-start-date dtstart'[^>]*>(.*?)</span>", body)
    if datetime.strptime(shown, "%d %B, %Y").date().isoformat() != day:
        raise ValueError("Mismatched date")
    venue = field(r'<span class="[^"]*\bp-name\b[^"]*">(.*?)</span>', body)
    town = field(r'<span class="locality p-locality">(.*?)</span>', body)
    state = field(r'<span class="region p-region">(.*?)</span>', body)
    lines = [field(r'<div class="street-address ' + part + r'">(.*?)</div>', body)
             for part in ("p-street-address", "p-extended-address") if part in body]
    street = ", ".join(lines) or None
    postcode = None
    if "p-postal-code" in body:
        postcode = field(r'<span class="postal-code p-postal-code">\s*([0-9]{4})\s*</span>', body)
    link = field(r"href='([^']+)'>Read more</a>", body)
    if not re.fullmatch(r"https://saleyardsaustralia\.com\.au/mc-events/[a-z0-9-]+/(?:\?mc_id=" + key + r")?", link):
        raise ValueError("Changed event link")
    return dict(date=day, start=start, title=title[len(prefix):], venue=venue, locality=town,
                state=state, event_id=key, url=link, end=end, recurring=recurring,
                street=street, postcode=postcode)


def grid_days(page, month):
    grid, = re.findall(r"<table class='my-calendar-table'[^>]*>(.*?)</table>", page, re.S)
    days = re.findall(r"<td id='calendar-([0-9-]+)'([^>]*)>(.*?)</td>", grid, re.S)
    if (len(days) != grid.count("<td") or grid.count("<article") != grid.count("</article>")
            or grid.count("<article") != sum(cell.count("<article") for _, _, cell in days)):
        raise ValueError("Unrecognised calendar layout")
    expected = calendar.monthrange(month.year, month.month)[1]
    dates, groups = [], []
    for day, attrs, cell in days:
        if day[:7] != month.isoformat()[:7]:
            continue
        dates.append(day)
        events = re.findall(r"<article\b.*?</article>", cell, re.S)
        counts = re.findall(r'event-count">\(([0-9]+) events?\)</span>', cell)
        count_valid = counts == [str(len(events))]
        if not events:
            number = date.fromisoformat(day).day
            count_valid = ("no-events" in attrs and "has-events" not in attrs and re.fullmatch(
                r"\s*<div class='mc-date-container'><span class='mc-date no-events'>"
                rf"<span aria-hidden='true'>{number}</span><span class='screen-reader-text'>"
                rf"{number} {month:%B, %Y}</span></span></div>\s*", cell))
        if (len(events) != cell.count("<article") or len(events) != cell.count("</article>")
                or not count_valid):
            raise ValueError(f"Unverified event count on {day}")
        groups.append((day, events))
    if dates != [month.replace(day=n).isoformat() for n in range(1, expected+1)]:
        raise ValueError("Missing or repeated dates in calendar")
    return groups


def list_days(page, month):
    body, = re.findall(r'''<div class="mc-content"><ul id='list-my-calendar' class='mc-list'>'''
                       r"(.*?)</ul>\s*</div>", page, re.S)
    group = re.compile(r"<li id='list-(\d{4}-\d{2}-\d{2})' class='mc-events [^']*\bhas-events\b[^']*'>"
                       r'<h2 class="event-date"><span class="mc-list-details-text">([^<]+)</span></h2>'
                       r"<div id='list-date-\1' class='mc-list-date-wrapper'>(.*?)</div></li>", re.S)
    article = re.compile(r"<article\b[^>]*>(?:(?!</?article\b).)*</article>", re.S)
    days = []
    previous = ""
    if (group.sub("", body).strip()
            or page.count("<article id='mc_list_") != body.count("<article id='mc_list_")):
        raise ValueError("Unrecognised calendar list layout")
    for day, heading, content in group.findall(body):
        events = article.findall(content)
        if (not day.startswith(month.isoformat()[:7] + "-") or day <= previous
                or datetime.strptime(heading, "%d %B, %Y").date().isoformat() != day
                or not events or article.sub("", content).strip()):
            raise ValueError(f"Unverified calendar list group on {day}")
        days.append((day, events))
        previous = day
    if not days:
        raise ValueError("Calendar list has no verified date groups")
    return days


def parse(page, month):
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.I | re.S)
    label = month.strftime("%B %Y")
    if (re.findall(r"<span>Events in ([^<]+)</span>", page) != [label] or "</html>" not in page
            or re.search(r"""class=['"][^'"]*pagination|>Load more|rel\s*=\s*['"]?next\b""", page, re.I)):
        raise ValueError("Incomplete calendar or wrong month")
    is_list = "id='list-my-calendar'" in page
    if is_list and (page.count("id='list-my-calendar'") != 1 or "my-calendar-table" in page):
        raise ValueError("Ambiguous calendar layout")
    groups = list_days(page, month) if is_list else grid_days(page, month)
    layout = "list" if is_list else "calendar"
    rows, skipped = [], []
    total = excluded = 0
    for day, events in groups:
        for pos, event in enumerate(events, 1):
            total += 1
            try:
                category = field("<title[^>]*>Category: (.*?)</title>", event)
                if category in ("Holiday", "Social Events", "Training and Workshops") and "mc_livestock-sales" not in event:
                    excluded += 1
                    continue
                if category != "Livestock sales" or "mc_livestock-sales" not in event:
                    raise ValueError("Unknown event category")
                rows.append(sale(event, day, layout))
            except ValueError:
                label = re.search(r"data-modal-title='([^']+)'", event)
                skipped.append(dict(date=day, position=pos, title=clean(label[1]) if label else None,
                                    reason="Unverified calendar entry"))
    outside_events = re.sub(r"<article id='mc_(?:calendar|list)_.*?</article>", "", page, flags=re.S)
    if re.search(r"maintenance|unavailable|unable to load|failed to load", outside_events, re.I):
        raise ValueError("Unconfirmed calendar availability")
    ids = Counter(r["event_id"] for r in rows)
    for row in rows:
        if ids[row["event_id"]] > 1:
            skipped.append(dict(date=row["date"], title=row["title"], event_id=row["event_id"],
                                reason="Repeated event ID"))
    return [r for r in rows if ids[r["event_id"]] == 1], skipped, total, excluded


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts=[HOST], max_bytes=3_000_000, timeout=25)
    if not same_request(url, final):
        raise ValueError("Calendar redirect changed the requested month")
    return body.decode("utf-8")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("month", help="Calendar month YYYY-MM")
    filters = parser.add_mutually_exclusive_group()
    filters.add_argument("--search", help="Sale, venue, street, locality, postcode or Australian state")
    filters.add_argument("--substring", help="Match part of the title, venue, locality or printed state")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=RIGHTS)
    try:
        args = parser.parse_args(argv)
        if not re.fullmatch(r"20[0-9]{2}-(?:0[1-9]|1[012])", args.month):
            raise Invalid("Supply a calendar month YYYY-MM")
        query = args.search if args.substring is None else args.substring
        term = plain(query)
        if query is not None and not term:
            raise Invalid("Supply non-blank search text")
        month = date.fromisoformat(args.month + "-01")
        url = f"{URL}?month={month.month}&yr={month.year}"
        meta = provenance(url, OWNER, licence=RIGHTS)
        page = fetch(url)
        rows, skipped, total, excluded = parse(page, month)
        if args.substring is not None:
            result = [r for r in rows if any(term in plain(r[k]) for k in ("title", "venue", "locality", "state"))]
        else:
            result = [r for r in rows if matches(r, term)]
        meta = provenance(url, OWNER, licence=RIGHTS)
        historical = args.month < datetime.now(timezone.utc).strftime("%Y-%m")
        meta.update(month=args.month, timezone=None, past_month=historical, total_events=total,
                    notice=("Historical month. " if historical else "") + NOTE,
                    excluded_other_events=excluded, verified_sales=len(rows), matched=len(result),
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped, paging_complete=True)
        if not rows and not skipped:
            meta["notice"] += " No livestock sales listed. Sale status unknown."
        if not result and (query is not None or skipped):
            return error_envelope(6 if skipped else 2, "No verified matching sales. " + NOTE, meta)
        return result_envelope(result, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify sales calendar: {exc}", meta)


def main(argv):
    doc = lookup(argv)
    m = doc["meta"]
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif "error" in doc:
        print(doc["error"]["message"], m.get("skipped", ""), file=sys.stderr)
    else:
        print(m["licence"], m["source_url"], "retrieved", m["retrieved_at"])
        print(m["notice"])
        print(m["matched"], "of", m["verified_sales"], "verified sales in", m["total_events"], "calendar events")
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], m["skipped"])
        recurrence = {True: "Recurring", False: "Non-recurring", None: "Recurrence unknown"}
        for r in doc["results"]:
            time = r["start"] + (" – " + r["end"] if r["end"] else "")
            address = ", ".join(filter(None, (r["street"], r["locality"], r["state"], r["postcode"])))
            print(r["date"], time, r["title"], recurrence[r["recurring"]], r["venue"], address, r["url"], sep=" | ")
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
