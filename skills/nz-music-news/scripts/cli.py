#!/usr/bin/env python3
"""List published Muzic.NZ release or tour headlines on one archive page."""
import unicodedata
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page
import nzfetch

from nztime import NZ

OWNER = "Muzic.NZ"
HOST = "www.muzic.nz"
URL = "https://www.muzic.nz/news-category/"
SECTIONS = {"release": "Release News", "ontour": "On Tour News"}
WARNING = ("One moving archive page. Publication dates only. Release and concert dates "
           "and availability unknown. Check the linked stories for changes.")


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


def clean(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", value)).split())


def fold(value):
    return " ".join(re.findall(r"\w+", plain(value)))


def page_url(section, page):
    return URL + section + "/" + (f"page/{page}/" if page > 1 else "")


def parse(text, section, page):
    if "</html>" not in text or "\ufffd" in text:
        raise ValueError("Incomplete HTML")
    main, = re.findall(r"<main\b[^>]*>(.*?)</main>", text, re.S)
    if f">{SECTIONS[section]}</h3>" not in main:
        raise ValueError("Unexpected news section")
    paging, = re.findall(r'data-page="(\d+)" data-max-pages="(\d+)" data-start="(\d+)" data-end="(\d+)"', main)
    current, pages, start, end = map(int, paging)
    if current == page and pages == start == end == 0 and page > 1 and main.count("<h3 ") == 1:
        raise Invalid("No records on this archive page. Check page 1 for the current range.")
    empty = page == 1 and pages == start == end == 0 and main.count("<h3 ") == 1
    if empty:
        empty_page.check(text, region=main)
    if current != page or (not empty and (not 1 <= page <= pages or not 1 <= start <= end
                                        or (page == 1) != (start == 1))):
        raise ValueError("Invalid archive page range")
    for rel, number in (("canonical", page), ("prev", page - 1), ("next", page + 1)):
        links = re.findall(fr'<link rel="{rel}" href="([^"]+)"', text)
        # WordPress advertises another page even after the last visible grid.
        if rel == "next" and page == pages and links == [page_url(section, number)]:
            continue
        if links != ([page_url(section, number)] if rel == "canonical" or 1 <= number <= pages else []):
            raise ValueError("Archive pagination mismatch")
    rows = []
    for url, card in re.findall(r'<a href="(https://www\.muzic\.nz/news/[^"]+)"[^>]*>(.*?)</a>', main, re.S):
        if not re.fullmatch(r"https://www\.muzic\.nz/news/[\w%-]+/", url):
            raise ValueError("Unexpected story link")
        stamp, = re.findall(r'<div class="[^"]*brxe-text-basic">([^<]+)</div>', card)
        title, = re.findall(r'<h3 class="[^"]*brxe-heading">(.*?)</h3>', card, re.S)
        published = datetime.strptime(stamp, "%d %B %Y").date()
        if not clean(title) or published > datetime.now(NZ).date():
            raise ValueError("Missing headline or future news date")
        rows.append(dict(headline=clean(title), published=published.isoformat(), url=url))
    if (len(rows) != (0 if empty else end - start + 1) or len(rows) != len({r["url"] for r in rows})
            or len(rows) != main.count("<h3 ") - 1):
        raise ValueError("Missing or repeated stories")
    if any(a["published"] < b["published"] for a, b in zip(rows, rows[1:])):
        raise ValueError("News order changed")
    return pages, start, end, rows


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("section", choices=SECTIONS)
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--query", help="Headline fragment on this page only")
    parser.add_argument("--json", action="store_true")
    url, retry = URL, None
    try:
        args = parser.parse_args(argv)
        if not 1 <= args.page <= 99999 or (args.query is not None and not fold(args.query)):
            raise Invalid("Supply a positive page up to 99999 and a non-empty headline filter")
        url = page_url(args.section, args.page)
        raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=18, max_bytes=800000, same_page=True)
        if final != url:
            raise ValueError("Unexpected archive redirect")
        pages, start, end, rows = parse(raw.decode("utf-8"), args.section, args.page)
        selected = [r for r in rows if not args.query or fold(args.query) in fold(r["headline"])]
        if rows and not selected:
            raise Invalid(f"No matching headline on page {args.page} of {pages}. Other pages unchecked.")
        newest = rows[0]["published"] if rows else None
        warning = WARNING
        if not rows:
            warning += " No stories listed in this archive."
        if newest and (datetime.now(NZ).date() - datetime.fromisoformat(newest).date()).days > 14:
            warning += " Historical page. Newest item over 14 days old."
        meta = provenance(url, OWNER, licence="Copyright respective owners", latest_data=newest)
        meta.update(page=args.page, pages=pages, first=start, last=end, page_total=len(rows),
                    total=end if args.page == pages or not rows else None,
                    returned=len(selected), next_page=args.page + 1 if args.page < pages else None,
                    paging_complete=pages <= 1, warning=warning)
        return result_envelope(selected, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = str(exc), exc.retry_after
    except (ValueError, KeyError, TypeError) as exc:
        code, message = 6, f"Cannot verify Muzic.NZ archive: {exc}"
    return error_envelope(code, message, provenance(url, OWNER), retry_after=retry)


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
        print("{returned} of {page_total} on page {page} of {pages} | next {next_page} | {warning}".format(**meta))
        for row in data["results"]:
            print(row["published"], row["headline"], row["url"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
