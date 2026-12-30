#!/usr/bin/env python3
"""Find Te Pae Christchurch calendar entries by listing category, name and date span."""
import unicodedata
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qsl, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from nztime import NZ
import nzfetch

HOST = "www.tepae.co.nz"
URL = f"https://{HOST}/events.json"
PAGE = f"https://{HOST}/whats-on"
OWNER = "Te Pae Christchurch Convention Centre"
ZONE = "Pacific/Auckland"
CATEGORIES = {"all": "All", "public": "Public Event", "conference": "Conferences, Meetings & Exhibitions"}
LIMIT = 8
WARNING = ("Date spans only. Closed days may fall inside a span. Check event links for actual sessions, "
           "holiday exceptions, admission and cancellations. Listing is not confirmation of public entry.")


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


def category_id(page, category):
    pairs = re.findall(r'data-filter-trigger="category"\s+data-filter-value="([a-z0-9-]+)">'
                       r'.*?<div\s+class="title">([^<]+)</div>', page, re.S)
    if ("</html>" not in page or len(pairs) != len(CATEGORIES) or len(dict(pairs)) != len(pairs)
            or {clean(value) for key, value in pairs} != set(CATEGORIES.values())):
        raise ValueError("Missing or changed event filters")
    key, = [k for k, label in pairs if clean(label) == CATEGORIES[category]]
    return key


def event(item, today):
    card = item["html"]
    if (item["limit"] != LIMIT or not isinstance(card, str) or not isinstance(item["title"], str)
            or "\ufffd" in card or not card.strip().endswith("</div>")):
        raise ValueError("Changed or incomplete event card")
    title, = re.findall(r'<div class="h6">([^<]+)</div>', card)
    dates, = re.findall(r'<div class="p3">([^<]+)</div>', card)
    href, = re.findall(r'<a class="link link-overlay"[^>]* href="([^"]+)"[^>]*>\s*</a>', card)
    url = html.unescape(href)
    link = urlsplit(url)
    name = clean(title)
    if (not name or name != clean(item["title"]) or link.scheme != "https" or not link.hostname
            or link.username is not None or not url.isprintable() or " " in url or "\\" in url):
        raise ValueError("Inconsistent title or event link")
    start, end = [datetime.strptime(part, "%d %b %Y").date() for part in clean(dates).split(" - ")]
    if end < start:
        raise ValueError("Reversed event dates")
    timing = "past" if end < today else "future" if start > today else "today in span"
    return dict(title=name, start_date=start.isoformat(), end_date=end.isoformat(), event_url=url, span_timing=timing)


def check_redirect(url, final):
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != expected.scheme or actual.hostname != expected.hostname
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")
            or sorted(parse_qsl(actual.query, keep_blank_values=True))
            != sorted(parse_qsl(expected.query, keep_blank_values=True))):
        raise ValueError("Redirect changed the requested page or filters")


def read_text(url):
    raw, _, final = nzfetch.fetch_bytes(url, expect_json=False,
                                      allowed_hosts={HOST}, timeout=15, max_bytes=1_000_000)
    check_redirect(url, final)
    return raw.decode("utf-8")


def unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return fields


def read_json(url):
    raw, _, final = nzfetch.fetch_bytes(url, accept="application/json,*/*", expect_json=True,
                                      allowed_hosts={HOST}, timeout=15, max_bytes=1_000_000)
    check_redirect(url, final)
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique_fields)


def title_text(text):
    return " ".join(re.sub(r"\band\b|&", " & ", plain(text)).split())


def opening_times(row):
    # Only a single, venue-hosted event page. Never follow ticket or organiser links.
    url = row["event_url"]
    link = urlsplit(url)
    if (link.scheme != "https" or link.netloc != HOST or link.query or link.fragment
            or not re.fullmatch(r"/[a-z0-9-]+/?", link.path)):
        raise Invalid("Opening times require a Te Pae event page. See the listed organiser link.")
    page = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", read_text(url), flags=re.I | re.S)
    # The detail title uses a dash where the calendar uses a colon.
    title, = re.findall(r"<title>([^<]+)</title>", page, re.I)
    name = clean(title).removesuffix(" | Te Pae")
    blocks = re.findall(r"<h4>Opening Times</h4>(.*?)<h4>", page, re.S)
    if ("</html>" not in page or title_text(row["title"].replace(":", " ")) != title_text(name.replace(":", " "))
            or len(blocks) != 1
            or re.search(r"<(?:del|s|strike|template)\b|hidden|display\s*:\s*none|line-through", blocks[0], re.I)):
        raise ValueError("Cannot verify the event's Opening Times section")
    info = clean(blocks[0])
    dates = re.match(r"(\d{1,2} \w+ \d{4}) - (\d{1,2} \w+ \d{4})\b", info)
    clock = r"(?:1[0-2]|0?[1-9])(?:[:.][0-5]\d)?\s*[ap]m"
    if not dates or not re.search(rf"Public Hours:\s*{clock}\s*[-–—]\s*{clock}\b", info, re.I):
        raise ValueError("Missing exhibition dates or public hours")
    span = [datetime.strptime(d, "%d %B %Y").date().isoformat() for d in dates.groups()]
    if span != [row["start_date"], row["end_date"]]:
        raise ValueError("Opening times do not match the listed dates")
    return info


def lookup(category="all", query=None, day=None, hours=False):
    if query is not None and not plain(query):
        raise Invalid("Enter nonblank title text")
    if day is not None:
        try:
            if datetime.strptime(day, "%Y-%m-%d").date().isoformat() != day:
                raise ValueError
        except ValueError:
            raise Invalid("Use a local date YYYY-MM-DD") from None
    site = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", read_text(PAGE), flags=re.I | re.S)
    key = category_id(site, category)
    today = datetime.now(NZ).date()
    rows, seen, skipped = [], set(), []
    for page in range(1, 12):
        data = read_json(f"{URL}?page={page}&category={key}")
        if not isinstance(data, dict) or set(data) != {"data"} or not isinstance(data["data"], list) or len(data["data"]) > LIMIT:
            raise ValueError("Changed event feed")
        if not data["data"]:
            if page == 1 and category == "all" and re.search(
                    r"""class\s*=\s*['"]event-block\b|<(?:a|link)\b[^>]*\srel\s*=\s*['"]?next\b"""
                    r"|service unavailable|unable to load|failed to load", site, re.I):
                raise ValueError("Empty feed conflicts with events on the calendar page")
            break
        if page == 11 or len(rows) + len(skipped) != LIMIT * (page - 1):
            raise ValueError("Unexpected or unfinished event paging")
        for index, item in enumerate(data["data"], 1):
            try:
                row = event(item, today)
            except (TypeError, KeyError, ValueError):
                name = item.get("title") if isinstance(item, dict) else None
                label = clean(name) if isinstance(name, str) else ""
                skipped.append(label or f"page {page} card {index}")
                continue
            identity = (row["title"], row["start_date"])
            if identity in seen or (rows and row["start_date"] < rows[-1]["start_date"]):
                raise ValueError("Repeated or out-of-order event")
            seen.add(identity)
            rows.append(row)
    needle = title_text(query)
    selected = [r for r in rows if (plain(query) in plain(r["title"]) or needle in title_text(r["title"]))
                and (not day or r["start_date"] <= day <= r["end_date"])]
    if skipped and not selected:
        raise ValueError(f"Cannot verify listings. Skipped {len(skipped)} cards: " + ", ".join(skipped))
    if rows and not selected:
        raise Invalid("No matching listing in this category. Try fewer filters. Sessions unknown.")
    if hours:
        if len(selected) != 1:
            raise Invalid("Select one venue-hosted event for opening times")
        selected[0]["opening_times"] = opening_times(selected[0])
    meta = provenance(f"{URL}?page=1&category={key}", OWNER, licence="Te Pae copyright. No open licence identified.")
    meta.update(total=len(rows) + len(skipped), partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                returned=len(selected), paging_complete=True, pages_with_events=page-1,
                timezone=ZONE, calendar_url=PAGE, category=CATEGORIES[category], warning=WARNING)
    if hours:
        meta["warning"] = "Read the Opening Times text for exceptions. A date match only checks the published span."
    if not rows:
        meta["warning"] += " None listed. Check with the venue for sessions."
    elif not skipped and all(r["span_timing"] == "past" for r in rows):
        meta["warning"] += " Old calendar. All listed events have ended."
    return result_envelope(selected, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--category", choices=CATEGORIES, default="all")
    parser.add_argument("--find", help="case-insensitive substring in event title")
    parser.add_argument("--date", help="day inside the calendar span, YYYY-MM-DD")
    parser.add_argument("--hours", action="store_true", help="read Opening Times for one Te Pae-hosted event page")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        data = lookup(args.category, args.find, args.date, args.hours)
    except (ValueError, KeyError, TypeError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        message = f"Listings unknown. {exc}"
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message = f"network error: {exc}. Listings unknown."
        data = error_envelope(code, message, provenance(PAGE, OWNER), retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(PAGE, data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{OWNER} | {PAGE} | retrieved {meta['retrieved_at']}")
        print(f"{meta['returned']}/{meta['total']} listings | {meta['category']} | {ZONE}")
        print(meta["warning"])
        if meta["skipped"]:
            print("Skipped", meta["skipped_count"], "|", ", ".join(meta["skipped"]))
        for row in data["results"]:
            print(row["title"], row["start_date"], row["end_date"], row["span_timing"], row["event_url"], sep=" | ")
            if "opening_times" in row:
                print("Opening Times |", row["opening_times"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
