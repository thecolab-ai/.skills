#!/usr/bin/env python3
"""Read cards from the Australian Treasury consultation index."""
import unicodedata
import argparse
from collections import Counter
import html
import json
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

ROOT = "https://treasury.gov.au"
INDEX = ROOT + "/consultation"
OWNER = "Australian Government Treasury"
TERMS = "© Commonwealth of Australia, CC BY 4.0 with exceptions"
NOTICE = ("Card dates only. No closing hour or zone stated. Check the linked proposal for "
          "documents, extensions and cut-offs. Unscanned pages may contain more matches.")
PAGE_SIZE = 10


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def card_links(card):
    return re.findall(r'<a href="(/(?:consultations?|review)(?:/(?:[-a-zA-Z0-9_]|%[0-9A-Fa-f]{2})+)+)"[^>]*>(.*?)</a>', card, re.S)


def parse_card(card, links=None):
    labels = re.findall(r'<div class="field__item\s+([a-z]+)">([^<]+)</div>', card)
    if links is None:
        links = card_links(card)
    dates = re.findall(r'<time datetime="(\d{4}-\d\d-\d\d)T[^"]+"[^>]*>([^<]+)</time>', card)
    has_dates = any(marker in card for marker in ("field-date-range", "status-inline", "<time", "datetime="))
    single = len(dates) == 1 and re.search(r'<div class="field__item">\s*<time [^>]+>[^<]+</time>\s*</div>', card)
    if (len(labels) != 1 or len(links) != 1 or (has_dates and len(dates) != 2 and not single)
            or card.count("<time") != len(dates) or card.count("datetime=") != len(dates)):
        raise ValueError("Missing or changed consultation status, link or dates")
    style, label = labels[0]
    path, raw_title = links[0]
    title = " ".join(html.unescape(re.sub("<[^>]+>", "", raw_title)).split())
    if not title or style not in ("open", "closed") or label != style.title():
        raise ValueError("Unknown consultation status or blank title")
    for iso, printed in dates:
        if datetime.strptime(printed.strip(), "%d %B %Y").date() != date.fromisoformat(iso):
            raise ValueError("Consultation dates disagree")
    start = dates[0][0] if dates else None
    end = dates[1][0] if len(dates) == 2 else None
    row = dict(title=title, url=ROOT + path, published_status=label, opens=start, closes=end)
    warnings = []
    if path.startswith("/review/") or path.count("/") > 2:
        warnings.append("Treasury links to a review or grouped consultation.")
    if not start:
        warnings.append("No dates on this card. Consultation status and deadline unknown.")
    elif not end:
        warnings.append("Only one date published. Closing date and current status unknown.")
    elif end < start:
        warnings.append("Dates reversed as published. Deadline unknown.")
    if warnings:
        row["warning"] = " ".join(warnings)
    return row


def parse_page(text, page):
    text = visible_html(text)
    visible = re.sub(r"<!--.*?-->|<script\b.*?</script>", "", text, flags=re.I | re.S)
    counts = re.findall(r"Showing results (\d+) to (\d+) of (\d+)", visible)
    if len(counts) != 1 or "</html>" not in visible:
        raise ValueError("Missing result count or incomplete Treasury page")
    first, last, total = map(int, counts[0])
    cards = visible.split('<div class="views-row">')[1:]
    if (not cards or first != 1 + (page - 1) * PAGE_SIZE or last != min(page * PAGE_SIZE, total)
            or len(cards) != last - first + 1):
        raise ValueError("Unexpected results range or incomplete consultation cards")
    next_pages = re.findall(r'<a href="\?page=(\d+)"[^>]*rel="next"', visible)
    controls = re.findall(r"""<a\b[^>]*\brel\s*=\s*['"]?next\b""", visible, re.I)
    if len(controls) != len(next_pages) or next_pages != ([str(page)] if last < total else []):
        raise ValueError("Missing or changed consultation pagination")
    # Count before date and status checks. A broken card can still make
    # another card's proposal link ambiguous.
    links = [card_links(card) for card in cards]
    counts = Counter(path for matches in links for path, _ in matches)
    rows, skipped = [], []
    for position, (card, matches) in enumerate(zip(cards, links), first):
        if len(matches) == 1 and counts[matches[0][0]] > 1:
            skipped.append(dict(page=page, position=position, url=ROOT + matches[0][0],
                                reason="Repeated proposal link on this page"))
            continue
        try:
            rows.append(parse_card(card, matches))
        except ValueError as exc:
            skipped.append(dict(page=page, position=position, reason=str(exc)))
    if not rows:
        raise ValueError(f"No readable Treasury cards on page {page}")
    return rows, total, skipped


def page_url(page):
    return INDEX if page == 1 else f"{INDEX}?page={page - 1}"


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"treasury.gov.au"}, timeout=10, max_bytes=1_000_000,
                                        expect_json=False)
    requested, received = urlsplit(url), urlsplit(final)
    # Treasury links back to the first page with ?page=0.
    expected = parse_qsl(requested.query) or [("page", "0")]
    actual = parse_qsl(received.query, keep_blank_values=True) if received.query else [("page", "0")]
    if (received.scheme != requested.scheme or received.netloc.lower() != requested.netloc
            or received.path.removesuffix("/") != requested.path or actual != expected):
        raise ValueError("Redirect changed the Treasury index or page")
    return body.decode("utf-8")


def search(args, meta, today):
    phrase = plain(args.phrase) if args.phrase is not None else ""
    if args.phrase is not None and not phrase:
        raise InputError("Supply a non-blank title phrase")
    if not 1 <= args.pages <= 5 or not 1 <= args.page <= 1000:
        raise InputError("Use --page 1–1000 and --pages 1–5")
    meta["source_url"] = page_url(args.page)
    rows, total, skipped = [], None, []
    for page in range(args.page, args.page + args.pages):
        url = page_url(page)
        text = fetch(url)
        batch, size, unreadable = parse_page(text, page)
        skipped.extend(unreadable)
        if total is not None and size != total:
            raise ValueError("Treasury total changed while paging")
        total = size
        rows.extend(batch)
        if page * PAGE_SIZE >= total:
            break
    dates = [r["opens"] for r in rows if r["opens"]]
    if len({r["url"] for r in rows}) != len(rows) or dates != sorted(dates, reverse=True):
        raise ValueError("Duplicated or out-of-order Treasury results")
    results = [r for r in rows if phrase in plain(r["title"])
               and (not args.status or args.status == r["published_status"].lower())]
    final = page * PAGE_SIZE >= total
    if dates:
        meta["latest_data"] = dates[0]
    meta.update(total=total, scanned=len(rows) + len(skipped), matches=len(results),
                partial=bool(skipped), skipped=skipped, skipped_count=len(skipped),
                first_page=args.page, last_page=page, next_page=None if final else page + 1,
                paging_complete=final and args.page == 1 and not skipped, note=NOTICE)
    warnings = [f"Partial results. Skipped result {item['position']} on page {item['page']}: {item['reason']}"
                for item in skipped]
    if not results and skipped:
        meta["warnings"] = warnings
        raise ValueError("Skipped consultations could match the filters")
    elif not results:
        warnings.append("No matches on scanned pages. Other results unknown.")
    if args.page == 1 and dates and date.fromisoformat(dates[0]) < today - timedelta(days=60):
        warnings.append("No new opening date in 60 days. Index freshness unknown.")
    for row in results:
        if row["closes"] and row["published_status"] == "Open" and (row["closes"] < today.isoformat()
                                                  or row["opens"] > (today + timedelta(days=1)).isoformat()):
            row["warning"] = (row.get("warning", "") + " Open label conflicts with dates. Current status unknown.").strip()
        if "warning" in row:
            warnings.append(f"{row['title']}: {row['warning']}")
    if warnings:
        meta["warnings"] = warnings
    return results


def run(argv):
    parser = Parser(description=__doc__)
    command = parser.add_subparsers(required=True).add_parser("search")
    command.add_argument("phrase", nargs="?", help="case-insensitive substring in title")
    command.add_argument("--status", choices=["open", "closed"], help="filter by card label")
    command.add_argument("--page", type=int, default=1, help="first page, starting at 1")
    command.add_argument("--pages", type=int, default=1, help="maximum pages to read (1–5)")
    command.add_argument("--json", action="store_true")
    meta = {"source_url": INDEX}
    try:
        results = search(parser.parse_args(argv), meta, datetime.now(timezone.utc).date())
    except (ValueError, nzfetch.FetchError) as exc:
        code = 6
        if isinstance(exc, InputError):
            code = 2
        elif isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        meta.update(provenance(meta["source_url"], OWNER, licence=TERMS))
        return error_envelope(code, str(exc), meta, retry_after=getattr(exc, "retry_after", None))
    meta.update(provenance(meta["source_url"], OWNER, licence=TERMS))
    return result_envelope(results, meta)


def main(argv):
    payload = run(argv)
    meta = payload["meta"]
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        for warning in meta.get("warnings", []):
            print(warning, file=sys.stderr)
        print(payload["error"]["message"], file=sys.stderr)
    else:
        print(f"{meta['matches']} matches across pages {meta['first_page']}–{meta['last_page']}, "
              f"{meta['scanned']} of {meta['total']} scanned. Next page: {meta['next_page']}")
        print(NOTICE)
        for warning in meta.get("warnings", []):
            print(warning)
        for row in payload["results"]:
            period = f"{row['opens']} to {row['closes'] or 'unknown'}" if row["opens"] else "Dates unknown"
            print(f"{period} | labelled {row['published_status']} | {row['title']}")
            print(row["url"])
        print(f"{OWNER} | {TERMS} | {meta['source_url']} | retrieved {meta['retrieved_at']}")
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
