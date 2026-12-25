#!/usr/bin/env python3
"""Read one search page of NZ Advertising Standards Authority decisions."""
import argparse
import html
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlencode

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

SEARCH = "https://asa.co.nz/decisions/search-browse-decisions/"
OWNER = "Advertising Standards Authority"
NOTE = ("Recent listings only. Dates and outcomes are as labelled in the listing. "
        "Check linked decisions for details and any appeals.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", markup)).split())


def fields(article):
    # Only use a labelled heading block. An appeal summary may describe
    # several earlier rulings with entirely different dates and outcomes.
    for block in re.findall(r"<p\b[^>]*>(.*?)</p>", article, re.S):
        lines = [plain(line) for line in re.split(r"<br\s*/?>", block)]
        if not any(c.isalpha() for c in "".join(lines)):
            continue
        if not re.match(r"(?:(?:competitor )?complaint|appeal) number\s*:", lines[0], re.I):
            return {}
        values = {}
        for line in lines:
            label, sep, value = line.partition(":")
            if not line:
                continue
            key = label.strip().lower()
            if not sep or key in {"complaint", "summary", "reasons", "background"}:
                break
            if key in {"date", "date of decision", "date of meeting", "date of meetings"}:
                values["date_label"] = label.strip()
                key = "date"
            if key not in {"complaint number", "competitor complaint number", "appeal number",
                           "advertiser", "date", "outcome"}:
                # Other labels vary by medium. A publisher is not necessarily the advertiser.
                continue
            if key in values:
                raise ValueError("Repeated ASA listing field")
            values[key] = value.strip() or None
            if key == "outcome":
                break
        return values
    return {}


def decision(article):
    titles = re.findall(r'<h2>\s*<a href="(https://asa\.co\.nz/decision/[\w%.-]+/)">([^<]+)</a>', article)
    if len(titles) != 1 or not plain(titles[0][1]):
        raise ValueError("Missing or unexpected ASA title or decision link")
    url, title = titles[0]
    info = fields(article)
    competitor = info.get("competitor complaint number")
    return dict(title=plain(title), url=url, complaint_number=info.get("complaint number", competitor),
                competitor_complaint_number=competitor,
                appeal_number=info.get("appeal number"), advertiser=info.get("advertiser"),
                date_label=info.get("date_label"),
                date=info.get("date"), outcome=info.get("outcome"))


def parse(body, keyword, page):
    if "</html>" not in body or "\ufffd" in body:
        raise ValueError("Incomplete ASA search page")
    source = body
    body = re.sub(r"<!--.*?-->", "", body, flags=re.S)
    echo = re.findall(r'"values":(\[(?:"(?:[^"\\]|\\.)*")?\]),"uid":\d+,"urlName":"s"', body)
    if len(echo) != 1 or empty_page.no_error(json.loads(echo[0])) != ([keyword] if keyword else []):
        raise ValueError("The search did not confirm the requested keyword")
    stats = re.findall(r'"currentPage":(\d+),"maxPages":(\d+),"postsPerPage":(\d+),"foundPosts":(\d+)', body)
    if len(stats) != 1:
        raise ValueError("Missing or repeated ASA pagination information")
    current, pages, size, total = map(int, stats[0])
    if size != 20 or current != page or pages != (total + size - 1) // size:
        raise ValueError("Inconsistent ASA search page or totals")
    empty_page.loaded(source)
    if page >= pages:
        empty_page.whole_list(source, current=page)
    body = re.sub(r"<(script|style|template)\b[^>]*>.*?</\1>", "", body, flags=re.I | re.S)
    cards = re.findall(r'<article class="search-filter-result [^"]* type-decision [^"]*">(.*?)</article>', body, re.S)
    empty = re.search(r"<(p|div)\b[^>]*>\s*No results found\.\s*</\1>", body)
    if empty:
        if page != 1 or total or re.search(r"<article\b|search-filter-result|type-decision", body):
            raise ValueError("Conflicting ASA search results")
        if keyword:
            # The keyword is only in the page's scripts. Nothing displayed says what was searched for.
            raise ValueError("ASA shows no results, but not for which keyword")
        empty_page.check(source, region="div.search-filter-query", notice="No results found.")
        return [], 0, 0
    if page > pages or len(cards) != min(size, total - size * (page - 1)) or len(cards) != body.count("<article "):
        raise ValueError("Incomplete ASA decision listing")
    rows = [decision(card) for card in cards]
    if len({r["url"] for r in rows}) != len(rows):
        raise ValueError("Duplicate decision links on this page")
    return rows, total, pages


def run(argv):
    meta = provenance(SEARCH, OWNER)
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--keyword", help="ASA keyword search, including complaint references")
    parser.add_argument("--page", type=int, default=1, help="One page of 20 results, starting at 1")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = args.keyword.strip() if args.keyword is not None else None
        if term is not None and (not term or not term.isprintable() or len(term) > 160):
            raise InputError("Enter a keyword of 1 to 160 printable characters")
        if not 1 <= args.page <= 10000:
            raise InputError("Page must be between 1 and 10000")
        url = SEARCH + (f"page/{args.page}/" if args.page > 1 else "")
        if term:
            url += "?" + urlencode({"_s": term})
        meta["source_url"] = url
        body = nzfetch.fetch_text(url, allowed_hosts={"asa.co.nz"}, timeout=15, max_bytes=1_200_000, same_page=True)
        meta = provenance(url, OWNER)
        rows, total, pages = parse(body, term, args.page)
        meta.update(page=args.page, pages=pages, returned=len(rows), total=total,
                    paging_complete=pages <= 1, next_page=args.page + 1 if args.page < pages else None,
                    listing_update_date="unknown", note=NOTE)
        if not rows:
            meta["note"] += " No decisions listed. Check the ASA for other decisions."
        return result_envelope(rows, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, str(exc), meta)


def main(argv):
    result = run(argv)
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], file=sys.stderr)
    else:
        meta = result["meta"]
        print(f"{OWNER} | listing update unknown | retrieved {meta['retrieved_at']}")
        print(meta["source_url"])
        coverage = "complete" if meta["paging_complete"] else "partial"
        print(f"Page {meta['page']}/{meta['pages']} | {meta['returned']} of {meta['total']} | {coverage}")
        print(meta["note"])
        for row in result["results"]:
            print(row["title"], "| Advertiser", row["advertiser"] or "unknown")
            competitor = row["competitor_complaint_number"]
            if row["complaint_number"] and row["complaint_number"] != competitor:
                print("  Complaint number", row["complaint_number"])
            if competitor:
                print("  Competitor complaint number", competitor)
            if row["appeal_number"]:
                print("  Appeal number", row["appeal_number"])
            print(" ", row["date_label"] or "Date", row["date"] or "unknown", "| Outcome", row["outcome"] or "unknown")
            print(" ", row["url"])
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
