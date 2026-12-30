#!/usr/bin/env python3
"""Read NSW board and committee vacancy advertisements."""
import unicodedata
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qsl, urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "boards.nsw.gov.au"
DETAIL_LINK = r'href="(https://boards\.nsw\.gov\.au/vacancies/view/\d+)"'
URL = "https://" + HOST + "/"
OWNER = "The Cabinet Office, New South Wales"
RIGHTS = "© State of New South Wales The Cabinet Office. CC BY 4.0 with exceptions. Extracted and reformatted."
ZONE = "Australia/Sydney"
NOTE = ("Counts are advertisements. One can cover multiple positions or expressions of interest. "
        "Listing date is the date shown with the ad. Closing times assume Sydney local time. "
        "Check the linked notice for the deadline, eligibility and amendments.")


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


def conjunctions(text):
    # Keep the conjunction distinct from letters inside names like Land.
    return " ".join(re.sub(r"\band\b|&", " & ", text).split())


def contains(term, value):
    label = plain(value)
    return term in label or conjunctions(term) in conjunctions(label)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def required(pattern, text):
    match = re.search(pattern, text, re.S)
    if not match or not clean(match[1]):
        raise ValueError("Missing vacancy field")
    return match[1]


def tags(card, label):
    field = required(r"<dt>\s*" + label + r"\s*</dt>\s*<dd>(.*?)</dd>", card)
    values = [clean(x) for x in re.findall(r'<span class="nsw-tag">(.*?)</span>', field, re.S)]
    if not all(values) or " ".join(values) != clean(field):
        raise ValueError("Changed " + label)
    return values


def parse_card(card, now):
    agency = clean(required(r'class="nsw-list-item__label">(.*?)</div>', card))
    listed = clean(required(r'class="nsw-list-item__info">(.*?)</div>', card))
    heading = required(r'class="nsw-list-item__title">(.*?)</div>', card)
    copy = re.search(r'class="nsw-list-item__copy">(.*?)</div>', card, re.S)
    excerpt = clean(copy[1]) if copy else None
    url = required(DETAIL_LINK, heading)
    raw = clean(required(r"<dt>\s*Closing date\s*</dt>\s*<dd>(.*?)</dd>", card))
    published = datetime.strptime(listed, "%B %d, %Y").date()
    closing = datetime.strptime(raw, "%B %d, %Y %I:%M%p").replace(tzinfo=ZoneInfo(ZONE))
    if published > now.date() or closing <= now or "\ufffd" in card:
        raise ValueError("Expired, future-dated or unreadable ad")
    return dict(title=clean(heading), url=url, agency=agency, listed=published.isoformat(),
                closes=closing.isoformat(), closing_label=raw, regions=tags(card, "Region"),
                interests=tags(card, "Areas of interest"), excerpt=excerpt or None)


def read_page(url):
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=1_200_000)
    target = urlsplit(final)
    # The published /home?start=N link redirects to /?start=N.
    if (target.scheme != "https" or target.netloc.lower() != HOST or target.path not in ("/", "/home", "/home/")
            or parse_qsl(target.query, keep_blank_values=True, strict_parsing=True)
            != parse_qsl(urlsplit(url).query)):
        raise ValueError("Vacancy register redirect changed the page or filters")
    return raw.decode("utf-8", "replace")


def register(now):
    rows, skipped, seen = [], [], set()
    offset, total, url = 0, None, URL
    for page in range(1, 11):
        text = read_page(url)
        text = re.sub(r"<!--.*?-->|<script\b[^>]*>.*?</script>", "", text, flags=re.I | re.S)
        counts = re.findall(r"Showing (\d+) - (\d+) of (\d+) vacanc(?:y|ies)\b", text)
        if text.count("</html>") != 1:
            raise ValueError("Incomplete vacancy page")
        if "There are no active vacancies currently listed" in text:
            listing = re.search(r'<h2>List of vacancies</h2>.*?(<div id="filter-result".*?)</main>', text, re.S)
            main = re.findall(r"<main\b[^>]*>", text, re.I)
            if (page != 1 or counts or not listing or '<p class="nsw-h5">No vacancies</p>' not in listing[1]
                    or '<div class="nsw-in-page-alert__content">' not in listing[1]
                    or len(main) != 1 or re.search(r"\shidden\b|display\s*:\s*none|visibility\s*:\s*hidden",
                                                    main[0] + listing[1], re.I)
                    or clean(listing[1]) != "info No vacancies There are no active vacancies currently listed"
                    or re.search(r"""nsw-list-item|/vacancies/view/|[?&]start=|rel\s*=\s*['"]?next\b|>Next<"""
                                 r"""|unable to load|unavailable|maintenance|<dl\b|<template\b""", text, re.I)):
                raise ValueError("Unverified empty vacancy register")
            return [], [], page
        if len(counts) != 1:
            raise ValueError("Missing or conflicting vacancy count")
        first, end, size = map(int, counts[0])
        cards = text.split('<div class="nsw-list-item">')[1:]
        if (first != offset + 1 or not first <= end <= size or len(cards) != end - offset
                or total not in (None, size)):
            raise ValueError("Inconsistent vacancy counts")
        total = size
        for position, card in enumerate(cards, first):
            # A skipped ad can still expose a repeated page.
            card = card.split("</dl>")[0]
            links = set(re.findall(DETAIL_LINK, card))
            if seen & links:
                raise ValueError("Repeated vacancy URL")
            seen.update(links)
            try:
                row = parse_card(card, now)
            except ValueError as exc:
                title = re.search(r'class="nsw-list-item__title">(.*?)</div>', card, re.S)
                skipped.append(dict(position=position, title=clean(title[1]) if title else None, reason=str(exc)))
                continue
            rows.append(row)
        if end == total:
            if not rows or '>Next</span>' in text:
                raise ValueError("No verifiable listings or unexpected next page")
            return rows, skipped, page
        if f'href="/home?start={end}"' not in text:
            raise ValueError("Missing page link")
        offset, url = end, URL + f"home?start={end}"
    raise ValueError("More than ten pages")


def lookup(argv, now=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--search", help="part of advertised title")
    parser.add_argument("--agency", help="part of the advertised agency label")
    parser.add_argument("--interest", help="part of an area of interest tag")
    parser.add_argument("--region", help="full region label")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        for arg in (args.search, args.region, args.agency, args.interest):
            if arg is not None and not plain(arg):
                raise Invalid("Blank filter")
        rows, skipped, pages = register(now or datetime.now(ZoneInfo(ZONE)))
        term = plain(args.search)
        region = conjunctions(plain(args.region))
        agency, interest = plain(args.agency), plain(args.interest)
        selected = [r for r in rows if contains(term, r["title"])
                    and contains(agency, r["agency"])
                    and (not interest or any(contains(interest, v) for v in r["interests"]))
                    and (not region or any(region == conjunctions(plain(v)) for v in r["regions"]))]
        meta = provenance(URL, OWNER, licence=RIGHTS, latest_data=max((r["listed"] for r in rows), default=None))
        meta.update(total=len(rows) + len(skipped), returned=len(selected), pages=pages, paging_complete=True,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped, note=NOTE, timezone=ZONE)
        if not rows:
            meta["note"] = "No vacancies listed. Check with the boards office. " + NOTE
        elif not selected:
            return error_envelope(6 if skipped else 2, "No verified match in partial register" if skipped
                                  else "Unknown region or no matching advertisement", meta)
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Australia/Sydney time zone", provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        message = str(exc)
        if code == 4:
            message += " Access may require an Australian connection."
        return error_envelope(code, message, provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify NSW board vacancies: {exc}", provenance(URL, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], m.get("skipped", ""), file=sys.stderr)
    else:
        print(RIGHTS, URL, "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "ads across", m["pages"], "pages | latest listing", m.get("latest_data", "unknown"))
        print(m["note"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], m["skipped"])
        for r in data["results"]:
            print(r["title"], r["agency"], r["url"], sep=" | ")
            if r["excerpt"]:
                print("Listing excerpt |", r["excerpt"])
            print("Listed", r["listed"], "| closes", r["closes"], "| regions", ", ".join(r["regions"]),
                  "| interests", ", ".join(r["interests"]))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
