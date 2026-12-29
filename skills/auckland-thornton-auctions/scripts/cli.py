#!/usr/bin/env python3
"""List current Thornton auction cards and their New Zealand end times."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from source_markup import visible_html

from nztime import NZ

OWNER = "Thornton Auctions Ltd"
HOST = "www.thorntons.net.nz"
BASE = "https://www.thorntons.net.nz"
URL = BASE + "/"
WARNING = ("Opening labels omit the year. Auction ends may be staggered or extended. "
           "Individual lot deadlines, current status and page freshness unknown. "
           "Viewing and collection notes may be stale. Confirm arrangements on the sale page.")


# HTML rel is a space-separated list, e.g. rel="nofollow next".
NEXT_LINK = re.compile(r"""\srel\s*=\s*(?:["'](?:[^"'>]*\s)?)?next(?=[\s"'/>])""", re.I)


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


def clean(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", value)).split())


def fold(value):
    return " ".join(re.findall(r"\w+", plain(value)))


def arrangements(description):
    """Keep labelled notices on their own card, separate from the listed venue."""
    description = re.sub(r"<!--.*?-->|<(del|s|strike)\b[^>]*>.*?</\1>", " ", description, flags=re.I | re.S)
    text = clean(re.sub(r"<[^>]*>", " ", description))
    # An empty label must stop at the next heading, even in reverse order.
    boundary = r"(?=\b(?:VIEWING:|COLLECTION:|PLEASE NOTE|Questions\?)|$)"

    def notice(label, sentence):
        match = re.search(r"\b" + label + r":(.*?)" + boundary, text)
        if not match:
            match = re.search(r"\b(" + sentence + r" .*?)" + boundary, text)
        value = match[1].strip() if match else ""
        return value if 0 < len(value) <= 350 else None

    return notice("VIEWING", r"On[-\u2010-\u2015 ]site viewing is available"), notice("COLLECTION", "Collections from")


def sale(event, title, block, now):
    key = event["id"]
    path = "/auctions/detail/bw" + key
    if not title or clean(event["title"]) != title or event["url"] != path:
        raise ValueError("Conflicting auction details")
    # The calendar's start marks the End on the card. Only use it
    # when the date, time and time zone on that End line all agree.
    wall = datetime.strptime(event["start"], "%Y-%m-%dT%H:%M:%S")
    end = wall.replace(tzinfo=NZ)
    if end.utcoffset() != end.replace(fold=1).utcoffset() or end.second:
        raise ValueError("Ambiguous or unexpected auction time")
    time = end.strftime("%I:%M%p").lstrip("0").lower() + " " + end.tzname()
    label = f"{end:%b} {end.day} @ {time} (End)"
    timing, location = block.split("</ul>", 1)
    start, finish, calendar = [clean(s) for s in re.findall(r"<li>(.*?)</li>", timing, re.S)]
    if not re.fullmatch(r"[A-Z][a-z]{2} \d{1,2} @ \d{1,2}:\d\d[ap]m NZ[DS]T \(Start\)", start):
        raise ValueError("Missing or changed start label")
    # Validate a yearless date including Feb 29 without assigning a sale year.
    datetime.strptime("2000 " + start.rsplit(" ", 2)[0], "%Y %b %d @ %I:%M%p")
    if (finish != label or event["displayTime"] != time or calendar != "Add to Calendar"
            or f'href="/auctions/save-the-date/bw{key}"' not in timing):
        raise ValueError("Conflicting calendar time or link")
    venue = None
    if location.strip():
        place, = re.findall(r'fa-location-dot"></i>&nbsp;\s*<a [^>]+>(.*?)</a>', location, re.S)
        venue = clean(place)
        if not venue:
            raise ValueError("Empty venue")
    return dict(sale_id=key, title=title, start_label=start, end_label=finish,
                end_nz=end.isoformat(), listed_end_passed=end <= now, venue=venue, url=BASE + path)


def parse(text, now):
    text = visible_html(text, keep_scripts=True)
    if ('id="auctions-start"' not in text or "</html>" not in text
            or NEXT_LINK.search(text) or re.search(r'pagination|load more', text, re.I)):
        raise ValueError("Incomplete or paginated auction list")
    payload, = re.findall(r"\bevents: (\[.*?\])\s*,", text)
    events = json.loads(payload)
    if not isinstance(events, list):
        raise ValueError("Changed auction calendar. Schedule unknown.")
    if not events:
        listing = text.split('id="auctions-start"', 1)[1].split("<script", 1)[0]
        if (clean(listing.split(">", 1)[-1]) or "/auctions/detail/" in text
                or re.search(r"unavailable|unable to load|maintenance|server error|try again later", clean(text), re.I)):
            raise ValueError("Unexpected content on empty auction board")
    # Bound each card before parsing its labels. A broken calendar link
    # or missing field must not borrow a title or a notice from the next sale.
    cards = text.split('<span class="auction-date-overlay">')[1:]
    if (len(cards) != len(events) or text.count("Add to Calendar") > len(cards)
            or text.count('<h2><a href="/auctions/detail/') > len(cards)):
        raise ValueError("Calendar and auction cards disagree")
    by_id = {}
    for event in events:
        if isinstance(event, dict) and isinstance(event.get("id"), str):
            key = event["id"]
            by_id[key] = event if key not in by_id else None
    ids = []
    for card in cards:
        link = re.search(r'<h2><a href="/auctions/detail/bw(\d+)">', card)
        ids.append(link[1] if link else None)
    counts = Counter(ids)
    rows, skipped = [], []
    for index, (key, card) in enumerate(zip(ids, cards), 1):
        try:
            if not key or counts[key] != 1 or not by_id.get(key):
                raise ValueError("Unverified sale ID")
            heading, description = card.split('<div class="margin-bottom-10">', 1)
            match = re.search(r'<h2><a href="/auctions/detail/bw\d+">(.*?)</a></h2>(.*)', heading, re.S)
            if not match:
                raise ValueError("Missing sale heading")
            row = sale(by_id[key], clean(match[1]), match[2], now)
            note, closed, _ = description.partition("</div>")
            row["viewing"], row["collection"] = arrangements(note if closed else "")
            rows.append(row)
        except (ValueError, KeyError, TypeError):
            skipped.append(key or f"card {index} (missing ID)")
    if events and not rows:
        raise ValueError("No verifiable auction cards")
    return rows, skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--id", help="Exact numeric sale ID from the listing")
    parser.add_argument("--query", help="Title or listed venue fragment")
    parser.add_argument("--json", action="store_true")
    retry = None
    try:
        args = parser.parse_args(argv)
        if ((args.id is not None and not re.fullmatch(r"[0-9]+", args.id))
                or (args.query is not None and not fold(args.query))):
            raise Invalid("Supply a numeric ID or a non-empty title or venue filter")
        raw, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={HOST}, timeout=18, max_bytes=1500000)
        if final.split("#", 1)[0] not in (BASE, URL):
            raise ValueError("Unexpected auction redirect")
        rows, skipped = parse(raw.decode("utf-8"), datetime.now(timezone.utc))
        matches = [r for r in rows if (not args.id or r["sale_id"] == args.id)
                   and (not args.query or fold(args.query) in fold(r["title"])
                        or fold(args.query) in fold(r["venue"]))]
        meta = provenance(URL, OWNER, licence="Copyright Thorntons Auctions. All rights reserved.")
        notice = f" Partial list. Skipped {len(skipped)} sale IDs: " + ", ".join(skipped) if skipped else ""
        if not rows:
            notice = " No auctions listed. Schedule unknown."
        elif all(r["listed_end_passed"] for r in rows):
            notice += " All listed end times have passed. Schedule may be stale."
        meta.update(total=len(rows) + len(skipped), returned=len(matches), paging_complete=True, latest_data=None,
                    time_zone="Pacific/Auckland", warning=WARNING + notice, partial=bool(skipped),
                    skipped_count=len(skipped), skipped_ids=skipped)
        if args.id in skipped or (skipped and not matches):
            return error_envelope(6, "Cannot verify auction match." + notice, meta)
        if rows and not matches:
            return error_envelope(2, "No matching verified sale on the current board." + notice, meta)
        return result_envelope(matches, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = str(exc), exc.retry_after
    except (ValueError, KeyError, TypeError) as exc:
        code, message = 6, f"Cannot verify auction calendar: {exc}"
    return error_envelope(code, message, provenance(URL, OWNER), retry_after=retry)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, meta["source_url"], "retrieved", meta["retrieved_at"])
        print("{returned} of {total} | {time_zone} | {warning}".format(**meta))
        for row in data["results"]:
            print(row["sale_id"], row["title"], row["start_label"], row["end_label"], row["end_nz"],
                  "end passed" if row["listed_end_passed"] else "end ahead",
                  row["venue"] or "venue unknown", row["url"], sep=" | ")
            for key in ("viewing", "collection"):
                if row[key]:
                    print("  " + key.title(), row[key], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
