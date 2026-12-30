#!/usr/bin/env python3
"""Read the Gosford stadium calendar and explicitly labelled event times."""
import unicodedata
import argparse
from collections import Counter
from datetime import datetime
import html
import json
from pathlib import Path
from urllib.parse import urlsplit
import re
import sys
import time
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "polytecstadium.com.au"
BASE = f"https://{HOST}/"
URL = BASE + "whats-on/"
RIGHTS = "© polytec Stadium. No open licence identified."
NOTE = ("Calendar dates only. Card times can conflict with kickoffs and are omitted. "
        "Only explicit timing lines from a selected detail page are shown. "
        "Other times, cancellations and ticket availability unknown.")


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
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", value)).split())


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={HOST}, timeout=15, max_bytes=700000, expect_json=False)
    requested, landed = urlsplit(url), urlsplit(final)
    if (landed.scheme != "https" or landed.netloc.lower() != requested.netloc.lower()
            or landed.path.rstrip("/") != requested.path.rstrip("/") or requested.query != landed.query):
        raise ValueError("Redirect changed the requested page or filters")
    return body.decode("utf-8", "replace")


def revision(page, now):
    if ("</html>" not in page or "\ufffd" in page
            or re.search(r"""rel=['"]next|wp-block-query-pagination|load[- ]more""", page, re.I)):
        raise ValueError("Incomplete or paged calendar")
    stamps = re.findall(r'<meta property="article:modified_time" content="([^"]+)"', page)
    if not stamps:
        return None
    stamp, = stamps
    modified = datetime.fromisoformat(stamp)
    if not modified.tzinfo or modified > now:
        raise ValueError("Invalid page timestamp")
    return stamp


def day(label):
    printed, _, clock = text(label).partition(" • ")
    if clock:
        datetime.strptime(clock, "%I:%M %p")
    event = datetime.strptime(printed, "%a, %d %b %Y").date()
    if event.strftime("%a") != printed[:3]:
        raise ValueError("Calendar weekday and date disagree")
    return event


def calendar(page, now, skipped=None):
    stamp = revision(page, now)
    title_link = (r'<h3 class="event-card__title wp-block-post-title"><a href="'
                  + re.escape(BASE) + r'events/([a-z0-9-]+)/"')
    pattern = (title_link + r'[^>]*>(.*?)</a></h3>\s*'
               r'<p class="event-card__date wp-block-paragraph">([^<]+)</p>')
    if skipped is None:
        skipped = []
    # Bound each parse at its action area so a missing field cannot borrow
    # a date or link from the next card.
    *cards, tail = page.split("event-card__actions")
    posts = re.findall(r'<li class="[^"]*\btype-event\b[^"]*"', page)
    if (not stamp or not cards or (posts and len(posts) != len(cards))
            or "event-card__title" in tail or "event-card__date" in tail):
        raise ValueError("Missing event cards")
    entries = []
    # A missing date does not make an otherwise legible event ID unique.
    links = [re.search(title_link, card) for card in cards]
    ids = Counter(link[1] for link in links if link)
    for pos, (card, link) in enumerate(zip(cards, links), 1):
        if any(card.count("event-card__" + field) > 1 for field in ("title", "date")):
            raise ValueError("Overlapping event cards")
        match = re.search(pattern, card, re.S)
        if not match:
            name = re.search(r'event-card__title[^>]*>(.*?)</h[1-6]>', card, re.S)
            skipped.append(dict(position=pos, event_id=link[1] if link else None,
                                title=text(name[1]) if name else None,
                                reason="Incomplete event card"))
            continue
        slug, heading, label = match.groups()
        name = text(heading)
        try:
            if ids[slug] > 1:
                raise ValueError("Repeated event ID")
            listed = day(label)
            if not name:
                raise ValueError("Empty title")
        except ValueError as exc:
            skipped.append(dict(position=pos, event_id=slug, title=name, reason=str(exc)))
            continue
        if re.search(r"\bclosures?\b", name, re.I):
            # The holiday notice's date represents reopening, not an event.
            continue
        entries.append(dict(event_id=slug, title=name, listed_date=listed.isoformat(),
                            event_url=BASE + "events/" + slug + "/"))
    if not entries:
        raise ValueError("Incomplete calendar")
    return entries, len(cards), stamp


def detail(page, event, now):
    stamp = revision(page, now)
    title, = re.findall(r'<h1 class="wp-block-post-title">(.*?)</h1>', page, re.S)
    label, = re.findall(r'<p class="event-detail__date wp-block-paragraph">([^<]+)</p>', page)
    if text(title) != event["title"] or day(label).isoformat() != event["listed_date"]:
        raise ValueError("Event title or date disagrees with calendar")
    # The cinema entry starts with a nested heading block, followed by FAQs.
    _, content = re.split(r'<div class="entry-content wp-block-post-content[^"]*">', page)
    depth = 1
    for tag in re.finditer(r"</?div\b[^>]*>", content):
        depth += -1 if tag[0].startswith("</") else 1
        if not depth:
            body = content[:tag.start()]
            break
    else:
        raise ValueError("Incomplete event details")
    lines, notes = [], []
    for _, para in re.findall(r"<(p|h[1-6])\b[^>]*>(.*?)</\1>", body, re.S):
        for part in re.split(r"<br\s*/?>", para):
            value = text(part)
            if re.fullmatch(r"(?:Gates? Open|(?:[A-Z]{2,5} )?Kick[ -]?Off)\s*[–:-]?\s*"
                            r"(?:1[0-2]|[1-9])(?::[0-5]\d)?\s*[ap]m", value, re.I):
                lines.append(value)
            elif re.match(r"We have entertainment from .*?movie starting at ", value, re.I):
                notes.append(value.split(". ", 1)[0].rstrip(".") + ".")
            elif value == "Check back soon for more details!":
                notes.append(value)
    return dict(detail_modified=stamp, timing_lines=lines or None, timing_notes=notes)


def matches(query, title):
    query, title = plain(query), plain(title)
    if query in title:
        return True
    query = re.sub(r"\b(?:central coast )?mariners\b", "ccm", query)
    return query in title or re.sub(r"\bvs\.? ", "v ", query) in title


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--match", help="title fragment")
    group.add_argument("--detail", help="exact event_id from the calendar")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, "polytec Stadium (VenuesLive)", licence=RIGHTS)
    try:
        args = parser.parse_args(argv)
        if args.match is not None and not plain(args.match):
            raise InputError("Supply a title fragment")
        if args.detail is not None and not re.fullmatch("[a-z0-9-]+", args.detail):
            raise InputError("Use an event_id from the calendar")
        zone = ZoneInfo("Australia/Sydney")
        page = fetch(URL)
        now = datetime.now(zone)
        skipped = []
        events, count, stamp = calendar(page, now, skipped)
        past = sum(r["listed_date"] < now.date().isoformat() for r in events)
        found = [r for r in events if (not args.match or matches(args.match, r["title"]))
                 and (not args.detail or args.detail == r["event_id"])]
        meta.update(calendar_modified=stamp, cards=count, excluded_closures=count-len(events)-len(skipped),
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                    total=len(events), returned=len(found), paging_complete=True,
                    timezone=zone.key, limitation=NOTE + (f" Calendar includes {past} past events." if past else ""))
        if not found and skipped:
            raise ValueError("Incomplete calendar, cannot rule out a match")
        if not found:
            raise InputError("No matching calendar event. Omit filters to list current IDs.")
        if args.detail and found:
            time.sleep(10)
            event, = found
            event.update(detail(fetch(event["event_url"]), event, datetime.now(zone)))
        meta["retrieved_at"] = provenance(URL, "polytec Stadium")["retrieved_at"]
        return result_envelope(found, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Australia/Sydney time zone", meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta,
                              retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Check stadium calendar ({exc})", meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        m = data["meta"]
        print(f"{m['returned']}/{m['total']} events | {m['excluded_closures']} closure notices excluded")
        if m["partial"]:
            print("Skipped cards", m["skipped_count"], m["skipped"])
        print(m["timezone"], m["limitation"])
        for row in data["results"]:
            print(row["listed_date"], row["title"], row["event_id"], row["event_url"], sep=" | ")
            if "timing_lines" in row:
                print("Gate / kickoff", row["timing_lines"] or "unknown",
                      "| page revision", row["detail_modified"] or "unknown")
                for note in row["timing_notes"]:
                    print(note)
        print(f"{RIGHTS} | {URL} | page modified {m['calendar_modified']} | retrieved {m['retrieved_at']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
