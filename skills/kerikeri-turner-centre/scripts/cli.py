#!/usr/bin/env python3
"""Read advertised performances at the Turner Centre, Kerikeri."""
import argparse
from datetime import date, datetime
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import unicodedata
from nztime import NZ
import nzfetch

URL = "https://www.turnercentre.co.nz/upcoming-events/"
OWNER = "Turner Centre"
LICENCE = "Turner Centre listings. No open licence identified."
WARNING = ("Visible event cards only. Embedded event data can disagree on times and prices. "
           "Confirm with the venue. Availability, final fees and cancellations unknown.")


def plain(text, *, literal_colons=False):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    if not literal_colons:
        text = text.replace(":", " ")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


# HTML rel is a space-separated list, e.g. rel="nofollow next".
NEXT_LINK = re.compile(r"""\srel\s*=\s*(?:["'](?:[^"'>]*\s)?)?next(?=[\s"'/>])""", re.I)
PAGING_CLASS = re.compile(
    r"""\sclass\s*=\s*(?:["'](?:[^"'>]*\s)?)?mec-(?:load-more|pagination|next-page)""", re.I)


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def field(card, name):
    block, = re.findall(r'<div class="mec-' + name + r'">(.*?)</div>', card, re.S)
    value = clean(block)
    if not value:
        raise ValueError("Blank field")
    return value


def event(card, today):
    if "\ufffd" in html.unescape(card) or re.search(r"<(?:s|strike|del)\b|line-through", card, re.I):
        raise ValueError("Unreadable or struck-out details")
    (href, label), = re.findall(r'<h3 class="mec-event-title"><a [^>]*href="([^"]+)"[^>]*>(.*?)</a>', card, re.S)
    title = clean(label)
    url = html.unescape(href)
    link = re.fullmatch(r"https://www\.(?:turnercentre|iticket)\.co\.nz/events/[a-zA-Z0-9_/-]+"
                        r"\?occurrence=(\d{4}-\d{2}-\d{2})", url)
    detail, = re.findall(r'<a class="mec-booking-button"[^>]*href="([^"]+)"', card)
    if not title or not link or html.unescape(detail) != url:
        raise ValueError("Bad title or link")
    day = date.fromisoformat(link[1])
    printed = field(card, "date-details")
    if printed not in {day.strftime("%a %d %b %Y"), day.strftime(f"%a {day.day} %b %Y")}:
        raise ValueError("Inconsistent date")
    times = field(card, "time-details")
    clocks = times.split(" - ")
    if len(clocks) > 2 or any(not re.fullmatch(r"(?:[1-9]|1[0-2]):[0-5]\d [ap]m", t) for t in clocks):
        raise ValueError("Malformed event time")
    venue = field(card, "venue-details")
    description = field(card, "event-description")
    price, = re.findall(r'<div class="mec-event-description">\s*<strong>(.*?)</strong>\s*<br\s*/?>', card, re.S)
    price = clean(price)
    if price.casefold() != "free entry" and (not re.search(r"\$[0-9]", price)
                                              or re.search(r"\$(?![0-9])", price)):
        raise ValueError("Unrecognised admission")
    if clean(card) != " ".join([title, description, printed, times, venue, "View Detail"]):
        raise ValueError("Additional card text")
    return dict(title=title, date=day.isoformat(), date_passed=day < today,
                start=clocks[0], end=clocks[1] if len(clocks) == 2 else None,
                venue=venue, admission=price, note=description[len(price):].strip() or None, url=url)


def parse(page, today):
    if "</html>" not in page or NEXT_LINK.search(page) or PAGING_CLASS.search(page):
        raise ValueError("Unverified listing or pagination")
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b[^>]*>.*?</\1>", "", page, flags=re.I | re.S)
    empty = re.search(r'<div class="mec-skin-list-events-container"[^>]*>\s*</div>\s*'
                      r'<div class="mec-skin-list-no-events-container"[^>]*>\s*No event found!\s*</div>', page)
    if (empty and not re.search(r"hidden\b|display\s*:\s*none|visibility\s*:\s*hidden", empty[0], re.I)
            and not re.search(r"service unavailable|unable to load|failed to load|under maintenance", page, re.I)
            and page.count("mec-skin-list-no-events-container") == 1
            and page.count('class="mec-skin-list-events-container"') == 1
            and not re.search(r"<article|mec-event-title|data-event-id", page)):
        return [], dict(latest_data=None, local_date=today.isoformat(), total=0, skipped=[], skipped_count=0,
                        partial=False, paging_complete=True, currency="NZD", timezone="Pacific/Auckland",
                        warning="No events listed. Ticket availability unknown. " + WARNING)
    block, = re.findall(r'<div class="mec-skin-list-events-container".*?>'
                        r'(.*?)<div class="mec-skin-list-no-events-container mec-util-hidden"', page, re.S)
    cards = re.findall(r'<article\b([^>]*)>(.*?)</article>', block, re.S)
    if (not cards or len(cards) != block.count("<article") or len(cards) != page.count("</article>")
            or block.count("mec-event-title") != sum(card.count("mec-event-title") for _, card in cards)):
        raise ValueError("Incomplete cards")
    skipped, seen = set(), {}
    for i, (attrs, card) in enumerate(cards, 1):
        try:
            if not re.fullmatch(r' class="mec-event-article(?:\s[^"]*)?"', attrs):
                raise ValueError("Unrecognised event card")
            row = event(card, today)
        except ValueError:
            skipped.add(i)
            continue
        first, original = seen.setdefault(row["url"], (i, row))
        if first != i:
            skipped.add(i)
            if row != original:
                skipped.add(first)
    rows = [row for i, row in seen.values() if i not in skipped]
    if not rows:
        raise ValueError("No verifiable listings")
    names = []
    for i in sorted(skipped):
        name = re.search(r"<h3\b[^>]*>(.*?)</h3>", cards[i - 1][1], re.S)
        names.append(f"Card {i}" + (": " + clean(name[1]) if name else ""))
    return rows, dict(latest_data=max(r["date"] for r in rows), local_date=today.isoformat(),
                      total=len(cards), skipped=names, skipped_count=len(skipped), partial=bool(skipped),
                      paging_complete=True, warning=WARNING, currency="NZD", timezone="Pacific/Auckland")


def fetch():
    raw, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={"www.turnercentre.co.nz"},
                                        timeout=16, max_bytes=2_000_000)
    if final.split("#", 1)[0].removesuffix("/") != URL.removesuffix("/"):
        raise ValueError("Redirected away from the requested page")
    return raw.decode("utf-8", "replace")


def lookup(args):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--title", help="Part of the listed title")
    parser.add_argument("--date", help="Local event date YYYY-MM-DD")
    parser.add_argument("--json", action="store_true")
    try:
        opts = parser.parse_args(args)
        # A colon by itself used to find every title containing a subtitle.
        literal_colons = opts.title is not None and not plain(opts.title)
        term = plain(opts.title, literal_colons=literal_colons)
        if opts.title is not None and not term:
            raise Invalid("Supply a non-empty title")
        if opts.date is not None:
            try:
                if date.fromisoformat(opts.date).isoformat() != opts.date:
                    raise ValueError
            except ValueError:
                raise Invalid("Expected local date YYYY-MM-DD") from None
        page = fetch()
        rows, info = parse(page, datetime.now(NZ).date())
        meta = dict(provenance(URL, OWNER, licence=LICENCE), **info)
        matches = [r for r in rows if term in plain(r["title"], literal_colons=literal_colons)
                   and (not opts.date or r["date"] == opts.date)]
        meta["returned"] = len(matches)
        if rows and not matches:
            return error_envelope(6 if info["partial"] else 2, "No verified match on the visible event list", meta)
        return result_envelope(matches, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(URL, OWNER, licence=LICENCE), retry_after=exc.retry_after)
    except ValueError:
        code, message = 6, "Cannot verify Turner Centre event cards or paging"
    return error_envelope(code, message, provenance(URL, OWNER, licence=LICENCE))


def main(args):
    data = lookup(args)
    meta = data["meta"]
    if "--json" in args:
        print(json.dumps(data, ensure_ascii=False))
    else:
        print("{publisher} | {source_url} | retrieved {retrieved_at}".format(**meta))
        if meta.get("partial"):
            print(f"Partial. Skipped {meta['skipped_count']}:", ", ".join(meta["skipped"]))
        if "error" in data:
            print(data["error"]["message"], file=sys.stderr)
        else:
            print("{returned} of {total} cards on one page | {timezone} | NZD | today {local_date}".format(**meta))
            print(meta["warning"])
            for row in data["results"]:
                print(row["date"], "(date passed)" if row["date_passed"] else "", row["title"], "|", row["venue"])
                print(row["start"], "-", row["end"] or "end unknown", "|", row["admission"])
                if row["note"]:
                    print(row["note"])
                print(row["url"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
