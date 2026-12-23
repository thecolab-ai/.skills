#!/usr/bin/env python3
"""Read one page of published HDC decision index entries."""
import argparse
import html
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
import nztime  # noqa: E402

OWNER = "Health and Disability Commissioner"
ROOT = "https://www.hdc.org.nz"
PATH = "/decisions/search-decisions/"
URL = ROOT + PATH
FIELDS = {
    "group-providers": ("Group providers", "providers"),
    "occupations": ("Occupations", "occupations"),
    "rights": ("Rights", "rights"),
}
NOTICE = "Published decisions only. Tags do not establish a breach. Index update date and completeness unknown."


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def one(pattern, body):
    values = re.findall(pattern, body, re.S)
    if len(values) != 1:
        raise ValueError("Missing or repeated HDC field")
    return values[0]


def plain(text):
    result = " ".join(html.unescape(text).split())
    if not result:
        raise ValueError("Blank HDC field")
    return result


def filters(args):
    query = {"filter-year": args.year}
    for key, value in (("group-providers", args.provider), ("occupations", args.occupation), ("rights", args.right)):
        if value is not None:
            slug = re.sub(r"[^a-z0-9]+", "-", value.casefold()).strip("-")
            if key == "rights":
                valid = re.fullmatch(r"[0-9]+(?:(?:\([0-9a-z]+\))*|(?:-[0-9a-z]+)*)", value.casefold())
            else:
                valid = re.fullmatch(r"[a-z]+(?:(?: | - |-| & )[a-z]+)*(?: \([a-z]+\))?", value.casefold())
            if not valid:
                raise InputError("Supply the filter value from the HDC index")
            query["filter-" + key] = slug
    return query


def confirm(body, query):
    labels = {}
    for key in ["year", *FIELDS]:
        name = "filter-" + key
        field = one(r'<select name="' + name + r'"[^>]*>(.*?)</select>', body)
        selected = re.findall(r'<option value="([^"]*)" selected>([^<]+)</option>', field)
        if name in query:
            if len(selected) != 1 or selected[0][0] != query[name]:
                raise InputError(f"HDC did not select {key}. Check the year or filter on the index.")
            labels[key] = plain(selected[0][1])
        elif selected:
            raise ValueError("Unexpected additional HDC filter")
    return labels


def decision(path, card, labels, today):
    year = labels["year"]
    if not re.fullmatch(PATH + year + r"/[\w%-]+/", path):
        raise ValueError("Unexpected decision URL")
    title = plain(one(r'<h3 class="o-tile__heading">([^<]+)</h3>', card))
    date = plain(one(r'<div class="o-tile__text">([^<]+)</div>', card))
    listed = datetime.strptime(date.replace(" Sept ", " Sep "), "%d %b %Y").date()
    # HDC can publish a decision after its index year has ended.
    if listed.year < int(year) or listed > today:
        raise ValueError("Inconsistent HDC date")
    groups = {}
    for block in re.findall(r'<div class="o-tile__categories">(.*?)</div>', card, re.S):
        name = plain(one(r'<span class="o-tile__category-name">([^<]+)</span>', block))
        tags = [plain(t) for t in re.findall(r'<span class="o-tile__category">([^<]+)</span>', block)]
        if name in groups or name not in {v[0] for v in FIELDS.values()} or not tags:
            raise ValueError("Changed HDC categories")
        groups[name] = tags
    if sum(map(len, groups.values())) != card.count('class="o-tile__category"'):
        raise ValueError("Incomplete HDC tags")
    row = dict(title=title, listed_date=listed.isoformat(), url=ROOT + path)
    for key, (heading, output) in FIELDS.items():
        row[output] = groups.get(heading)
        if key in labels and labels[key] not in groups.get(heading, []):
            raise ValueError("Decision tags disagree with selected filters")
    return row


def parse(body, query, page, today, info):
    if "</html>" not in body or "\ufffd" in body or "Filter decisions</h2>" not in body:
        raise ValueError("Incomplete or corrupt HDC page")
    labels = confirm(body, query)
    cards = re.findall(r'<a class="o-tile o-tile--column t-border-hover" href="([^"]+)">(.*?)</a>', body, re.S)
    if not cards and "c-listing-pods" not in body:
        raise InputError("No matching listings visible. Try another filter or page. Coverage unknown.")
    if not 1 <= len(cards) <= 12 or len(cards) != body.count('class="o-tile__heading"'):
        raise ValueError("Missing or incomplete HDC listings")
    pages = 1
    summaries = re.findall(r"Page (\d+) of (\d+)", body)
    if summaries or "c-pagination" in body:
        if len(summaries) != 2 or summaries[0] != summaries[1] or body.count('class="c-pagination"') != 2:
            raise ValueError("Inconsistent HDC pagination")
        current, pages = map(int, summaries[0])
        if current != page or pages < page or (page < pages and len(cards) != 12):
            raise ValueError("Wrong or incomplete HDC page")
    elif page != 1:
        raise InputError("The index did not confirm the requested page")
    rows, skipped, seen = [], [], set()
    for position, (path, card) in enumerate(cards, 1):
        try:
            row = decision(path, card, labels, today)
        except ValueError:
            skipped.append(position)
            continue
        if path in seen:
            skipped.append(position)
            continue
        seen.add(path)
        rows.append(row)
    if not rows:
        raise ValueError("No readable HDC entries on this page")
    last = page == pages
    info.update(filters=labels, returned=len(rows), page=page, pages=pages, paging_complete=last,
                next_page=None if last else page + 1, partial=pages > 1 or bool(skipped),
                skipped=len(skipped), skipped_cards=skipped,
                total=12 * (page - 1) + len(rows) if last and not skipped else None,
                latest_data=max(r["listed_date"] for r in rows), notice=NOTICE)
    return result_envelope(rows, info)


def run(argv):
    info = provenance(URL, OWNER)
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("year", help="HDC listing year")
    parser.add_argument("--occupation")
    parser.add_argument("--provider", help="group provider category")
    parser.add_argument("--right", help="Code right, such as 4(1)")
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        today = nztime.now().date()
        if not re.fullmatch(r"[0-9]{4}", args.year) or not 1998 <= int(args.year) <= today.year or args.page < 1:
            raise InputError("Use a published year from 1998 onward and a positive page")
        query = filters(args)
        url = URL + "?" + urlencode(query) + (f"&page={args.page}" if args.page > 1 else "")
        info["source_url"] = url
        body = nzfetch.fetch_text(url, allowed_hosts={"www.hdc.org.nz"}, timeout=12, max_bytes=500_000)
        return parse(body, query, args.page, today, provenance(url, OWNER))
    except InputError as exc:
        return error_envelope(2, str(exc), info)
    except nzfetch.FetchError as exc:
        if args.page > 1 and exc.status == 404 and not exc.limited:
            return error_envelope(2, f"HDC page {args.page} not found. Check the page count on page 1.", info)
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              info, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, str(exc), info)


def main(argv):
    result = run(argv)
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], file=sys.stderr)
    else:
        meta = result["meta"]
        print(f"{OWNER} | {meta['source_url']} | retrieved {meta['retrieved_at']}")
        print(f"Page {meta['page']} of {meta['pages']} | {meta['returned']} of {meta['total'] or 'unknown'}")
        if meta["skipped"]:
            print(f"Partial results. Skipped {meta['skipped']} unreadable or duplicate cards at positions {meta['skipped_cards']}")
        print(NOTICE)
        for row in result["results"]:
            print(row["listed_date"], row["title"], row["url"], sep=" | ")
            for label, key in FIELDS.values():
                print(" ", label, ", ".join(row[key] or ["not listed"]))
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
