#!/usr/bin/env python3
"""Read advertised shows from Canberra Theatre Centre's public calendar."""
import html
import unicodedata
import argparse
from datetime import datetime
from html import unescape
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "Canberra Theatre Centre"
HOST = "canberratheatrecentre.com.au"
URL = f"https://{HOST}/whats-on/"
ZONE = "Australia/Sydney"
RIGHTS = "Canberra Theatre Centre. Personal non-commercial use only without written permission."
NOTE = ("Advertised dates and labels only. Full session schedules, ticket availability and "
        "update time unknown. Blank dates and unlisted categories are unknown.")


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


def clean(markup):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def fold(text):
    return plain(text)


def dates(label):
    if not label:
        return None, None
    *left, right = re.split(" [–-] ", label)
    end = datetime.strptime(right, "%d %B %Y").date()
    if not left:
        return end.isoformat(), end.isoformat()
    first, = left
    parts = first.split()
    if len(parts) == 1:
        parts.append(end.strftime("%B"))
    if len(parts) == 2:
        parts.append(str(end.year))
    start = datetime.strptime(" ".join(parts), "%d %B %Y").date()
    if start > end:
        raise ValueError("Reversed range")
    return start.isoformat(), end.isoformat()


def field(card, name):
    value, = re.findall(r'<(?:h3|div) class="show-thumb-' + name + r'">(.*?)</(?:h3|div)>', card, re.S)
    return clean(value)


def show(card):
    title = field(card, "heading")
    label = field(card, "date")
    link, = re.findall(r'href="([^"]+)" class="go-to-show"', card)
    button, = re.findall(r'class="button">([^<]+)<span class="visuallyhidden">', card)
    if (not title or not clean(button)
            or not re.fullmatch(r"https://" + re.escape(HOST) + r"/show/[\w-]+/", link)):
        raise ValueError("Changed show fields")
    start, end = dates(label)
    return dict(title=title, dates=label or None, start=start, end=end, button=clean(button),
                url=link, categories=[])


def parse(page, today):
    if ("</html>" not in page or "\ufffd" in page or
            re.search(r'rel=["\x27]next|class="pagination|/whats-on/page/|>\s*Load more', page, re.I)):
        raise ValueError("Incomplete or paged calendar")
    options = re.findall(r'<option value="whatson-([\w-]+)">(.*?)</option>', page)
    groups = re.findall(r'<ul id="whatson-([\w-]+)"[^>]*>(.*?)</ul>', page, re.S)
    keys = [key for key, _ in options]
    if (len(keys) < 2 or keys[0] != "all-categories" or len(set(keys)) != len(keys)
            or keys != [key for key, _ in groups] or len(keys) != page.count('<ul id="whatson-')):
        raise ValueError("Changed category lists")
    labels = {key: clean(name) for key, name in options}
    if not all(labels.values()):
        raise ValueError("Blank category")
    rows, skipped, seen = {}, [], set()
    for key, group in groups:
        cards = re.findall(r"<li\b[^>]*>(.*?)</li>", group, re.S)
        if (not cards and group.strip()) or len(cards) != group.count("<li") or len(cards) != group.count("</li>"):
            raise ValueError("Truncated listings")
        for index, card in enumerate(cards, 1):
            ids = re.findall(r'data-show-id="(\d+)"', card)
            if len(ids) != 1:
                skipped.append(f"{labels[key]} card {index} (unknown ID)")
                continue
            ident, = ids
            if key == "all-categories":
                if ident in seen:
                    if ident in rows:
                        skipped.append(f"{rows.pop(ident)['title']} (repeated show ID {ident})")
                    skipped.append(f"Show {ident} (duplicate card {index})")
                    continue
                seen.add(ident)
                try:
                    rows[ident] = show(card)
                except ValueError:
                    skipped.append(f"Show {ident} (unreadable card)")
            elif ident not in seen:
                skipped.append(f"{labels[key]} show {ident} (missing in main list)")
            elif ident in rows and labels[key] not in rows[ident]["categories"]:
                rows[ident]["categories"].append(labels[key])
    if not any(r["end"] for r in rows.values()):
        raise ValueError("Empty or undated calendar")
    return list(rows.values()), skipped, list(labels.values())[1:]


def read_page(url, timeout):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=timeout, max_bytes=3000000)
    if final != url:
        raise ValueError("Unexpected calendar or show redirect")
    return body.decode("utf-8")


def show_details(row, categories):
    """Use only the linked show's own heading, category tags and labelled venue."""
    page = read_page(row["url"], 5)
    if ("</html>" not in page or "\ufffd" in page
            or re.findall(r'<link rel="canonical" href="([^"]+)"', page) != [row["url"]]
            or list(map(clean, re.findall(r'<h1 class="no-margin">(.*?)</h1>', page, re.S))) != [row["title"]]):
        raise ValueError("Cannot verify show page")
    heading, = re.findall(r'<div class="show-more__content-child">\s*<h2\b[^>]*>(.*?)</h2>', page, re.S)
    first, *rest = re.split(r"<br\s*/?>", heading, flags=re.I)
    times = [clean(line) for line in rest if clean(line)]
    if any(not re.fullmatch(r"(?:1[0-2]|[1-9])(?:[.:][0-5]\d)?\s*[ap]m", t, re.I) for t in times):
        raise ValueError("Additional show dates or unrecognised synopsis lines")
    label = clean(first)
    weekday = re.match(r"^(Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday) ", label)
    start, end = dates(label[weekday.end():] if weekday else label)
    if (not start or (weekday and datetime.fromisoformat(start).strftime("%A") != weekday[1])
            or (row["start"] and (start, end) != (row["start"], row["end"]))):
        raise ValueError("Inconsistent show date")
    venues = re.findall(r'<span class="visuallyhidden">Venue: </span>([^<]+)</a>', page)
    if not row["start"]:
        row.update(dates=label, start=start, end=end, date_source_url=row["url"])
    if not row["categories"]:
        tags = re.findall(r'<a href="https://' + re.escape(HOST) +
                          r'/category/[^"]+" rel="category tag">([^<]+)</a>', page)
        labels = list(dict.fromkeys(map(clean, tags)))
        if labels and all(name in categories for name in labels):
            row.update(categories=labels, category_source_url=row["url"])
    if len(venues) == 1:
        row["venue"] = clean(venues[0])
    if len(times) == 1:
        row["advertised_time"] = times[0]


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("title", nargs="?", help="part of a show name")
    parser.add_argument("--month", metavar="YYYY-MM")
    parser.add_argument("--category", help="exact category, e.g. Comedy")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        title = fold(args.title or "")
        if any(value is not None and not plain(value) for value in (args.title, args.category)):
            raise Invalid("Enter nonblank search text")
        if args.month is not None and not re.fullmatch(r"[1-9]\d{3}-(?:0[1-9]|1[0-2])", args.month):
            raise Invalid("Use YYYY-MM for month")
        page = read_page(URL, 15)
        today = datetime.now(ZoneInfo(ZONE)).date()
        rows, skipped, categories = parse(page, today)
        note = NOTE
        if args.category and fold(args.category) not in map(fold, categories):
            raise Invalid("Choose a category from " + ", ".join(categories))
        total = len(rows)
        selected = []
        candidates = [r for r in rows if title in fold(r["title"])]
        remaining = 4

        def excluded(row):
            if args.category and row["categories"] and fold(args.category) not in map(fold, row["categories"]):
                return True
            return args.month and row["start"] and not row["start"][:7] <= args.month <= row["end"][:7]

        for row in candidates:
            if excluded(row):
                continue
            if remaining and (not row["start"] or not row["categories"] or (title and len(candidates) == 1)):
                remaining -= 1
                try:
                    show_details(row, categories)
                except (ValueError, nzfetch.FetchError) as exc:
                    note += f" Show page unverified for {row['title']}. Using listing only."
                    if isinstance(exc, nzfetch.Blocked):
                        remaining = 0
                if excluded(row):
                    continue
            if (args.month and not row["start"]) or (args.category and not row["categories"]):
                skipped.append(f'{row["title"]} ({row["button"]}, filter field unknown)')
                continue
            selected.append(row)
        if rows and not selected:
            if skipped:
                raise ValueError(f"No verified match. Skipped {len(skipped)} entries: {', '.join(skipped)}")
            raise Invalid("No matching listed show")
        if not any(r["end"] and r["end"] >= today.isoformat() for r in rows):
            note += " Old calendar. All dated shows have ended."
        meta = provenance(URL, OWNER, licence=RIGHTS)
        meta.update(total=total, returned=len(selected), categories=categories, paging_complete=True,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped, timezone=ZONE, note=note)
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"Calendar unavailable. {exc}", provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify theatre calendar. {exc}", provenance(URL, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, m["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, URL, "retrieved", m["retrieved_at"], RIGHTS)
        print(m["returned"], "of", m["total"], "readable shows", ZONE, m["note"])
        if m["partial"]:
            print("Partial results. Skipped", m["skipped_count"], *m["skipped"], sep=" | ")
        for row in data["results"]:
            print(row["title"], row["dates"] or "Dates unknown", row["button"],
                  ", ".join(row["categories"]) or "Category unknown", row["url"], sep=" | ")
            if row.get("venue") or row.get("advertised_time") or row.get("date_source_url"):
                print("  Show page", row.get("venue", "Venue unknown"),
                      row.get("advertised_time", "Time unknown"), sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
