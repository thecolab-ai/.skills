#!/usr/bin/env python3
"""Read one keyword search page from WA Government Jobs."""
import argparse
import html
import json
import re
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.parse import urlencode

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

SEARCH = "https://search.jobs.wa.gov.au/jobs/search"
OWNER = "Government of Western Australia"
AWST = timezone(timedelta(hours=8), "AWST")
NOTE = ("Keyword search may return related locations, pools or registers. Listing currency unknown. "
        "Card closing times may be placeholders for ongoing pools. Check the linked advert. No page update date supplied.")


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def page_range(summary):
    if summary == "No results found":
        raise InvalidInput("No results for this keyword or page")
    if summary == "Displaying 1 entry":
        return 1, 1, 1
    match = re.fullmatch(r"Displaying all (\d+) entries", summary)
    if match:
        total = int(match[1])
        return 1, total, total
    match = re.fullmatch(r"Displaying (\d+) - (\d+) of (\d+) in total", summary)
    if not match:
        raise ValueError("Unrecognised job totals")
    return tuple(map(int, match.groups()))


def job(article, now):
    (url, title), = re.findall(
        r'<a id="link_job_title_[0-9_]+" href="(https://search\.jobs\.wa\.gov\.au/jobs/[-a-zA-Z0-9_]+)">(.*?)</a>',
        article, re.S)
    values = {}
    for item in re.findall(r"<li\b[^>]*>(.*?)</li>", article, re.S):
        label = re.search(r'aria-label="([^"]+)"', item)
        if label:
            values.setdefault(label[1], []).append(text(item))
    agency, = values["Department"]
    location, = values["Location Description"]
    employment = values["Employment type"]
    if not all((text(title), agency, location, *employment)):
        raise ValueError("Incomplete job listing")
    stamp, = re.findall(r'<span id="closing_at_icon_text_[^"]+">([^<]+)</span>', article)
    closes = datetime.strptime(text(stamp), "Closing at: %b %d %Y - %H:%M AWST").replace(tzinfo=AWST)
    return dict(title=text(title), agency=agency, location=location, employment_types=employment,
                listed_closing_awst=closes.isoformat(), listed_time_passed=closes <= now, url=url)


def parse(page, query, number, now):
    echo, = re.findall(r'<input [^>]*name="query"[^>]*value="([^"]*)"', page)
    if html.unescape(echo) != query or "</html>" not in page:
        raise ValueError("Search not applied or page incomplete")
    top, bottom = map(text, re.findall(r'<div class="table-counts"[^>]*>(.*?)</div>', page, re.S))
    if top != bottom:
        raise ValueError("Job counts disagree")
    first, last, total = page_range(top)
    cards = re.findall(r'<article class="col-12 job-search-results-card-col"[^>]*>(.*?)</article>', page, re.S)
    if first != 1 + (number - 1) * 20 or last != min(total, number * 20) or not first <= last <= total:
        raise ValueError("Requested job page does not match the published range")
    if len(cards) != last - first + 1 or len(cards) != page.count('<a id="link_job_title_'):
        raise ValueError("Incomplete job page")
    rows = [job(card, now) for card in cards]
    if len({r["url"] for r in rows}) != len(rows):
        raise ValueError("Repeated advert on job page")
    return rows, total, last


def run(argv):
    meta = provenance(SEARCH, OWNER)
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("query", help="keyword, location or agency as entered on the job board")
    parser.add_argument("--page", type=int, default=1, help="1-based page of 20 adverts")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        query = args.query.strip()
        if args.page < 1 or not query.isprintable() or not 1 <= len(query) <= 100:
            raise InvalidInput("Use a positive page and a search of 1 to 100 printable characters")
        url = SEARCH + "?" + urlencode({"page": args.page, "query": query})
        meta = provenance(url, OWNER, licence="Copyright Government of Western Australia")
        page = nzfetch.fetch_text(url, allowed_hosts={"search.jobs.wa.gov.au"}, timeout=20, max_bytes=2_000_000)
        now = datetime.now(timezone.utc)
        meta["retrieved_at"] = now.isoformat(timespec="seconds").replace("+00:00", "Z")
        rows, total, last = parse(page, query, args.page, now)
        meta.update(query=query, page=args.page, total=total, returned=len(rows), paging_finished=last == total,
                    next_page=args.page + 1 if last < total else None, timezone="AWST (UTC+8)", note=NOTE)
        return result_envelope(rows, meta)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except (ValueError, KeyError) as exc:
        return error_envelope(6, f"Unverified WA Government Jobs page: {exc}", meta)


def main(argv):
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(OWNER, meta["source_url"], meta["retrieved_at"], sep=" | ")
        print(f'Page {meta["page"]}, {meta["returned"]} of {meta["total"]}. Next page {meta["next_page"] or "none"}.')
        print(NOTE)
        for row in data["results"]:
            print(row["title"], row["agency"], row["location"], sep=" | ")
            print(", ".join(row["employment_types"]))
            label = "Listed time passed" if row["listed_time_passed"] else "Listed closing time"
            print(label, row["listed_closing_awst"], "AWST", row["url"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
