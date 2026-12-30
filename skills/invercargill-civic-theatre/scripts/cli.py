#!/usr/bin/env python3
"""Read the Invercargill Civic Theatre calendar by date, category or show."""
import argparse
import unicodedata
from urllib.parse import urlsplit
from datetime import datetime, timezone
import html
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
import nztime

HOST = "www.icc.govt.nz"
URL = f"https://{HOST}/community/community-facilities/civic-theatre/02-whats-on-at-the-civic"
OWNER = "Invercargill City Council"
ZONE = "Pacific/Auckland"
WARNING = ("Council listings only. Other performances, cancellations and ticket availability unknown. "
           "Page update date unknown. Check individual show links.")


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
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def performance(card, today):
    if "�" in card:
        raise ValueError("Unreadable text")
    link, = re.findall(r'<a href="(\?item=id:[a-z0-9]+&amp;ref=[0-9T:-]+Z)">', card)
    title, = re.findall(r'<h2 class="mc-textual-image-listing-item-heading">([^<]+)</h2>', card)
    (stamp, label), = re.findall(r'<time datetime="([^"]+)">(.*?)</time>', card, re.S)
    day, = re.findall(r'<div class="day">(\d+)</div>', card)
    month, = re.findall(r'<div class="month">([A-Za-z]+)</div>', card)
    categories = [clean(c) for c in re.findall(r'<div class="category">(.*?)</div>', card, re.S)]
    if not clean(title) or not categories or not all(categories) or len(categories) != card.count('class="category"'):
        raise ValueError("Incomplete show or categories")
    start = datetime.fromisoformat(stamp)
    label = clean(label)
    first, *ends = re.split(r"\s+[-‐‑‒–—−]\s+", label)
    if (start.tzinfo is None or start.isoformat() != start.astimezone(nztime.NZ).isoformat()
            or start.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") != link.split("ref=")[1]
            or int(day) != start.day or month != start.strftime("%b") or len(ends) > 1
            or first != start.strftime("%a %-d %b %Y, %-I:%M %p").replace("AM", "am").replace("PM", "pm")):
        raise ValueError("Conflicting local date, time or show link")
    end = None
    if ends:
        clock = datetime.strptime(ends[0], "%I:%M %p").time()
        if clock <= start.time():
            raise ValueError("Ambiguous end time")
        end = clock.strftime("%H:%M")
    summary = " ".join(clean(p) for p in re.findall(r"<p\b[^>]*>(.*?)</p>", card))
    return dict(show=clean(title), summary=summary or None, categories=categories,
                start=start.isoformat(), listed_end_time=end,
                time_label=label, past_date=start.date() < today, url=URL + html.unescape(link))


def calendar(page, today):
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.I | re.S)
    headings = re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)
    if ("</html>" not in page or page.count('id="results-wrapper"') != 1
            or [plain(clean(h)) for h in headings] != ["whats on at the civic"]
            or re.search(r"<title>[^<]*(?:unavailable|maintenance|error)", page, re.I)):
        raise ValueError("Missing or incomplete calendar")
    before, section = page.split('id="results-wrapper"')
    if re.search(r"(?:calendar|events|listings) (?:are |is )?(?:temporarily )?unavailable"
                 r"|unable to load (?:the )?(?:calendar|events|listings)", clean(before), re.I):
        raise ValueError("Council calendar unavailable")
    section = " ".join(section.split())
    (listing, visibility), = re.findall(
        r'<div id="results" aria-live="polite" role="region"> <ul>(.*?)</ul> '
        r'<p id="no-events-message" class="(hide|)">No events to display\.</p>', section)
    cards = re.findall(r'<li>(.*?)</li>', listing)
    # Show titles and summaries can themselves mention maintenance.
    notices = section.replace(listing, "", 1) if listing.strip() else section
    notices += " ".join(clean(card) for card in cards if "<h2" not in card)
    if (len(cards) >= 20 or bool(cards) != (visibility == "hide")
            or section.count('id="no-events-message"') != 1
            or re.search(r"""rel\s*=\s*['"]?next\b|[?&](?:amp;)?page=\d+""", page, re.I)
            or re.search(r"unavailable|unable to load|maintenance|�", notices, re.I)
            or re.sub(r'<li>.*?</li>', '', listing).strip()
            or 'href="?item=id:' in notices or len(cards) != listing.count("<li")
            or 'value="1" name="page" class="page"' not in section
            or '<input type="hidden" class="total-pages"/>' not in section
            or 'value="20" class="max-items-per-page"' not in section
            or section.count('class="load-more-anchor ') != 1
            or 'class="load-more-anchor preview-ignore-anchor hide ' not in section):
        raise ValueError("Changed or potentially paged calendar")
    rows, skipped = [], []
    for pos, card in enumerate(cards, 1):
        try:
            rows.append(performance(card, today))
        except (ValueError, OverflowError):
            title = re.search(r"<h2\b[^>]*>(.*?)</h2>", card)
            label = clean(title[1]) if title else ""
            skipped.append(f"listing {pos} ({label or 'unknown show'})")
    if skipped and not rows:
        raise ValueError(f"No readable performances. Skipped {len(skipped)}: " + ", ".join(skipped))
    if len({r["url"] for r in rows}) != len(rows):
        raise ValueError("Duplicated calendar")
    return rows, skipped


def parse(page, today):
    return calendar(page, today)[0]


def lookup(day=None, category=None, query=None, keyword=None):
    if day is not None:
        try:
            if datetime.strptime(day, "%Y-%m-%d").date().isoformat() != day:
                raise ValueError
        except ValueError:
            raise Invalid("Use YYYY-MM-DD for the local performance date") from None
    if any(v is not None and not plain(v) for v in (category, query, keyword)):
        raise Invalid("Specify nonblank category or show text")
    body, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={HOST}, timeout=18, max_bytes=1_000_000)
    target = urlsplit(final)
    if (target.scheme != "https" or target.hostname != HOST or target.query
            or target.path.removesuffix("/") != urlsplit(URL).path):
        raise ValueError("Redirect changed the Civic calendar or added filters")
    page = body.decode("utf-8")
    rows, skipped = calendar(page, datetime.now(nztime.NZ).date())
    selected = [r for r in rows if (not day or day == r["start"][:10])
                and (not query or plain(query) in plain(r["show"]))
                and (not keyword or plain(keyword) in plain(r["show"]) or plain(keyword) in plain(r["summary"]))
                and (not category or plain(category) in {plain(c) for c in r["categories"]})]
    if skipped:
        warning = f"Skipped {len(skipped)}: " + ", ".join(skipped)
        if not selected:
            raise ValueError("Unreadable listing may match. " + warning)
    if rows and not selected:
        raise Invalid("No matching council listing. Try fewer filters.")
    meta = provenance(URL, OWNER, licence="Invercargill City Council copyright")
    meta.update(total=len(rows), returned=len(selected), paging_complete=True, timezone=ZONE, warning=WARNING)
    if not rows:
        meta["warning"] = "No events listed. Check with the theatre before visiting. " + WARNING
    elif all(r["past_date"] for r in selected):
        meta["warning"] += " All dates have passed for the returned listings. Upcoming shows unknown."
    if skipped:
        meta["warning"] += " " + warning
    return result_envelope(selected, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--date", help="local start date YYYY-MM-DD")
    parser.add_argument("--find", help="substring of the show title")
    parser.add_argument("--keyword", help="substring of the title or council summary")
    parser.add_argument("--category", help="exact category, ignoring case")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        data = lookup(args.date, args.category, args.find, args.keyword)
    except (ValueError, KeyError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        message = f"Listings unknown. {exc}"
        if isinstance(exc, ZoneInfoNotFoundError):
            code = 3
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) or exc.status == 405 else 5
            message = f"network error: {exc}. Listings unknown."
        data = error_envelope(code, message, provenance(URL, OWNER), retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(URL, data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{OWNER} | {URL} | retrieved {meta['retrieved_at']}")
        print(f"{meta['returned']}/{meta['total']} listings | one page complete | {ZONE}")
        print(meta["warning"])
        for row in data["results"]:
            print(row["show"], row["time_label"], ", ".join(row["categories"]),
                  "past date" if row["past_date"] else "", row["url"], sep=" | ")
            if row["summary"]:
                print("  " + row["summary"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
