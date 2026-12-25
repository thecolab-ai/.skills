#!/usr/bin/env python3
"""Canonical Python CLI for au-energy-rebates."""
from __future__ import annotations

import unicodedata
import argparse
import json
import html
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

from provenance import error_envelope, provenance, result_envelope

SOURCE_URL = "https://www.energy.gov.au/rebates"
PUBLISHER = "Commonwealth of Australia"
LICENCE = "CC BY 4.0 unless otherwise noted. Excludes Commonwealth Coat of Arms and third-party material."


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


STATES = ("ACT", "NSW", "NT", "QLD", "SA", "TAS", "VIC", "WA")
SIZE = 50
NOTICE = ("Undated directory by energy.gov.au. Listing only. Availability, current terms and eligibility "
          "are unknown. Check the linked program.")


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", text)).split())


def card(block):
    (path, title), = re.findall(r'<a href="(/rebates/[A-Za-z0-9-]+)" hreflang="(?:en|und)">(.*?)</a>',
                                block, re.S)
    program, = re.findall(r'Program: </span><span class="field-content">(.*?)</span>', block, re.S)
    places, = re.findall(r'Location: </span><span class="field-content">([^<]+)</span>', block)
    summary, = re.findall(r'<article class="views-field views-field-body">(.*)', block, re.S)
    states = [s.strip().upper() for s in places.split(",")]
    if (not clean(title) or not clean(summary) or not set(states).issubset(STATES)
            or len(states) != len(set(states))):
        raise ValueError("Missing or unexpected listing fields")
    return dict(title=clean(title), program=clean(program) or None, locations=states,
                summary=clean(summary), url="https://www.energy.gov.au" + path)


def page_rows(text, page, last):
    if "</html>" not in text or "\ufffd" in text:
        raise ValueError("Incomplete rebate directory")
    pager, = re.findall(r'<ul class="pagination js-pager__items">(.*?)</ul>', text, re.S)
    active, = re.findall(r'<li class="page-item active">\s*<span class="page-link">(\d+)</span>', pager)
    controls = re.findall(r'<a href="\?items_per_page=50&amp;page=(\d+)" title="Go to (\w+) page"', pager)
    if last is None:
        final, = [int(n) for n, label in controls if label == "last"]
        if not 1 <= final <= 9:
            raise ValueError("Unexpected rebate page count")
        last = final
    expected = []
    if page:
        expected.extend([("0", "first"), (str(page - 1), "previous")])
    if page < last:
        expected.extend([(str(page + 1), "next"), (str(last), "last")])
    if int(active) != page + 1 or controls != expected or pager.count("Go to ") != len(expected):
        raise ValueError("Missing or inconsistent page controls")
    # The pager is read above. No other link may carry the directory on.
    empty_page.loaded(text)
    if empty_page.next_page(text.replace(pager, "")):
        raise ValueError("Unexpected next page")
    blocks = re.findall(r'<li class="views-row">(.*?)</article></li>', text, re.S)
    if (not 1 <= len(blocks) <= SIZE or (page < last and len(blocks) != SIZE)
            or len(blocks) != text.count('<li class="views-row">')
            or len(blocks) != text.count('class="views-field views-field-title"')):
        raise ValueError("Missing or partial rebate page")
    return [card(block) for block in blocks], last


def directory():
    records = []
    last = None
    page = 0
    while last is None or page <= last:
        url = SOURCE_URL + "?items_per_page=50" + (f"&page={page}" if page else "")
        text = nzfetch.fetch_text(url, timeout=15, max_bytes=300_000, allowed_hosts={"www.energy.gov.au"}, same_page=True)
        rows, last = page_rows(text, page, last)
        records.extend(rows)
        page += 1
    if len({r["url"] for r in records}) != len(records):
        raise ValueError("Duplicate listing across rebate pages")
    return records, page


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = ArgumentParser(description="Energy.gov.au rebates and assistance", allow_abbrev=False)
    parser.add_argument("state", type=str.upper, choices=STATES)
    parser.add_argument("--keyword", help="text in a title, program or directory summary")
    parser.add_argument("--json", action="store_true")

    def fail(code, message, retry=None):
        if "--json" in argv:
            meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
            print(json.dumps(error_envelope(code, message, meta, retry_after=retry)))
        else:
            print(f"au-energy-rebates: {message} ({SOURCE_URL})", file=sys.stderr)
        return code

    try:
        args = parser.parse_args(argv)
        term = plain((args.keyword or ""))
        if args.keyword is not None and not term:
            raise InputError("Supply a non-empty keyword")
        rows, pages = directory()
        selected = [r for r in rows if args.state in r["locations"] and
                    any(term in plain((r[k] or "")) for k in ("title", "program", "summary"))]
        if not selected:
            raise InputError("No matching listing. Check the state and keyword.")
    except InputError as exc:
        return fail(2, str(exc))
    except nzfetch.Blocked as exc:
        return fail(4, f"network error: blocked: {exc}", exc.retry_after)
    except nzfetch.FetchError as exc:
        return fail(5, f"network error: {exc}", exc.retry_after)
    except ValueError as exc:
        return fail(6, f"Cannot verify energy.gov.au directory: {exc}")

    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
    meta.update(latest_data=None, total=len(rows), returned=len(selected), pages=pages,
                paging_complete=True, state=args.state, warning=NOTICE)
    if args.json:
        print(json.dumps(result_envelope(selected, meta), ensure_ascii=False))
    else:
        print(f"{PUBLISHER} | {args.state} | {len(selected)} of {len(rows)} listings, all {pages} pages")
        print(f"{NOTICE} Retrieved {meta['retrieved_at']} from {SOURCE_URL}")
        for r in selected:
            print(f"\n{r['title']} | {', '.join(r['locations'])}")
            if r["program"] and r["program"] != r["title"]:
                print(f"Program: {r['program']}")
            print(r["summary"], r["url"], sep="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
