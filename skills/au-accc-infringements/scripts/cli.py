#!/usr/bin/env python3
"""Read ACCC infringement notice search results or a published entry."""
import argparse
import html
from html.parser import HTMLParser
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

OWNER = "Australian Competition and Consumer Commission"
HOST = "www.accc.gov.au"
ROOT = "https://" + HOST
PATH = "/public-registers/infringement-notices-register"
SOURCE = ROOT + PATH
SEARCH = ROOT + "/public-registers/browse-public-registers"
CREDIT = "Based on ACCC data © Commonwealth of Australia"
WARNING = ("Dates refer to payment. Search hits can mention third parties. "
           "Keep separate entries and grouped notice numbers. Do not infer liability or current standing.")
SLUG = r"[a-z0-9][a-z0-9-]{0,254}"
SIZE = 20
CARD = re.compile(r'<article class="accc-card\b.*?</article>', re.S)


class InvalidInput(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def query(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--query", help="ACCC full-text search")
    group.add_argument("--entry", help="entry slug from a search result")
    parser.add_argument("--page", type=int, help="result page starting at 1")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.entry is not None:
        if args.page is not None or not re.fullmatch(SLUG, args.entry):
            raise InvalidInput("Use the entry slug alone, without a page number")
        return SOURCE + "/" + args.entry, args
    if args.page is None:
        args.page = 1
    if not 1 <= args.page <= 10000:
        raise InvalidInput("Page must be between 1 and 10000")
    params = {"f[0]": "type:acccgov_infringement_notice"}
    if args.query is not None:
        args.query = " ".join(args.query.split())
        if not 1 <= len(args.query) <= 128 or not args.query.isprintable() or not any(c.isalnum() for c in args.query):
            raise InvalidInput("Enter up to 128 printable characters including letters or digits")
        params["query"] = args.query
    if args.page > 1:
        params["page"] = args.page - 1
    return SEARCH + "?" + urlencode(params), args


def plain(value):
    return " ".join(html.unescape(re.sub("<[^>]+>", "", value)).split())


def paid(fragment):
    (stamp, text), = re.findall(r'<time datetime="([0-9-]{10})T[^"]+"[^>]*>(.*?)</time>', fragment, re.S)
    day = datetime.strptime(plain(text), "%d %B %Y").date()
    if day.isoformat() != stamp or day > datetime.now(timezone.utc).date() + timedelta(days=1):
        raise ValueError("payment dates disagree or are in the future")
    return stamp


def card(article):
    if "\ufffd" in article or article.count('class="accc-card__title"') != 1:
        raise ValueError("unreadable card or missing title block")
    (slug, heading), = re.findall(fr'<a href="{PATH}/({SLUG})"[^>]*>(.*?)</a>', article, re.S)
    if "field--name-field-acccgov-infringe-date-paid" not in article or not plain(heading):
        raise ValueError("missing title or payment label")
    return dict(entry=slug, title=plain(heading), date_paid=paid(article), entry_url=SOURCE + "/" + slug)


class VisibleNotice(HTMLParser):
    """Ignore hidden subtrees, including hidden parents of the notice."""

    def __init__(self, page, message):
        super().__init__()
        self.message = message
        self.hidden = []
        self.found = False
        self.feed(page)
        self.close()

    def handle_starttag(self, tag, attrs):
        if tag in ("area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"):
            return
        attrs = dict(attrs)
        if (tag in ("template", "script", "style", "del", "s", "strike") or "hidden" in attrs
                or (attrs.get("aria-hidden") or "").lower() == "true"
                or re.search(r"display\s*:\s*none|visibility\s*:\s*hidden|line-through", attrs.get("style") or "", re.I)
                or tag in self.hidden):
            self.hidden.append(tag)

    def handle_endtag(self, tag):
        if self.hidden and self.hidden[-1] == tag:
            self.hidden.pop()

    def handle_data(self, data):
        if not self.hidden and data.strip() == self.message:
            self.found = True


def search(main, args):
    main = visible_html(main)
    main = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", main, flags=re.I | re.S)
    echo, = re.findall(r'<input [^>]*name="query" value="([^"]*)"', main)
    if html.unescape(echo) != (args.query or ""):
        raise ValueError("query was not applied")
    cards = CARD.findall(main)
    counts = re.findall(r'class="accc-search-performance">([0-9,]+) results?, showing ([0-9,]+) to ([0-9,]+)<', main)
    page = args.page
    facets = re.findall(r'<input [^>]*name="f\[\d+\]" value="([^"]*)"', main)
    if facets != ["type:acccgov_infringement_notice"]:
        raise ValueError("Unexpected register filter")
    outside = CARD.sub("", main)
    if "\ufffd" in outside or 'class="accc-card__title"' in outside:
        raise ValueError("Unreadable register summary or unmatched entry title")
    message = "No public registers found."
    zero = counts == [("0", "0", "0")]
    if 'class="view-empty"' in main:
        notice, = re.findall(r'<div class="view-empty">(.*?)</div>', main, re.S)
        # The live page wraps the whole register in one article, even with no matches.
        contents = main.replace('<article lang="und" dir="ltr" class="accc-full-view node__content">', "", 1)
        # For a page past the end ACCC can show the last page's offset
        # with zero rows, e.g. "381 results, showing 381 to 380".
        if counts:
            summary, = counts
            total, start, end = [int(x.replace(",", "")) for x in summary]
            if not (0 < total <= SIZE * (page - 1) and end == (total - 1) // SIZE * SIZE and start == end + 1):
                raise ValueError("Conflicting register summary")
            contents = contents.replace('class="accc-search-performance"', "", 1)
        if (cards or not VisibleNotice(main, message).found
                or not re.fullmatch(r"\s*<p>No public registers found\.</p>\s*<ul>\s*"
                                    r"<li>Check if your spelling is correct\.</li>\s*"
                                    r"<li>Use fewer keywords to increase the number of results\.</li>\s*</ul>\s*", notice)
                or re.search(r"""accc-card|accc-search-performance|<article|rel\s*=\s*['"]next|pager__item--next|[?&]page=|"""
                             r"""<template|\shidden\b|display:\s*none""", contents, re.I)
                or re.search("unavailable|maintenance|unable to load|access denied", plain(main), re.I)):
            raise ValueError("Conflicting register summary")
        if page > 1:
            raise InvalidInput("Page outside matching register results")
        return [], 0, 1, []
    # Older pages have a standalone notice or a zero-count summary without tips.
    if zero or message in plain(main):
        expected = "0 results, showing 0 to 0" if zero else message
        if (cards or (counts and not zero) or plain(main) != expected or not VisibleNotice(main, expected).found
                or re.search(r"""accc-card|<article|rel\s*=\s*['"]next|pager__item--next|[?&]page=""", main, re.I)):
            raise ValueError("Conflicting register summary")
        if page > 1:
            raise InvalidInput("Page outside matching register results")
        return [], 0, 1, []
    summary, = counts
    total, start, end = [int(x.replace(",", "")) for x in summary]
    if page > 1 and start > total:
        raise InvalidInput("Page outside matching register results")
    if (start != SIZE * (page - 1) + 1 or end != min(total, page * SIZE) or end < start
            or end - start + 1 != len(cards)):
        raise ValueError("page or entry counts disagree")
    rows, skipped, seen = [], [], set()
    for pos, article in enumerate(cards, 1):
        try:
            row = card(article)
            if row["entry"] in seen:
                raise ValueError("duplicate entry link")
        except ValueError as exc:
            skipped.append(f"card {pos} ({exc})")
            continue
        seen.add(row["entry"])
        rows.append(row)
    if not rows:
        raise ValueError("No verifiable infringement entries")
    return rows, total, page, skipped


def detail(document, main, url, entry):
    canonical, = re.findall(r'<link rel="canonical" href="([^"]+)"', document)
    title, = re.findall(r"<h1\b[^>]*>(.*?)</h1>", document, re.S)
    if canonical != url or not plain(title):
        raise ValueError("unexpected entry or missing title")
    items = re.findall(r'<h3 class="field__label">(.*?)</h3>\s*<div class="field__item">(.*?)</div>', main, re.S)
    fields = {}
    for key, value in items:
        fields.setdefault(plain(key), []).append(value)
    date, = fields["Date paid"]
    number, = fields["Infringement number"]
    section, = fields["Section of the relevant act"]
    if (not plain(number) or not plain(section) or len(items) != main.count('class="field__label"')):
        raise ValueError("incomplete infringement details")
    row = dict(entry=entry, title=plain(title), date_paid=paid(date), entry_url=url,
               infringement_number=plain(number), section=plain(section))
    for key in ("Name", "ABN", "ACN"):
        values = fields.get(key, [])
        if len(values) == 1 and plain(values[0]):
            row[key.lower()] = plain(values[0])
    return [row], 1, 1, []


def run(argv):
    url = SOURCE
    try:
        url, args = query(argv)
        raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=2000000)
        target, requested = urlsplit(final), urlsplit(url)
        if (target._replace(query="").geturl().rstrip("/") != requested._replace(query="").geturl()
                or parse_qs(target.query, keep_blank_values=True) != parse_qs(requested.query)):
            raise ValueError("Redirect changed register, filter, search or page")
        document = raw.decode("utf-8", "replace")
        if "</html>" not in document or (args.entry and "\ufffd" in document):
            raise ValueError("incomplete register")
        main, = re.findall(r"<main\b[^>]*>(.*?)</main>", document, re.S)
        if args.entry:
            rows, total, page, skipped = detail(document, main, url, args.entry)
        else:
            rows, total, page, skipped = search(main, args)
        pages = max(1, (total + SIZE - 1) // SIZE)
        meta = provenance(url, OWNER, licence="CC BY 4.0 with exceptions", latest_data=max((r["date_paid"] for r in rows), default=None))
        meta.update(date_basis="latest payment on returned page", page=page, pages=pages, total=total,
                    returned=len(rows), next_page=page + 1 if page < pages else None, paging_finished=page >= pages,
                    attribution=CREDIT, warning=WARNING, skipped=skipped, skipped_count=len(skipped),
                    partial=bool(skipped or len(rows) < total))
        if skipped:
            meta["warning"] = f"Skipped {len(skipped)}: " + ", ".join(skipped) + ". " + WARNING
        if not total:
            meta["warning"] = "No entries listed. " + WARNING
        return result_envelope(rows, meta)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        if isinstance(exc, nzfetch.UnexpectedReply) and exc.status == 404 and args.entry and not exc.limited:
            return error_envelope(2, "Entry not found. Check the register.", provenance(url, OWNER))
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError) as exc:
        return error_envelope(6, f"Cannot verify ACCC infringement page: {exc}", provenance(url, OWNER))


def main(argv):
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{CREDIT} · page {meta['page']}/{meta['pages']} · {meta['returned']} of {meta['total']} entries")
        print(meta["warning"])
        for row in data["results"]:
            print(f"{row['title']} · paid {row['date_paid']} · {row['entry_url']}")
            if "section" in row:
                print(f"{row['infringement_number']} · {row['section']}")
                for key in ("Name", "ABN", "ACN"):
                    if key.lower() in row:
                        print(key, row[key.lower()])
        print(f"Retrieved {meta['retrieved_at']} · {meta['source_url']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
