#!/usr/bin/env python3
"""Read one page of current Australian Government GrantConnect opportunities."""
import argparse
import html
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

OWNER = "Australian Government Department of Finance"
HOST = "www.grants.gov.au"
ROOT = "https://" + HOST
SOURCE = ROOT + "/Go/List"
SIZE = 15
ID = r"GO[0-9]{1,10}"
CREDIT = "GrantConnect, Australian Government Department of Finance (CC BY 3.0 AU with exceptions)"


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def query(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--keyword", help="all words across agency, title, description or category")
    group.add_argument("--go-id", help="exact opportunity ID, e.g. GO8141")
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    params = {}
    if args.keyword is not None:
        keyword = args.keyword.strip()
        if not keyword.isprintable() or not 1 <= len(keyword) <= 255 or not any(c.isalnum() for c in keyword):
            raise InvalidInput("Enter a keyword with letters or digits, up to 255 printable characters")
        params["Keyword"] = keyword
    if args.go_id is not None:
        if not re.fullmatch(ID, args.go_id.upper()):
            raise InvalidInput("Use GO followed by digits")
        params["GoId"] = args.go_id.upper()
    if params:
        params["KeywordTypeSearch"] = "AllWord"
    if not 1 <= args.page <= 10000:
        raise InvalidInput("Page must be between 1 and 10000")
    if args.page > 1:
        params["page"] = args.page
    return params


def plain(value):
    return " ".join(html.unescape(re.sub("<[^>]+>", "", value)).split())


def closing(value, now):
    if value == "Ongoing":
        return None
    clock = datetime.strptime(value, "%d-%b-%Y %I:%M %p (ACT Local Time)")
    zone = ZoneInfo("Australia/Sydney")
    local = clock.replace(tzinfo=zone)
    if local.utcoffset() != local.replace(fold=1).utcoffset():
        raise ValueError("ambiguous or missing ACT clock time")
    if local <= now:
        raise ValueError("current list includes a past closing time")
    return local.isoformat(timespec="minutes")


def opportunity(article, now):
    heading, = re.findall(r'<p [^>]*role="heading"[^>]*>(.*?)</p>', article, re.S)
    matches = re.findall(r'<span>([^<]+):</span>\s*<div class="list-desc-inner">(.*?)</div>', article, re.S)
    fields = {plain(k): v for k, v in matches}
    if len(matches) != len(fields):
        raise ValueError("repeated grant field")
    link, = re.findall(r'href="(/Go/Show\?GoUuid=[a-f0-9-]{36})"', fields["GO ID"])
    go_id = plain(fields["GO ID"])
    title = plain(heading)
    agency = plain(fields["Agency"])
    category = plain(fields["Primary Category"])
    if not re.fullmatch(ID, go_id) or not all((title, agency, category)):
        raise ValueError("incomplete opportunity")
    label = plain(fields["Close Date & Time"])
    return dict(go_id=go_id, title=title, agency=agency, primary_category=category,
                close_label=label, closes_at=closing(label, now), opportunity_url=ROOT + link)


def lookup(params):
    url = SOURCE + ("?" + urlencode(params) if params else "")
    page = params.get("page", 1)
    doc = nzfetch.fetch_text(url, allowed_hosts={HOST}, max_bytes=2_000_000, timeout=15)
    if "</html>" not in doc or "\ufffd" in doc or not re.search(r"<h1>\s*Current Grant Opportunity List\s*</h1>", doc):
        raise ValueError("incomplete list or service offline")
    for key in ("GoId", "Keyword"):
        tag, = re.findall(r'<input name="' + key + r'"[^>]*>', doc)
        echo = re.search(r'value="([^"]*)"', tag)
        if (html.unescape(echo[1]) if echo else "") != params.get(key, ""):
            raise ValueError("search filter not applied")
    if "Keyword" in params and '<option selected="selected" value="AllWord">' not in doc:
        raise ValueError("keyword search mode changed")
    blocks = re.findall(r"<article\b[^>]*>(.*?)</article>", doc, re.S)
    if not blocks and "There are no results that match your selection." in doc:
        if page > 1 or "GoId" in params or "Keyword" in params:
            raise InvalidInput("No current opportunities on that page. Check filter or page number.")
        raise ValueError("empty current list")
    summary, = re.findall(r"Showing (\d+)-(\d+) of <strong>(\d+)</strong> records?", doc)
    start, end, total = map(int, summary)
    if (start != SIZE * (page - 1) + 1 or end != min(total, page * SIZE)
            or not blocks or len(blocks) != end - start + 1 or len(blocks) != doc.count("<article")
            or ('aria-label="Next Page"' in doc) != (end < total)):
        raise ValueError("inconsistent page range, next link or grant count")
    now = datetime.now(timezone.utc)
    rows = [opportunity(block, now) for block in blocks]
    ids = {row["go_id"] for row in rows}
    if len(ids) != len(rows) or ("GoId" in params and (ids != {params["GoId"]} or total != 1)):
        raise ValueError("unexpected grant IDs")
    meta = provenance(url, OWNER, licence="CC BY 3.0 AU with exceptions")
    meta.update(attribution=CREDIT, data_date=None, closing_zone="Australia/Sydney (ACT local time)",
                page=page, pages=(total + SIZE - 1) // SIZE, total=total, returned=len(rows),
                next_page=page + 1 if end < total else None, paging_finished=end == total,
                partial=len(rows) < total)
    return result_envelope(rows, meta)


def run(argv):
    def fail(code, message, exc=None):
        return error_envelope(code, message, provenance(SOURCE, OWNER),
                              retry_after=getattr(exc, "retry_after", None))

    try:
        return lookup(query(argv))
    except InvalidInput as exc:
        return fail(2, str(exc))
    except nzfetch.Blocked as exc:
        return fail(4, f"network error: blocked: {exc}", exc)
    except nzfetch.FetchError as exc:
        return fail(5, f"network error: {exc}", exc)
    except (ValueError, KeyError, TypeError) as exc:
        return fail(6, f"Cannot verify GrantConnect page: {exc}")


def main(argv):
    result = run(argv)
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], file=sys.stderr)
    else:
        meta = result["meta"]
        print(f"{CREDIT} · page {meta['page']}/{meta['pages']} · {meta['returned']} of {meta['total']}")
        for r in result["results"]:
            print(f"\n{r['go_id']} · {r['title']}\n{r['agency']} · {r['primary_category']}")
            print(f"Close date & time: {r['close_label']}\n{r['opportunity_url']}")
        print(f"List update date unknown · retrieved {meta['retrieved_at']} · {meta['source_url']}")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
