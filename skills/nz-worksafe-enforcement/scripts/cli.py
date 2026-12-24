#!/usr/bin/env python3
"""Read one decision-year page of WorkSafe NZ enforcement notices."""
import argparse
import html
import json
import re
import sys
from datetime import datetime
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
import nztime  # noqa: E402

OWNER = "WorkSafe New Zealand"
ROOT = "https://www.worksafe.govt.nz"
PAGES = {
    "court": ("/laws-and-regulations/prosecutions/court-summaries/", "DecisionYear"),
    "undertakings": ("/laws-and-regulations/enforceable-undertakings/accepted-enforceable-undertakings/",
                     "UndertakingDecisionYear"),
}
NOTICE = "Published index entries only. Update date, current position and coverage of all cases unknown."


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def one(pattern, body):
    values = re.findall(pattern, body, re.S)
    if len(values) != 1:
        raise ValueError("Missing or repeated WorkSafe field")
    return values[0]


def plain(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def path_for(args, page):
    path, key = PAGES[args.kind]
    return f"{path}?{key}={args.year}" + (f"&start={(page-1)*20}" if page > 1 else "")


def record(article, args, today):
    path, title = one(r'<a href="([^"]+)" itemprop="url">([^<]+)</a>', article)
    path = html.unescape(path)
    if not plain(title) or not re.fullmatch(re.escape(PAGES[args.kind][0]) + r"[\w%-]+/", path):
        raise ValueError("Missing title or unexpected record link")
    stamp, displayed = one(r'<time [^>]*datetime="([^"]+)">([^<]+)</time>', article)
    day = datetime.fromisoformat(stamp).date()
    fmt = "%B %d, %Y" if args.kind == "court" else "%d %B %Y"
    if day != datetime.strptime(displayed, fmt).date() or day.year != args.year or day > today:
        raise ValueError("Inconsistent WorkSafe listing date")
    industry = plain(one(r'<p class="attributes">(.*?)</p>', article))
    row = dict(title=plain(title), url=ROOT + path, listed_date=day.isoformat(), industry=industry or None)
    if args.kind == "court":
        # A description may also quote the fine. Read the separate labelled field.
        _, tail = article.split("<!-- // end summary \\ -->")
        row["fine_text"] = plain(one(r"<p>Fine imposed:(.*?)</p>", tail)) or None
    else:
        tag, label = one(r'<p class="status-tag" data-status-tag="([^"]+)">([^<]+)</p>', article)
        if not plain(label) or plain(label).casefold() != tag.casefold():
            raise ValueError("Inconsistent undertaking status")
        row["undertaking_status"] = plain(label)
    return row


def parse(body, args, today, info):
    if "</html>" not in body or "\ufffd" in body:
        raise ValueError("Incomplete WorkSafe page")
    current = one(r'<a href="([^"]+)#main-content-link">Skip to Main Content</a>', body)
    if html.unescape(current) != path_for(args, args.page):
        raise ValueError("WorkSafe did not confirm the requested page")
    select = one(r'<select name="' + PAGES[args.kind][1] + r'"[^>]*>(.*?)</select>', body)
    years = re.findall(r'<option value="(\d{4})"', select)
    if str(args.year) not in years:
        raise InputError("Year unavailable in this index. Coverage unknown.")
    if one(r'<option value="(\d*)"[\s]+selected="selected"', select) != str(args.year):
        raise ValueError("Requested year was not selected")
    total = int(one(r"Found <strong>(\d+)</strong> results?", body))
    start = (args.page - 1) * 20
    if not total or start >= total:
        raise InputError("No matching page. Check year and page number.")
    cards = re.findall(r"<article [^>]*>(.*?)</article>", body, re.S)
    if (len(cards) != min(20, total - start) or len(cards) != body.count("<article ")
            or len(cards) != body.count("</article>")):
        raise ValueError("Incomplete WorkSafe listings")
    more = total > start + len(cards)
    controls = re.findall(r'<button title="Show more results"[^>]+data-link="([^"]+)"', body)
    expected = [path_for(args, args.page+1)] if more else []
    if [html.unescape(link) for link in controls] != expected:
        raise ValueError("Inconsistent WorkSafe pagination")
    rows = [record(card, args, today) for card in cards]
    if len({r["url"] for r in rows}) != len(rows):
        raise ValueError("Duplicate record links")
    info.update(index=args.kind, year=args.year, total=total, returned=len(rows), page=args.page,
                partial=len(rows) < total, next_page=args.page+1 if more else None, paging_complete=not more,
                update_date="unknown", notice=NOTICE)
    return result_envelope(rows, info)


def run(argv):
    info = provenance(ROOT + PAGES["court"][0], OWNER)
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("kind", choices=PAGES, metavar="INDEX", help="court or undertakings")
    parser.add_argument("year", type=int)
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        today = nztime.now().date()
        if not 1900 <= args.year <= today.year or not 1 <= args.page <= 100:
            raise InputError("Choose a non-future year and a page from 1 to 100")
        url = ROOT + path_for(args, args.page)
        info["source_url"] = url
        body = nzfetch.fetch_text(url, allowed_hosts={"www.worksafe.govt.nz"}, timeout=16, max_bytes=1_000_000)
        return parse(body, args, today, provenance(url, OWNER))
    except InputError as exc:
        return error_envelope(2, str(exc), info)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              info, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, str(exc), info)


def main(argv):
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{OWNER} | {meta['source_url']} | retrieved {meta['retrieved_at']}")
        print(f"Page {meta['page']} | {meta['returned']} of {meta['total']} | next page {meta['next_page']}")
        print(NOTICE)
        for row in data["results"]:
            print(row["listed_date"], row["title"], row["industry"] or "unknown", sep=" | ")
            if "fine_text" in row:
                print("  Fine imposed (WorkSafe wording)", row["fine_text"] or "unknown")
            else:
                print("  Undertaking status", row["undertaking_status"])
            print(" ", row["url"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
