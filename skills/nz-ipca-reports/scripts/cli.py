#!/usr/bin/env python3
"""Read one year-index page of NZ IPCA independent investigation reports."""
import argparse
from collections import Counter
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

HOST = "www.ipca.govt.nz"
BASE = "https://" + HOST
OWNER = "Independent Police Conduct Authority"
NOTE = ("Title search covers only the requested page. Publication dates may differ from incident dates. "
        "Update time and full findings unknown. Check the linked report.")
SIZE = 10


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


def same_request(url, final):
    expected, actual = urlsplit(url), urlsplit(final)
    return (actual.scheme == expected.scheme and actual.netloc == expected.netloc
            and actual.path.removesuffix("/") == expected.path.removesuffix("/")
            and parse_qs(actual.query, keep_blank_values=True) == parse_qs(expected.query, keep_blank_values=True))


def fetch_text(url, **options):
    raw, _, final = nzfetch.fetch_bytes(url, expect_json=False, **options)
    if not same_request(url, final):
        raise ValueError("Unexpected destination for requested page")
    return raw.decode("utf-8")


def require(ok):
    if not ok:
        raise ValueError("Unexpected IPCA report list")


def clean(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def path(year):
    return f"/Site/publications-and-media/{year}-reports-on-investigations/"


def report(chunk, year, today):
    require("\ufffd" not in chunk)
    (url, title), = re.findall(r'<div class=" MoSTDocumentListHeading"><a href="([^"]+)">(.*?)</a>',
                               chunk, re.S)
    require(re.fullmatch(path(year) + r"[A-Za-z0-9_-]+\.aspx", url) and clean(title))
    printed, = re.findall(r'<p class=" MoSTDocumentListDate">([^<]+)</p>', chunk)
    day = datetime.strptime(clean(printed), "%d %B %Y").date()
    require(day.year == year and day <= today)
    files = re.findall(r'<a href="(/download/\d+/[^"/?#]+\.pdf)"[^>]*>([^<]+)</a>', chunk, re.I)
    # Some cards repeat the same PDF link around a file size.
    pdf, = {href for href, _ in files}
    label, = [clean(text) for _, text in files if clean(text) == clean(title)
              or clean(text).casefold() in {"public report", "public summary report", "final report"}]
    require("\\" not in pdf)
    media = {href for href, text in re.findall(r'<a href="([^"]+)"[^>]*>([^<]+)</a>', chunk)
             if clean(text).casefold() == "media statement"
             and re.fullmatch(rf"/Site/publications-and-media/{year}-media-releases/[A-Za-z0-9_-]+\.aspx", href)}
    return dict(title=clean(title), published=day.isoformat(), url=BASE + url,
                document_label=label, document_url=BASE + html.unescape(pdf),
                media_statement_url=BASE + media.pop() if len(media) == 1 else None)


def parse(doc, year, page):
    doc = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", doc, flags=re.I | re.S)
    require(doc.rstrip().endswith("</html>"))
    require(f"<h1>Reports on independent investigations {year}</h1>" in doc)
    _, body = doc.split('<div class="MoSTDocumentList">')
    cards, pager = body.split('<div class="MoSTFormLayout MoSTPages">')
    links, = re.findall(r'<p>([^<]*<span[^\n]*?MoSTPage[^\n]*?)</p>', pager)
    active, = re.findall(r'<span class="MoSTPage">(\d+)</span>', links)
    labels = clean(links).split()
    pages = len(labels)
    require(int(active) == page <= pages and labels == [str(i + 1) for i in range(pages)])
    require(re.findall(r'<a href="([^"]+)">(\d+)</a>', links) ==
            [(path(year) + "?PAGE=" + str(i - 1), str(i)) for i in range(1, pages + 1) if i != page])
    chunks = cards.split('<div class="MoSTDocumentListRow ')[1:]
    require(0 < len(chunks) <= SIZE and (page == pages or len(chunks) == SIZE))
    require(cards.count("MoSTDocumentListHeading") <= len(chunks))
    candidates, link_counts = [], Counter()
    today = datetime.now(NZ).date()
    for chunk in chunks:
        try:
            row = report(chunk, year, today)
        except ValueError:
            row = None
        else:
            link_counts.update((row["url"], row["document_url"]))
        candidates.append(row)
    rows, skipped = [], []
    for number, (chunk, row) in enumerate(zip(chunks, candidates), 1):
        if row is None or link_counts[row["url"]] != 1 or link_counts[row["document_url"]] != 1:
            heading = re.search(r'<a href="[^"]+">(.*?)</a>', chunk.split("MoSTDocumentListContent")[0], re.S)
            skipped.append(f"entry {number}: " + (clean(heading[1]) if heading else "unknown title"))
            continue
        rows.append(row)
    require(rows)
    note = NOTE
    if any(a["published"] < b["published"] for a, b in zip(rows, rows[1:])):
        note += " Publication dates are out of order on this page."
    complete = pages == 1 and not skipped
    return rows, dict(year=year, page=page, pages=pages, page_count=len(chunks),
                      total=len(chunks) if pages == 1 else None, next_page=page + 1 if page < pages else None,
                      skipped=skipped, skipped_count=len(skipped),
                      partial=not complete, paging_complete=complete, note=note)


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("year", type=int, help="Publication year from 2021")
    parser.add_argument("--page", type=int, default=1, help="Start at page 1")
    parser.add_argument("--title", help="Case-insensitive title substring on this page")
    parser.add_argument("--json", action="store_true")
    url = BASE + path(2026)
    try:
        args = parser.parse_args(argv)
        if not 2021 <= args.year <= datetime.now(NZ).year or not 1 <= args.page <= 100:
            raise Invalid("Choose a year from 2021 through the current NZ year and page 1 to 100.")
        if args.title is not None and not plain(args.title):
            raise Invalid("Use nonblank title words.")
        url = BASE + path(args.year)
        if args.page > 1:
            url += "?PAGE=" + str(args.page - 1)
        doc = fetch_text(url, allowed_hosts={HOST}, timeout=15, max_bytes=500_000)
        rows, info = parse(doc, args.year, args.page)
        term = plain((args.title or ""))
        matches = [r for r in rows if term in plain(r["title"])]
        meta = provenance(url, OWNER, licence="© IPCA. No open licence found.",
                          latest_data=max(row["published"] for row in rows))
        meta.update(info, returned=len(matches))
        if not matches and info["skipped"]:
            return error_envelope(6, "Incomplete report list. Skipped: " + ", ".join(info["skipped"]), meta)
        if not matches:
            return error_envelope(2, "No title matches on this page.", meta)
        return result_envelope(matches, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"Network error accessing IPCA: {exc}", provenance(url, OWNER),
                              retry_after=exc.retry_after)
    except ValueError:
        return error_envelope(6, "Unverified IPCA year, paging, dates or document links.", provenance(url, OWNER))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    out = run(argv)
    if "--json" in argv:
        print(json.dumps(out, ensure_ascii=False))
    elif "error" in out:
        print(out["error"]["message"], file=sys.stderr)
    else:
        m = out["meta"]
        print(OWNER, m["source_url"], "retrieved", m["retrieved_at"])
        print(f"Page {m['page']}/{m['pages']}, {m['returned']} matches in {m['page_count']} entries, "
              f"year total {m['total'] if m['total'] is not None else 'unknown'}, next page {m['next_page'] or 'none'}")
        print(m["note"])
        if m["skipped"]:
            print("Skipped", m["skipped_count"], *m["skipped"])
        for row in out["results"]:
            print(row["published"], row["title"], row["url"], sep=" | ")
            print(row["document_label"], row["document_url"])
            if row["media_statement_url"]:
                print("Media statement", row["media_statement_url"])
    return out.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
