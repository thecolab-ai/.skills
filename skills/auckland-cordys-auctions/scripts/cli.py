#!/usr/bin/env python3
"""Read Cordy's Auckland auction calendar."""
import argparse
from datetime import date, datetime
from html import unescape
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import html
import unicodedata
import nzfetch
from source_markup import visible_html
from nztime import NZ

# The rel attribute can contain several space-separated tokens in any order.
NEXT_REL = r"""\srel\s*=\s*(?:["'](?:[^"'<>]*\s)?)?next(?=[\s"'/>])"""
HOST = "www.cordys.co.nz"
BASE = "https://" + HOST
OWNER = "Cordy's"
NOTICE = ("Calendar dates only, Pacific/Auckland. Opening hours, viewing, bidding availability "
          "and lot deadlines unknown. Calendar may include closure days.")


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


def dates(label):
    # The first date can share the second date's month and year.
    start, _, end = label.rpartition(" - ")
    if start:
        fields = start.split()
        if len(fields) in (2, 3):
            start += " " + " ".join(end.split()[len(fields):])
    parsed = []
    for value in (start or end, end):
        day = datetime.strptime(value, "%A, %d %B %Y").date()
        if day.strftime("%A") != value.split(",")[0]:
            raise ValueError("weekday mismatch")
        parsed.append(day)
    if parsed[0] > parsed[1]:
        raise ValueError("reversed range")
    return parsed


def field(card, tag, css):
    values = re.findall(fr'<{tag} class="{css}(?: [^"]*)?">([^<]+)</{tag}>', card)
    if len(values) != 1:
        return None
    return " ".join(unescape(values[0]).split()) or None


def parse(page, board, today, mentions=None):
    page = visible_html(page)
    marker = f'class="nav-link active" role="presentation" href="/auctions/{board}-auctions"'
    if (marker not in page or not page.rstrip().endswith("</html>") or "\ufffd" in page
            or re.search(NEXT_REL + r"""|pagination|[?&]page=|load more|page-link""", page, re.I)):
        raise ValueError("unverified calendar, incomplete page or pagination")
    section, = re.findall(r'<section class="hover-list">(.*?)</section>', page, re.S)
    prefix, *cards = section.split('<div class="d-md-flex auction">')
    if prefix.strip() or section.count('<div class="d-md-flex') != len(cards):
        raise ValueError("missing or changed auction list")
    records, skipped = [], []
    for position, card in enumerate(cards, 1):
        title = field(card, "h2", "card-title")
        label = field(card, "h3", "card-subtitle")
        kind = field(card, "span", "badge")
        descriptions = re.findall(r'<p class="card-text(?: [^"]*)?">(.*?)</p>', card, re.S)
        # Preserve a readable opening note even if the full description is ambiguous.
        opening = unescape(descriptions[0]).strip() if descriptions and "<" not in descriptions[0] else ""
        first_line = opening.splitlines()[0] if opening else ""
        description = opening if len(descriptions) == 1 else ""
        note = first_line if first_line.casefold().startswith("note:") else None
        links = re.findall(r'href="(/auctions/(?:[A-Za-z0-9_-]|%20)+)"', card)
        try:
            if card.count("<div") + 1 != card.count("</div>") or not (title and kind and label):
                raise ValueError("missing or ambiguous calendar fields")
            if mentions and not plain(description):
                raise ValueError("unverified auction description")
            if len(links) > 1 or ("View Auction" in card and not links):
                raise ValueError("unverified auction link")
            try:
                first, last = dates(label)
            except ValueError:
                raise ValueError("unverified date or weekday")
            if board == "upcoming" and last < today:
                raise ValueError("past date on upcoming calendar")
            if board == "previous" and first > today:
                raise ValueError("future date on previous calendar")
        except ValueError as exc:
            skipped.append(dict(position=position, title=title, date_label=label, reason=str(exc)))
            continue
        records.append(dict(title=title, auction_type=kind, date_label=label,
                            first_date=first.isoformat(), last_date=last.isoformat(),
                            sale_url=BASE + links[0] if links else None, calendar_note=note))
        if mentions:
            records[-1]["description_match"] = mentions in plain(description)
    if not records:
        raise ValueError("no verifiable dated sales on calendar")
    return records, skipped


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != expected.scheme or actual.hostname != expected.hostname
            or actual.port not in (None, 443) or actual.username is not None
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")
            or actual.query != expected.query):
        raise ValueError("Source redirected to a different page or query")
    return body.decode("utf-8", "replace")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--previous", action="store_true", help="Read the Previous Auctions page")
    parser.add_argument("--on", metavar="YYYY-MM-DD", help="NZ calendar date within the listed range")
    parser.add_argument("--query", help="Part of the sale title")
    parser.add_argument("--mentions", help="Text in upcoming calendar descriptions")
    parser.add_argument("--json", action="store_true")
    board = "previous" if "--previous" in argv else "upcoming"
    url = f"{BASE}/auctions/{board}-auctions"
    try:
        args = parser.parse_args(argv)
        query = plain(args.query)
        if args.query is not None and not query:
            raise Invalid("Enter part of a title")
        mentions = plain(args.mentions)
        if args.mentions is not None and (not mentions or args.previous):
            raise Invalid("Supply description text for the upcoming calendar only")
        if args.on is not None:
            try:
                if date.fromisoformat(args.on).isoformat() != args.on:
                    raise ValueError
            except ValueError:
                raise Invalid("Use a valid YYYY-MM-DD date")
        page = fetch_text(url, timeout=12, max_bytes=2000000, allowed_hosts={HOST})
        rows, skipped = parse(page, board, datetime.now(NZ).date(), mentions)
        matches = [r for r in rows if query in plain(r["title"])
                   and (not mentions or r["description_match"])
                   and (args.on is None or r["first_date"] <= args.on <= r["last_date"])]
        meta = provenance(url, OWNER)
        meta.update(calendar=board, timezone="Pacific/Auckland", total=len(rows) + len(skipped),
                    returned=len(matches), paging_complete=True, partial=bool(skipped),
                    skipped_count=len(skipped), skipped=skipped, notice=NOTICE)
        if mentions:
            meta["description_filter"] = args.mentions
            meta["notice"] += " Description matches only. Individual lots unverified."
        if not matches:
            return error_envelope(6 if skipped else 2, "No matching verified sale on this calendar page", meta)
        return result_envelope(matches, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        if isinstance(exc, nzfetch.UnexpectedReply):
            code = 6
        return error_envelope(code, str(exc), provenance(url, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify calendar: {exc}", provenance(url, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    else:
        print(OWNER, m["source_url"], "retrieved", m["retrieved_at"])
        if m.get("partial"):
            print("Partial calendar. Skipped", m["skipped_count"], m["skipped"])
        if "error" in data:
            print(data["error"]["message"], file=sys.stderr)
        else:
            print(m["returned"], "of", m["total"], "entries.", m["notice"])
            for row in data["results"]:
                print(row["date_label"], "|", row["auction_type"], "|", row["title"])
                if row["calendar_note"]:
                    print(" ", row["calendar_note"])
                if row["sale_url"]:
                    print(" ", row["sale_url"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
