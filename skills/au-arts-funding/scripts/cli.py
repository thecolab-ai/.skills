#!/usr/bin/env python3
"""Canonical Python CLI for au-arts-funding."""
from __future__ import annotations

import argparse
import html
import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
import json
import sys
from urllib.parse import parse_qsl, urlsplit
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from source_markup import visible_html

from provenance import error_envelope, provenance, result_envelope

SOURCE_URL = "https://creative.gov.au/investments-opportunities"
PUBLISHER = "Creative Australia"
LICENCE = "No open licence identified. Check permission for reuse."


import html, re, unicodedata


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


URL = SOURCE_URL
STATES = {"open": "Open", "opening-soon": "Opening Soon", "closing-soon": "Closing Soon"}
WARNING = ("Undated directory. Card dates are labels, not verified deadlines. "
           "Check each program for availability, application limits and registration cutoffs.")


def one(pattern, text):
    item, = re.findall(pattern, text, re.S)
    return item


CARD_PATH = r'<div class="card-list-content">\s*<a href="(/investments-opportunities/[a-z0-9-]+)"'
DAMAGED = re.compile(r"<(?:del|s|strike)\b|line-through|�", re.I)


def card(block, label, today):
    block = visible_html(block)
    summary = re.search(r'<div class="content show-for-large">(.*?)</div>', block, re.S)
    description = None
    if summary:
        # An optional summary may be withdrawn independently of the listing.
        if not DAMAGED.search(summary[1]):
            description = " ".join(html.unescape(re.sub(r"<[^>]*>", " ", summary[1])).split())
        block = block[:summary.start()] + block[summary.end():]
    if DAMAGED.search(block):
        raise ValueError("Withdrawn or damaged card")
    tag = one(r'<div class="card-list-tag [^"]*">\s*<span>([^<]+)</span>', block)
    path = one(CARD_PATH, block)
    title = one(r'<h2\s+class="card-list-content-title">([^<]+)</h2>', block)
    title = " ".join(html.unescape(title).split())
    stamp = one(r'<span class="card-list-date">([^<]+)</span>', block)
    if not title or label.casefold() != tag.casefold() or not stamp.casefold().startswith(label.casefold() + " "):
        raise ValueError("Invalid title or availability")
    day = datetime.strptime(stamp[len(label)+1:], "%b %d %Y").date()
    if label == "Open" and day > today:
        raise ValueError("Date conflicts with listed availability")
    return dict(title=title, description=description or None, availability=tag, date_label=stamp, card_date=day.isoformat(),
                url="https://creative.gov.au" + path)


def page_rows(page, state, number, today, seen_paths):
    key = state.replace("-", "_")
    page = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.I | re.S)
    select = one(r'<select\b[^>]*\sname="availability"[^>]*>(.*?)</select>', page)
    selected = re.findall(r'<option\b[^>]*\sselected\b[^>]*>', select, re.I)
    if ('</html>' not in page or re.search(r"""rel\s*=\s*['"]?next\b""", page, re.I) or
            re.search(r"unable to load results|results unavailable|error loading results|"
                      r"temporarily unavailable|service unavailable|down for maintenance", page, re.I) or
            page.count('class="view-results"') != 1 or
            selected != [f'<option value="{key}" selected="selected">']):
        raise ValueError("Incomplete or unexpected results page")
    results = one(r'<div class="view-results">(.*?)<div class="paginator-container-nav">', page)
    blocks = results.split('<div class="card-list">')[1:]
    if not blocks:
        notice = (r'<div class="view-results">\s*<div class="card-list-no-results">\s*'
                  r'<div class="grid-container">\s*<h2>No results found</h2>\s*'
                  r"<p>We're sorry, but it seems we couldn't find any results matching your search</p>"
                  r'\s*</div>\s*</div>\s*</div>')
        if (number == 0 and page.count("card-list") == 1 and re.search(notice, page) and '�' not in page
                and not re.search(r"next page|[?&](?:amp;)?page=\d", page, re.I)
                and page.count('class="paginator-container-nav"') == 1
                and re.search(r'<div class="paginator-container-nav">\s*<ul>\s*</ul>\s*</div>', page)):
            return [], False, []
        raise ValueError("Missing cards")
    fields = ("card-list-tag", "card-list-content-title", "card-list-date")
    if ("card-list-no-results" in page or page.count('class="card-list"') != len(blocks)
            or any(page.count(field) > len(blocks) for field in fields)):
        raise ValueError("Incomplete opportunity cards")
    rows, skipped = [], []
    for pos, block in enumerate(blocks, 1):
        # A damaged card can still identify a repeated opportunity across pages.
        for path in re.findall(CARD_PATH, block):
            if path in seen_paths:
                raise ValueError("Duplicate opportunity or shifted pages")
            seen_paths.add(path)
        try:
            rows.append(card(block, STATES[state], today))
        except ValueError:
            title = re.search(r'<h2\s+class="card-list-content-title">([^<]+)</h2>', block)
            name = " ".join(html.unescape(title[1]).split()) if title else ""
            skipped.append(f"Page {number + 1} card {pos}" + (f" ({name})" if name else ""))
    nav = one(r'<div class="paginator-container-nav">(.*?)</ul>', page)
    if not number and nav.strip() == "<ul>" and "next page" not in page and len(blocks) < 10:
        return rows, False, skipped

    def link(i):
        return f'?availability={key}&amp;page={i}'
    if (one(r'<li class="active">\s*<a href="([^"]+)"', nav) != link(number) or
            (number > 0) != ('title="previous page"' in nav)):
        raise ValueError("Unexpected page number")
    following = re.findall(r'<a title="next page" href="([^"]+)"', page)
    later = [int(i) for i in re.findall(r'[?&]page=(\d+)', html.unescape(nav)) if int(i) > number]
    if (following != ([link(number + 1)] if later else []) or
            len(following) != page.count('title="next page"') or (later and len(blocks) != 10)):
        raise ValueError("Inconsistent next page")
    return rows, bool(following), skipped


def read_text(url):
    raw, _, final = nzfetch.fetch_bytes(url, expect_json=False,
                                      allowed_hosts={"creative.gov.au"}, timeout=15, max_bytes=850000)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != expected.scheme or actual.hostname != expected.hostname
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")
            or sorted(parse_qsl(actual.query, keep_blank_values=True))
            != sorted(parse_qsl(expected.query, keep_blank_values=True))):
        raise ValueError("Redirect changed the requested page or filters")
    return raw.decode("utf-8")


def lookup(argv):
    parser = ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--availability", choices=STATES, default="open")
    parser.add_argument("--find", help="title substring")
    parser.add_argument("--json", action="store_true")
    pages = []
    try:
        args = parser.parse_args(argv)
        if args.find is not None and not plain(args.find):
            raise InputError("Supply a nonblank title fragment")
        base = URL + "?availability=" + args.availability.replace("-", "_")
        rows, skipped = [], []
        seen_paths = set()
        today = datetime.now(ZoneInfo("Australia/Sydney")).date()
        for i in range(6):
            url = base + (f"&page={i}" if i else "")
            page = read_text(url)
            batch, more, damaged = page_rows(page, args.availability, i, today, seen_paths)
            skipped.extend(damaged)
            pages.append(url)
            rows.extend(batch)
            if not more:
                break
        else:
            raise ValueError("More than six pages. Refusing partial results")
        results = [r for r in rows if not args.find or plain(args.find) in plain(r["title"])]
        if skipped and not results:
            raise ValueError("Cannot verify a match. Skipped " + ", ".join(skipped))
        if rows and not results:
            raise InputError("No matching title for this availability")
        meta = provenance(URL, PUBLISHER, licence=LICENCE)
        meta.update(latest_data=None, freshness="unknown", source_pages=pages, paging_complete=True,
                    skipped_count=len(skipped), skipped=skipped, partial=bool(skipped),
                    total=len(rows) + len(skipped), returned=len(results), filter=STATES[args.availability], notice=WARNING)
        if not rows:
            meta["notice"] = "No opportunities listed for this availability. Check the directory. " + WARNING
        if args.availability == "opening-soon":
            past = [r["title"] for r in results if r["card_date"] < today.isoformat()]
            if past:
                meta["notice"] = f"Opening Soon dates have passed for {', '.join(past)}. Current status unknown. " + WARNING
        return result_envelope(results, meta)
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc),
                              provenance(URL, PUBLISHER), retry_after=exc.retry_after)
    except (ValueError, KeyError) as exc:
        code, message = 6, f"Could not verify opportunity listing ({exc})"
    return error_envelope(code, message, provenance(URL, PUBLISHER))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(PUBLISHER, m["returned"], "of", m["total"], m["filter"], "| all pages read")
        print(m["notice"])
        if m["partial"]:
            print("Skipped", m["skipped_count"], "|", ", ".join(m["skipped"]))
        for row in data["results"]:
            print(row["title"], row["date_label"], row["url"], sep=" | ")
            if row["description"]:
                print(row["description"])
        print(URL, "retrieved", m["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
