#!/usr/bin/env python3
"""Read cards from the Australian Treasury consultation index."""
import argparse
import html
import json
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://treasury.gov.au"
INDEX = ROOT + "/consultation"
OWNER = "Australian Government Treasury"
TERMS = "© Commonwealth of Australia, CC BY 4.0 with exceptions"
NOTICE = ("Card dates only. No closing hour or zone stated. Check the linked proposal for "
          "documents, extensions and cut-offs. Unscanned pages may contain more matches.")
PAGE_SIZE = 10


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def parse_card(card):
    labels = re.findall(r'<div class="field__item\s+([a-z]+)">([^<]+)</div>', card)
    links = re.findall(r'<a href="(/consultation/[-a-zA-Z0-9_]+)"[^>]*>(.*?)</a>', card, re.S)
    dates = re.findall(r'<time datetime="(\d{4}-\d\d-\d\d)T[^"]+"[^>]*>([^<]+)</time>', card)
    has_dates = any(marker in card for marker in ("field-date-range", "status-inline", "<time", "datetime="))
    if len(labels) != 1 or len(links) != 1 or (has_dates and len(dates) != 2):
        raise ValueError("Missing or changed consultation status, link or dates")
    style, label = labels[0]
    path, raw_title = links[0]
    title = " ".join(html.unescape(re.sub("<[^>]+>", "", raw_title)).split())
    if not title or style not in ("open", "closed") or label != style.title():
        raise ValueError("Unknown consultation status or blank title")
    if not has_dates:
        return dict(title=title, url=ROOT + path, published_status=label, opens=None, closes=None,
                    warning="No dates on this card. Consultation status and deadline unknown.")
    for iso, printed in dates:
        if datetime.strptime(printed.strip(), "%d %B %Y").date() != date.fromisoformat(iso):
            raise ValueError("Consultation dates disagree")
    start, end = [d[0] for d in dates]
    if end < start:
        raise ValueError("Consultation dates reversed")
    return dict(title=title, url=ROOT + path, published_status=label, opens=start, closes=end)


def parse_page(text, page):
    counts = re.findall(r"Showing results (\d+) to (\d+) of (\d+)", text)
    if len(counts) != 1 or "</html>" not in text:
        raise ValueError("Missing result count or incomplete Treasury page")
    first, last, total = map(int, counts[0])
    cards = text.split('<div class="views-row">')[1:]
    if (not cards or first != 1 + (page - 1) * PAGE_SIZE or last != min(page * PAGE_SIZE, total)
            or len(cards) != last - first + 1):
        raise ValueError("Unexpected results range or incomplete consultation cards")
    next_pages = re.findall(r'<a href="\?page=(\d+)"[^>]*rel="next"', text)
    if next_pages != ([str(page)] if last < total else []):
        raise ValueError("Missing or changed consultation pagination")
    return [parse_card(card) for card in cards], total


def page_url(page):
    return INDEX if page == 1 else f"{INDEX}?page={page - 1}"


def search(args, meta, today):
    phrase = args.phrase.strip().casefold() if args.phrase is not None else ""
    if args.phrase is not None and not phrase:
        raise InputError("Supply a non-blank title phrase")
    if not 1 <= args.pages <= 5 or not 1 <= args.page <= 1000:
        raise InputError("Use --page 1–1000 and --pages 1–5")
    meta["source_url"] = page_url(args.page)
    rows, total = [], None
    for page in range(args.page, args.page + args.pages):
        url = page_url(page)
        batch, size = parse_page(nzfetch.fetch_text(url, allowed_hosts={"treasury.gov.au"},
                                                  timeout=10, max_bytes=1_000_000), page)
        if total is not None and size != total:
            raise ValueError("Treasury total changed while paging")
        total = size
        rows.extend(batch)
        if page * PAGE_SIZE >= total:
            break
    dates = [r["opens"] for r in rows if r["opens"]]
    if len({r["url"] for r in rows}) != len(rows) or dates != sorted(dates, reverse=True):
        raise ValueError("Duplicated or out-of-order Treasury results")
    results = [r for r in rows if phrase in r["title"].casefold()
               and (not args.status or args.status == r["published_status"].lower())]
    final = page * PAGE_SIZE >= total
    if dates:
        meta["latest_data"] = dates[0]
    meta.update(total=total, scanned=len(rows), matches=len(results),
                first_page=args.page, last_page=page, next_page=None if final else page + 1,
                paging_complete=final and args.page == 1, note=NOTICE)
    warnings = []
    if not results:
        warnings.append("No matches on scanned pages. Other results unknown.")
    if args.page == 1 and dates and date.fromisoformat(dates[0]) < today - timedelta(days=60):
        warnings.append("No new opening date in 60 days. Index freshness unknown.")
    for row in results:
        if row["opens"] and row["published_status"] == "Open" and (row["closes"] < today.isoformat()
                                                  or row["opens"] > (today + timedelta(days=1)).isoformat()):
            row["warning"] = "Open label conflicts with dates. Current status unknown."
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
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), provenance(meta["source_url"], OWNER, licence=TERMS),
                              retry_after=getattr(exc, "retry_after", None))
    meta.update(provenance(meta["source_url"], OWNER, licence=TERMS))
    return result_envelope(results, meta)


def main(argv):
    payload = run(argv)
    meta = payload["meta"]
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], file=sys.stderr)
    else:
        print(f"{meta['matches']} matches across pages {meta['first_page']}–{meta['last_page']}, "
              f"{meta['scanned']} of {meta['total']} scanned. Next page: {meta['next_page']}")
        print(NOTICE)
        for warning in meta.get("warnings", []):
            print(warning)
        for row in payload["results"]:
            period = f"{row['opens']} to {row['closes']}" if row["opens"] else "Dates unknown"
            print(f"{period} | labelled {row['published_status']} | {row['title']}")
            print(row["url"])
        print(f"{OWNER} | {TERMS} | {meta['source_url']} | retrieved {meta['retrieved_at']}")
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
