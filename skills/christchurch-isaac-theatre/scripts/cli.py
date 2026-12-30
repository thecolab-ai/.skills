#!/usr/bin/env python3
"""Read upcoming Isaac Theatre Royal listings in Christchurch."""
import unicodedata
import argparse
from datetime import datetime, timezone
import html
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo

from provenance import provenance, error_envelope, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "isaactheatreroyal.co.nz"
URL = f"https://{HOST}/whats-on-isaac-theatre-royal"
OWNER = "Isaac Theatre Royal"
ZONE = "Pacific/Auckland"
NOTE = ("Advertised date spans only. Dates within a span may have no performances. "
        "Check the event link for sessions, changes and ticket availability.")

def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def conjunctions(text):
    return " ".join(re.sub(r"\band\b|&", " & ", text).split())


def title_matches(term, row):
    title = plain(row["title"] + " " + (row["subtitle"] or ""))
    return term in title or conjunctions(term) in conjunctions(title)


def category_text(text):
    return " ".join(plain(text).replace("/", " ").split())


def category_matches(term, category):
    label = category_text(category)
    # The filter menu and individual cards use different labels.
    aliases = {"family kids": "kids and family shows", "musical theatre": "musicals"}
    return term in label or aliases.get(term) == label


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def markup_text(fragment):
    text = re.sub(r"<br\s*/?>", " ", fragment)
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", text)).split())


def field(fragment, name):
    return " ".join(filter(None, (markup_text(value) for value in re.findall(
        rf'<(?:h[13]|p|div)\b[^>]*class="custom-visual-card__{name}"[^>]*>(.*?)</(?:h[13]|p|div)>',
        fragment, re.S))))


def calendar_day(ms):
    if not re.fullmatch(r"[0-9]{13}", ms) or int(ms) % 86400000:
        raise ValueError("unexpected date encoding")
    return datetime.fromtimestamp(int(ms) // 1000, timezone.utc).date()


def display(day, year=True):
    return f"{day:%A} {day.day} {day:%B}" + (f" {day.year}" if year else "")


def listing(fragment, title):
    opening, body = fragment.split(">", 1)
    attrs = dict(re.findall(r'data-([\w-]+)="([^"]*)"', opening))
    start = calendar_day(attrs["start-date"])
    end = calendar_day(attrs["end-date"])
    venue = markup_text(attrs["location"])
    category = markup_text(attrs.get("category", ""))
    if "\ufffd" in category:
        category = ""
    label = field(body, "upcoming-date")
    if end < start or not title or not venue or not label or "\ufffd" in body + venue:
        raise ValueError("missing title, venue or invalid dates")
    text, = re.findall(r'class="custom-visual-card__text"[^>]*>(.*?)</button>', body, re.S)
    url, = re.findall(r'<a\b[^>]*href="([^"]+)"', text)
    if not url.startswith(f"https://{HOST}/") or not url.split("/", 3)[-1][:1].isalnum():
        raise ValueError("unrecognised event link")
    summary = text.split('class="custom-visual-card__summary"', 1)[1].split(">", 1)[1]
    subtitle = markup_text(summary.split("<a ", 1)[0])
    expected = display(end)
    if start != end:
        expected = f"{display(start, start.year != end.year)} - {expected}"
    warning = None
    if label != expected:
        warning = f"Displayed date differs from calendar for listing fields ({expected}). Verify with theatre."
    return dict(title=title, subtitle=subtitle or None, venue=venue, category=category or None,
                notice=field(body, "released") or None,
                start_date=start.isoformat(), end_date=end.isoformat(), date_label=label,
                date_warning=warning, event_url=html.unescape(url))


def has_next(page):
    # HTML link relations are case-insensitive, space-separated tokens.
    relations = re.findall(r"""\srel\s*=\s*("[^"]*"|'[^']*'|[^\s>]+)""", page, re.I)
    return any("next" in value.strip("\"'").casefold().split() for value in relations)


def parse(page, now):
    if has_next(page) or re.search(r'class="[^"]*(?:load-more|pagination)[^"]*"',
                                  page.replace("swiper-pagination", "").replace("hero-slider__pagination", ""), re.I):
        raise ValueError("Possible additional page")
    section, = re.findall(r'<section class="custom-visual-cards-wrapper">(.*?)</section>', page, re.S)
    cards = re.split(r'<div class="custom-visual-card"', section)[1:]
    if not cards:
        raise ValueError("No verifiable programme cards")
    if section.count('data-start-date=') > len(cards) or section.count('__upcoming-date"') > len(cards):
        raise ValueError("Unrecognised listings")
    today = now.astimezone(ZoneInfo(ZONE)).date().isoformat()
    rows, skipped = [], []
    expired = 0
    for index, card in enumerate(cards, 1):
        title = field(card, "title")
        try:
            row = listing(card, title)
        except (ValueError, KeyError, IndexError):
            skipped.append(f'#{index} {title or "(untitled)"}')
            continue
        if row["end_date"] < today:
            expired += 1
        else:
            rows.append(row)
    if not rows:
        raise ValueError("No verifiable upcoming listings. Programme may be stale or incomplete.")
    meta = provenance(URL, OWNER)
    meta.update(total=len(rows), listed=len(cards), expired=expired, local_date=today, time_zone=ZONE,
                partial=bool(skipped), skipped=skipped, skipped_count=len(skipped), paging_complete=True,
                programme_updated=None, note=NOTE)
    return rows, meta


def lookup(argv, now=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--search", help="Case-insensitive text in a title or subtitle")
    parser.add_argument("--category", help="Text in the programme category, e.g. ballet")
    parser.add_argument("--month", metavar="YYYY-MM", help="Include runs overlapping this month")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = plain(args.search)
        category = category_text(args.category)
        if args.category is not None and not category:
            raise Invalid("Enter nonblank category text")
        if args.search is not None and not term:
            raise Invalid("Enter nonblank search text")
        if args.month is not None and not re.fullmatch(r"20[0-9]{2}-(0[1-9]|1[0-2])", args.month):
            raise Invalid("Enter a month as YYYY-MM")
        body, _, final_url = nzfetch.fetch_bytes(URL, allowed_hosts={HOST}, max_bytes=2_000_000,
                                                 timeout=20, expect_json=False)
        if final_url != URL:
            raise ValueError("Unexpected programme redirect")
        rows, meta = parse(body.decode("utf-8", "replace"), now or datetime.now(ZoneInfo(ZONE)))
        if category:
            meta["skipped"].extend(f'{r["title"]} (missing category)' for r in rows
                                   if not category_text(r["category"]))
            meta.update(skipped_count=len(meta["skipped"]), partial=bool(meta["skipped"]))
        matches = [r for r in rows if title_matches(term, r)
                   and category_matches(category, r["category"])
                   and (not args.month or r["start_date"][:7] <= args.month <= r["end_date"][:7])]
        if rows and not matches:
            if meta["partial"]:
                return error_envelope(6, "No verified match in partial programme", meta)
            return error_envelope(2, "No matching upcoming listings. Try without filters.", meta)
        meta["returned"] = len(matches)
        return result_envelope(matches, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify programme. {exc}", provenance(URL, OWNER))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, file=sys.stderr)
    else:
        meta = data["meta"]
        print(OWNER, URL)
        print("Programme update unknown | retrieved {retrieved_at} | {time_zone} {local_date}".format(**meta))
        print("{returned} of {total} upcoming | {listed} listed, {expired} past | single page".format(**meta))
        print(meta["note"])
        if meta["partial"]:
            print("Partial. Skipped", meta["skipped_count"], *meta["skipped"])
        for row in data["results"]:
            print(" | ".join(filter(None, (row[k] for k in (
                "date_label", "date_warning", "title", "subtitle", "venue", "category", "notice", "event_url")))))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
