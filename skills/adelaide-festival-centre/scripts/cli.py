#!/usr/bin/env python3
"""Read Adelaide Festival Centre listings and published performance times."""
import argparse
from datetime import date, datetime
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlencode
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page
import nzfetch

HOST = "www.adelaidefestivalcentre.com.au"
URL = "https://" + HOST + "/whats-on"
OWNER = "Adelaide Festival Centre"
ZONE = "Australia/Adelaide"
LICENCE = "Copyright Adelaide Festival Centre. Private or internal non-commercial use only under site licence."
NOTE = ("Update time unknown. Listings can include past dates. Show ranges and accessibility tags "
        "do not guarantee any individual session or ticket availability.")
SIZE = 12


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def one(pattern, body):
    values = re.findall(pattern, body, re.S)
    if len(values) != 1:
        raise ValueError("Missing or repeated listing field")
    return values[0]


def card(block):
    slug = one(r'<a\s+class="card__link"[^>]+href="' + re.escape(URL) + r'/([a-z0-9-]+)"', block)
    title = clean(one(r'<h3\s+class="card__heading">(.*?)</h3>', block))
    dates = re.findall(r'<time datetime="([0-9]{2}-[0-9]{2}-[0-9]{2})">', block)
    if len(dates) not in (1, 2) or len(dates) != block.count("<time "):
        raise ValueError("Unrecognised date range")
    start, end = [date.fromisoformat("20" + value) for value in (dates[0], dates[-1])]
    venue = clean(one(r"</time>\s*<p>(.*?)</p>", block))
    tags = re.findall(r'<button\s+[^>]*aria-label="([^"]+)"\s+data-tag>', block)
    if not title or not venue or end < start or len(tags) != block.count("data-tag>"):
        raise ValueError("Missing title, venue, date or access label")
    return dict(title=title, venue=venue, slug=slug, url=URL + "/" + slug, start_date=str(start),
                end_date=str(end), access_labels=[html.unescape(label) for label in tags])


def search(source, keyword, number):
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b[^>]*>.*?</\1>", "", source, flags=re.I | re.S)
    echoes = re.findall(r'<input[^>]*name="keywords"\s+value="([^"]*)"', page)
    if not echoes or any(html.unescape(value) != keyword for value in echoes):
        raise ValueError("Search not confirmed by website")
    if keyword and not any(shown and value == " ".join(keyword.split()) for value, shown in empty_page.read(source).field("keywords")):
        raise ValueError("Search not displayed by website")
    cards = re.findall(r"<article\b.*?</article>", page, re.S)
    counts = re.findall(r"Showing (\d+) – (\d+) of (\d+) results", clean(page))
    empty = re.findall(r"<(p|div)\b[^>]*>\s*No results were found\.?\s*</\1>", page)
    if empty:
        if (len(empty) != 1 or "<article" in page or "card__heading" in page
                or counts not in ([], [("0", "0", "0")])):
            raise ValueError("Conflicting show results")
        empty_page.check(source, region="div.no-results", notice="No results were found",
                         fields={"keywords": keyword} if keyword else None)
        if number != 1:
            raise Invalid("No matching shows on this page")
        return [], dict(total=0, page=number, next_page=None, paging_complete=True)
    (count,) = counts
    first, last, total = map(int, count)
    more = last < total
    if (first != (number - 1) * SIZE + 1 or last != min(number * SIZE, total)
            or not cards or last - first + 1 != len(cards) or page.count("<article") != len(cards)
            or more != bool(empty_page.next_page(source))):
        raise ValueError("Incomplete or unexpected result page")
    rows = [card(block) for block in cards]
    if len({r["slug"] for r in rows}) != len(rows):
        raise ValueError("Duplicate show")
    return rows, dict(total=total, page=number, next_page=number + 1 if more else None,
                      paging_complete=not more, complete=len(rows) == total)


def sessions(page, zone):
    title = clean(one(r"<h1\b[^>]*>(.*?)</h1>", page))
    if "timeOptions:" not in page and "Select a performance" not in page and 'id="dateId"' not in page:
        raise ValueError("No performance selector on this page. Check the listing link")
    total = int(one(r">(\d+) shows?</span>", page))
    schedule = empty_page.no_error(json.loads(html.unescape(one(r"timeOptions:\s*(\[.*?\]),\s*showAccessibility:", page))))
    selector = one(r'<select[^>]*id="dateId"[^>]*>(.*?)</select>', page)
    options = re.findall(r'<option value="([^"]+)"[^>]*>(.*?)</option>', selector, re.S)
    if (not title or not isinstance(schedule, list) or not schedule or len(schedule) != len(options)
            or len(options) != selector.count("<option")):
        raise ValueError("Performance dates missing or changed")
    rows = []
    for item, (value, label) in zip(schedule, options):
        day = datetime.strptime(value, "%d-%m-%Y")
        if (item["day"] != value or day.strftime("%A, %d %B %Y") != clean(label)
                or not isinstance(item["options"], list) or not item["options"]):
            raise ValueError("Unconfirmed performance date")
        for slot in item["options"]:
            local = datetime.strptime(value + " " + slot["label"], "%d-%m-%Y %I:%M%p").replace(tzinfo=zone)
            if local.utcoffset() != local.replace(fold=1).utcoffset():
                raise ValueError("Ambiguous Adelaide time")
            rows.append(dict(title=title, start=local.isoformat(timespec="minutes"), label=slot["label"]))
    if len(rows) != total or len({r["start"] for r in rows}) != total:
        raise ValueError("Incomplete or duplicate performances")
    return rows, dict(total=total, paging_complete=True, complete=True)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="action", required=True)
    listing = sub.add_parser("search", allow_abbrev=False)
    listing.add_argument("keyword", nargs="?", help="website keyword search")
    listing.add_argument("--page", type=int, default=1)
    times = sub.add_parser("sessions", allow_abbrev=False)
    times.add_argument("slug", help="show slug from a search result")
    for command in (listing, times):
        command.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        if args.action == "search":
            keyword = (args.keyword or "").strip()
            if args.page < 1 or (args.keyword is not None and not 1 <= len(keyword) <= 100):
                raise Invalid("Use a positive page number and 1–100 keyword characters")
            if args.page > 1:
                url += f"/p{args.page}"
            if keyword:
                url += "?" + urlencode({"keywords": keyword})
        else:
            if not re.fullmatch(r"[a-z0-9-]{1,180}", args.slug):
                raise Invalid("Supply the show slug from search")
            url += "/" + args.slug
        raw, _, final = nzfetch.fetch_bytes(url, timeout=15, max_bytes=2000000, allowed_hosts=[HOST], same_page=True)
        page = raw.decode("utf-8")
        if url != final or "</html>" not in page:
            raise ValueError("Unexpected redirect or truncated page")
        zone = ZoneInfo(ZONE)
        if args.action == "search":
            rows, info = search(page, keyword, args.page)
            last = max((r["end_date"] for r in rows), default=None)
        else:
            rows, info = sessions(page, zone)
            last = max(r["start"][:10] for r in rows)
        if last and last < str(datetime.now(zone).date()):
            info["warning"] = "All dates on this page have passed."
        meta = provenance(url, OWNER, licence=LICENCE)
        meta.update(info, returned=len(rows), timezone=ZONE, notice=NOTE)
        if not rows:
            meta["notice"] += " No shows listed for this search. Check the centre for current programming."
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Australia/Adelaide time zone data required", provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        if exc.status == 404:
            code = 2
        return error_envelope(code, str(exc), provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, OverflowError) as exc:
        return error_envelope(6, f"Could not verify show data: {exc}", provenance(url, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, m["source_url"], "retrieved", m["retrieved_at"], ZONE)
        print(m["licence"], m["notice"], m.get("warning", ""))
        print(m["returned"], "of", m["total"], "| next page", m.get("next_page") or "none")
        for r in data["results"]:
            if "start" in r:
                print(r["title"], r["start"], sep=" | ")
            else:
                print(r["title"], r["venue"], r["start_date"], r["end_date"],
                      ", ".join(r["access_labels"]) or "access unknown", r["slug"], r["url"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
