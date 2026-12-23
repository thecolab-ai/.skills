#!/usr/bin/env python3
"""Canonical Python CLI for hawkes-bay-trails."""
from __future__ import annotations

import argparse
import json
import re
import unicodedata
from html import unescape
from pathlib import Path
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

SOURCE_URL = "https://www.hbtrails.nz/ride-our-trails/trail-news-and-alerts/"
PUBLISHER = "Hawke's Bay Regional Council"
LICENCE = "Copyright Hawke's Bay Regional Council and respective providers. No open licence stated."


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


WARNING = ("News includes historical notices. Publication dates and current access are unknown. "
           "Check dates and qualifications in the text. Maps and other images are omitted.")


def text(fragment):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def normalise(value):
    return "".join(c for c in unicodedata.normalize("NFD", value.casefold()) if not unicodedata.combining(c))


def parse(page):
    start = 'id="newsFeed4"'
    board, end, _ = page.partition(start)[2].partition('id="sidebar"')
    if not end or page.count(start) != 1 or "</html>" not in page or "Trail Alerts &amp; News" not in page:
        raise ValueError("missing or incomplete Hawke's Bay trail news")
    if re.search(r'pagination|rel="next"|load more|next page', board, re.I):
        raise ValueError("unexpected paging on trail news")
    cards = re.split(r'<div id="article(\d+)" class="newsitem">', board)[1:]
    ids, cards = cards[::2], cards[1::2]
    if not cards or any(board.count(key) != len(cards) for key in
                        ('class="article"', 'class="showArticle"', '<h2>', 'class="mybutton"')):
        raise ValueError("empty or inconsistent news list")
    rows = []
    seen = set()
    for anchor, card in zip(ids, cards):
        header = re.search(r'<h2>(.*?)</h2>\s*<p>(.*?)</p>\s*<div class="article" id="article4-(\d+)">', card, re.S)
        if not header:
            raise ValueError("missing article heading or ID")
        title, lead, key = text(header[1]), text(header[2]), header[3]
        content, _, footer = card[header.end():].partition('<p class="mybutton">')
        message = text(content)
        if (key != anchor or not title or not message or key in seen or f'href="article4-{key}"' not in footer
                or "</a></p>" not in footer or not content.rstrip().endswith("</div>")):
            raise ValueError("missing, duplicate or incomplete trail article")
        seen.add(key)
        # A heading date can refer to an event. Preserve its precision and meaning in context.
        date = re.search(r"\b(?:\d{1,2}/\d{1,2}/\d{2,4}|\d{1,2}(?:st|nd|rd|th)? [A-Za-z]+ \d{2,4})\b", title)
        rows.append({"article_id": key, "title": title, "date_in_title": date[0] if date else None,
                     "intro": lead, "message": message, "has_inline_image": "<img " in content,
                     "article_url": SOURCE_URL + "#article" + key})
    return rows


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = ArgumentParser(description="Hawke's Bay Trails news and alerts", allow_abbrev=False)
    parser.add_argument("--search", help="text in the title, introduction or article")
    parser.add_argument("--json", action="store_true")
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        if args.search is not None and not args.search.strip():
            raise InputError("provide a search phrase")
        page = nzfetch.fetch_text(SOURCE_URL, allowed_hosts={"www.hbtrails.nz"}, timeout=12, max_bytes=5_000_000)
        rows = parse(page)
        meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
        meta.update(total_articles=len(rows), paging_complete=True, warning=WARNING,
                    time_zone="Pacific/Auckland", page_updated=None)
        if args.search:
            q = normalise(" ".join(args.search.split()))
            rows = [r for r in rows if any(q in normalise(r[k]) for k in ("title", "intro", "message"))]
            if not rows:
                raise InputError("no matching notice text, trail conditions unknown")
        meta["returned"] = len(rows)
    except (ValueError, nzfetch.FetchError) as exc:
        if isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError):
            code = 6 if str(exc).startswith(("HTTP 404 ", "HTTP 410 ")) else 5
        else:
            code = 2 if isinstance(exc, InputError) else 6
        if "--json" in argv:
            print(json.dumps(error_envelope(code, str(exc), meta, retry_after=getattr(exc, "retry_after", None))))
        else:
            print(f"{exc} ({SOURCE_URL})", file=sys.stderr)
        return code
    if args.json:
        print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
    else:
        print(f"{PUBLISHER} | {len(rows)} of {meta['total_articles']} articles | NZ local time")
        print(WARNING)
        for row in rows:
            print(f"\n{row['title']}\n{row['intro']}\n{row['message']}\n{row['article_url']}")
        print(f"{SOURCE_URL} retrieved {meta['retrieved_at']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
