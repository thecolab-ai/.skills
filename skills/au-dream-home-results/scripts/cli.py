#!/usr/bin/env python3
"""Read recent Dream Home Art Union main draw results."""
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
from html import unescape
import json
from pathlib import Path
import re
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

OWNER = "RSL Queensland"
HOST = "www.dreamhomeartunion.com.au"
BASE = f"https://{HOST}"
URL = BASE + "/winners"
ZONE = "Australia/Brisbane"
AEST = timezone(timedelta(hours=10), "AEST")  # Queensland has no daylight saving.


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def text(fragment):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def single(pattern, card):
    matches = re.findall(pattern, card, flags=re.S)
    if len(matches) != 1:
        raise ValueError
    return matches[0]


def parse_card(card, number, today):
    link, heading = single(r'<a\b[^>]*href="(/prize-home/draw/[0-9]+)"[^>]*>(.*?)</a>', card)
    if link != f"/prize-home/draw/{number}" or not text(heading):
        raise ValueError
    raw_date = text(single(r'data-id="pastDrawCard_drawDate"[^>]*>(.*?)</div>', card))
    date = datetime.strptime(raw_date.replace("Sept ", "Sep ").replace("July ", "Jul ")
                            .replace("June ", "Jun "), "%d %b %Y").date()
    visible = text(card)
    if "Winner's details" in visible and "Draw status" not in visible:
        ticket = text(single(r'data-id="drawNumber_number"[^>]*>(.*?)</div>', card))
        if not re.fullmatch(r"[0-9]+", ticket) or date > today:
            raise ValueError
        label = "Winner's details"
    elif ("Draw status Main draw open" in visible and "Winner's details" not in visible
          and "drawNumber_number" not in card and date >= today):
        ticket = None
        label = "Main draw open"
    else:
        raise ValueError
    return dict(draw=number, draw_date=date.isoformat(), title=text(heading), draw_label=label,
                winning_number=ticket, draw_url=BASE + link)


def read_pages():
    rows, skipped, pages = [], [], []
    total = None
    position = 0
    today = datetime.now(AEST).date()
    for page in range(1, 11):
        url = URL if page == 1 else f"{URL}/{page}"
        source = nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=18, max_bytes=2500000, same_page=True)
        pages.append(url)
        body = re.sub(r"<(script|style|svg)\b.*?</\1>", "", source, flags=re.S | re.I)
        if "</html>" not in body.lower():
            raise ValueError("Incomplete winners page")
        start, end, size = map(int, single(r"Showing ([0-9]+)-([0-9]+) of ([0-9]+)", text(body)))
        cards = re.split(r'<div\b[^>]*class="[^"]*-StyledCard\b[^"]*"[^>]*>', body)[1:]
        if (start != position + 1 or end > size or not cards or end - position != len(cards)
                or total not in (None, size)):
            raise ValueError("Page range or draw count changed")
        total = size
        empty_page.loaded(source)
        for card in cards:
            position += 1
            label = f"row {position}"
            try:
                number = int(single(r">Draw ([0-9]+)</div>", card))
                label += f" draw {number}"
                rows.append(parse_card(card, number, today))
            except ValueError:
                skipped.append(label)
        if position == total:
            if "paginationItems_forwardButton" in body:
                raise ValueError("Unexpected additional page")
            empty_page.whole_list(source, current=page)
            break
        if f'href="/winners/{page + 1}"' not in body:
            raise ValueError("Missing next page")
    else:
        raise ValueError("Too many result pages")
    counts = Counter(r["draw"] for r in rows)
    skipped.extend(f"duplicate draw {r['draw']}" for r in rows if counts[r["draw"]] > 1)
    return [r for r in rows if counts[r["draw"]] == 1], skipped, pages, total


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--draw", type=int, help="Main draw number in the current results listing")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.draw is not None and args.draw <= 0:
            raise Invalid("Supply a positive draw number")
        rows, skipped, pages, total = read_pages()
        selected = [r for r in rows if args.draw is None or r["draw"] == args.draw]
        if not selected:
            if skipped:
                raise ValueError("No verifiable match. Skipped " + ", ".join(skipped))
            raise Invalid("No matching draw in the published window")
        latest = max((r["draw_date"] for r in rows if r["winning_number"]), default=None)
        meta = provenance(URL, OWNER, latest_data=latest)
        meta.update(total=total, returned=len(selected), pages=pages, paging_complete=True,
                    partial=bool(skipped), skipped=skipped, skipped_count=len(skipped), timezone=ZONE,
                    warning="Main draw listing only. May lag. No bonus results or ticket validation.")
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify results on winners pages: {exc}", provenance(URL, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, URL, "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "draws.", m["timezone"], m["warning"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], ", ".join(m["skipped"]))
        for row in data["results"]:
            print("Draw", row["draw"], row["draw_date"], row["title"])
            print(row["draw_label"], row["winning_number"] or "", row["draw_url"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
