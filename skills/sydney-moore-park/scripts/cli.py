#!/usr/bin/env python3
"""Read the SCG or Allianz Stadium calendar and optional event timing panel."""
import argparse
from datetime import datetime
from html import unescape
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import html
import unicodedata
import nzfetch  # noqa: E402

VENUES = {"scg": ("Sydney Cricket Ground", "www.sydneycricketground.com.au"),
          "allianz": ("Allianz Stadium", "www.allianzstadium.com.au")}
ZONE = "Australia/Sydney"
NOTE = ("Dates and times may be provisional even on event pages. A range can be a scheduling window. "
        "Calendar time alone does not establish gates or start. Updates and cancellations unknown.")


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


def clean(text):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", text)).split())


def markup(page):
    page = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.S | re.I)
    if "</html>" not in page or "<!--" in page:
        raise ValueError("Incomplete page")
    return page


def calendar_data(page):
    # React sometimes streams labels outside their article tags. Follow only
    # children in the page's JSON, without running any scripts.
    stream = "".join(json.loads(m.group(1)) for m in re.finditer(
        r'<script>self\.__next_f\.push\(\[1,(".*?")\]\)</script>', page))
    refs = {m.group(1): m.end() for m in re.finditer(r"^([0-9a-f]+):", stream, re.M)}
    decoder = json.JSONDecoder()

    def fields(node, depth=0):
        if depth > 12:
            raise ValueError("Nested card reference limit")
        if isinstance(node, str) and re.fullmatch(r"\$L[0-9a-f]+", node):
            if node[2:] in refs:
                yield from fields(decoder.raw_decode(stream, refs[node[2:]])[0], depth + 1)
        elif isinstance(node, list):
            if len(node) == 4 and node[0] == "$" and isinstance(node[3], dict):
                attrs = node[3]
                if attrs.get("hidden") or node[1] in ("del", "s", "strike"):
                    yield "withdrawn", None
                    return
                if node[1] == "div" and attrs.get("data-atom") != "text":
                    return
                if "href" in attrs and not str(attrs["href"]).startswith("/events/"):
                    return
                if str(attrs.get("href", "")).startswith("/events/"):
                    yield "link", attrs["href"]
                if node[1] == "p" or (node[1] == "span" and attrs.get("className") == "sr-only"):
                    yield attrs.get("data-atom", node[1]), attrs.get("children")
                else:
                    yield from fields(attrs.get("children"), depth + 1)
            else:
                for child in node:
                    yield from fields(child, depth + 1)

    cards = []
    for match in re.finditer(r'\["\$","article",', stream):
        article, _ = decoder.raw_decode(stream, match.start())
        cards.append(list(fields(article)))
    return months(stream), cards


def months(data):
    key = '"name":"months","param":"month","options":'
    if data.count(key) != 1:
        raise ValueError("No unique month selector")
    options, _ = json.JSONDecoder().raw_decode(data.split(key)[1])
    if not isinstance(options, list) or not options:
        raise ValueError("Missing calendar months")
    result = []
    for option in options:
        if not isinstance(option, dict) or not isinstance(option.get("name"), str):
            raise ValueError("Invalid calendar month")
        month = datetime.strptime(option["name"], "%B %Y").date()
        if option.get("value") != month.strftime("%B-%Y"):
            raise ValueError("Month selector changed")
        result.append(month)
    return result


def dates(label, options):
    parts = label.split(" - ")
    if len(parts) > 2:
        raise ValueError("Unexpected event range")
    fmt = "%A, %B %d" if len(parts) == 1 else "%a, %b %d"
    days = []
    for part in parts:
        matches = []
        for month in options:
            try:
                day = month.replace(day=int(part.split()[-1]))
            except (IndexError, ValueError, OverflowError):
                continue
            if day.strftime(fmt).replace(" 0", " ") == part:
                matches.append(day.isoformat())
        if len(matches) != 1:
            raise ValueError("No unique weekday and date in advertised months")
        days.extend(matches)
    if days[0] > days[-1]:
        raise ValueError("Reversed dates")
    return days[0], days[-1]


def verify(raw):
    if re.search(r"\ufffd|<(?:s|del|strike)\b|line-through|display\s*:\s*none|<[a-z][^>]*\shidden(?=[\s=/>])", raw, re.I):
        raise ValueError("Hidden, struck out or damaged content")


def clock(value):
    if not re.fullmatch(r"(?:0?[1-9]|1[0-2]):[0-5]\d [AP]M|TBC|TBA", value):
        raise ValueError("Unknown time format")
    return value


def event(card, options, url):
    if ([key for key, _ in card] != ["link", "text", "category", "p", "p"]
            or not all(isinstance(v, str) and v.strip() and "\ufffd" not in v for _, v in card)):
        raise ValueError("Missing or damaged calendar fields")
    path, title, category, label, listed = (" ".join(v.split()) for _, v in card)
    if not re.fullmatch(r"/events/[a-zA-Z0-9_-]+", path):
        raise ValueError("Unexpected event link")
    start, end = dates(label, options)
    return dict(title=title, category=category, date_label=label, start_date=start,
                end_date=end, calendar_time=clock(listed), url=url.removesuffix("/events") + path)


def calendar(page, venue, url, today):
    html = markup(page)
    if (not re.search(r"<title>Events\s+\| " + re.escape(venue) + "</title>", html)
            or re.search(r"""rel\s*=\s*['"]?next\b|[?&]page=|>\s*(?:Load more|Next page)""", html, re.I)):
        raise ValueError("Unexpected venue or pagination")
    options, cards = calendar_data(page)
    if not cards or len(cards) != html.count("<article") or len(cards) != html.count('class="atom-card '):
        raise ValueError("Unverified calendar card count")
    rows, skipped, seen = [], [], set()
    for pos, card in enumerate(cards, 1):
        try:
            row = event(card, options, url)
            if row["url"] in seen:
                raise ValueError("Repeated event URL")
            seen.add(row["url"])
            rows.append(row)
        except ValueError as exc:
            name = next((v for k, v in card if k == "text" and isinstance(v, str)), None)
            skipped.append(dict(card=pos, title=name, reason=str(exc)))
    if not rows:
        raise ValueError("No readable events")
    return rows, skipped


def details(page, row):
    html = markup(page)
    heading, = re.findall(r"<h1\b[^>]*>(.*?)</h1>\s*<p\b[^>]*>(.*?)</p>", html, re.S)
    if [clean(x) for x in heading] != [row["title"], row["date_label"]]:
        raise ValueError("Event title or dates differ from the calendar")
    if re.search(r'<div [^>]*min-h-\[60px\][^>]*(?:\shidden\b|display\s*:\s*none)', html, re.I):
        raise ValueError("Hidden event information")
    tiles = re.split(r'<div class="[^"]*\bmin-h-\[60px\][^"]*">', html)[1:]
    if not tiles:
        raise ValueError("Missing timing panel")
    times = []
    for tile in tiles:
        # Membership badges precede the timing rows and are not gate times.
        label = re.match(r'\s*<div\b[^>]*>(.*?)</div>', tile, re.S)
        if not label:
            raise ValueError("Unrecognised timing label")
        if clean(label[1]) == "Member Access":
            continue
        value = re.match(r'\s*<div\b[^>]*>(.*?)</div>\s*</div>', tile[label.end():], re.S)
        if not value or not clean(label[1]):
            raise ValueError("Missing time or label")
        verify(tile[:label.end() + value.end()])
        times.append(dict(label=clean(label[1]), time=clock(clean(value[1]))))
    if len(times) != html.count('<p class="text-xs tablet:text-base">'):
        raise ValueError("Timing panel count changed")
    return dict(timings=times or None, page_mentions_tbc=bool(re.search(
        r"\b(?:TBC|TBA|to be confirmed|subject to change)\b", clean(html), re.I)))


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("venue", choices=VENUES)
    parser.add_argument("--name", help="part of the event title")
    parser.add_argument("--details", action="store_true", help="read one matching event timing panel")
    parser.add_argument("--json", action="store_true")
    venue, host = VENUES.get(argv[0] if argv else "", VENUES["scg"])
    url = f"https://{host}/events"
    try:
        args = parser.parse_args(argv)
        venue, host = VENUES[args.venue]
        url = f"https://{host}/events"
        name = plain(args.name)
        if args.name is not None and not name:
            raise Invalid("Supply nonblank title text")
        today = datetime.now(ZoneInfo(ZONE)).date()

        def fetch(link):
            return nzfetch.fetch_text(link, allowed_hosts={host}, timeout=15, max_bytes=2000000)

        rows, skipped = calendar(fetch(url), venue, url, today)
        selected = [r for r in rows if name in plain(r["title"])]
        meta = provenance(url, venue + " | Venues NSW", licence="© " + venue + " | Venues NSW")
        meta.update(timezone=ZONE, total=len(rows) + len(skipped), returned=len(selected),
                    paging_complete=True, partial=bool(skipped), skipped=skipped, skipped_count=len(skipped), note=NOTE)
        if all(row["end_date"] < today.isoformat() for row in rows):
            meta["note"] += " Stale calendar. All listed events have passed."
        if not selected:
            return error_envelope(6 if skipped else 2, "No match in readable cards.", meta)
        if args.details:
            if len(selected) != 1:
                raise Invalid("Use --name to select a single event. Omit --details to list matching titles.")
            row = selected[0]
            url = row["url"]
            row.update(details(fetch(url), row))
            meta["detail_retrieved_at"] = provenance(url, venue)["retrieved_at"]
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, venue))
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Install system tzdata for Australia/Sydney.", provenance(url, venue))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"Venue unavailable. {exc}", provenance(url, venue), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify venue data. {exc}", provenance(url, venue))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], m["source_url"], m["retrieved_at"], m.get("skipped") or "", file=sys.stderr)
    else:
        print(m["licence"], m["source_url"], "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "calendar cards.", ZONE, m["note"])
        if m["partial"]:
            print("Partial, skipped", m["skipped_count"], m["skipped"])
        for row in data["results"]:
            print(row["start_date"], row["end_date"], row["title"], row["category"],
                  "calendar " + row["calendar_time"], row["url"], sep=" | ")
            if "timings" in row:
                print("Event retrieved", m["detail_retrieved_at"])
                if row["page_mentions_tbc"]:
                    print("Page mentions TBC or possible changes.")
                if not row["timings"]:
                    print("Panel times unknown.")
                for item in row["timings"] or []:
                    print(item["label"], item["time"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
