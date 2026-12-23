#!/usr/bin/env python3
"""Read one search page from NZ Government Jobs."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

BASE = "https://jobs.govt.nz/jobtools/"
SEARCH = BASE + "jncustomsearch.searchResults?in_organid=16563&in_jobDate=All"
LICENCE = "Job advertisement reuse requires permission from the advertising organisation."
PAGE_SIZE = 20


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def arguments(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--keywords", help="site keyword search (up to 60 characters)")
    parser.add_argument("--location", help="exact site location such as Auckland")
    parser.add_argument("--page", type=int, default=1, help="result page, starting at 1")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.page < 1 or args.page > 10000:
        parser.error("Use a page number from 1 to 10000")
    params = {"in_pg": (args.page - 1) * PAGE_SIZE}
    for key, value in (("in_skills", args.keywords), ("in_location", args.location)):
        if value is not None:
            if not 1 <= len(value.strip()) <= 60 or not value.isprintable() or '"' in value:
                parser.error("Use 1–60 printable characters without double quotes")
            params[key] = value.strip() if key == "in_skills" else f'"{value.strip()}"'
    return args.page, params


def require(pattern, source, field):
    match = re.search(pattern, source, re.I | re.S)
    if not match:
        raise ValueError(f"Missing or changed {field}")
    return match.groups()


def text(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", fragment)).split())


def parse_job(block, today):
    cells = re.findall(r'<td class="(job_\w+)">(.*?)</td>', block, re.I | re.S)
    if [key for key, _ in cells] != ["job_title", "job_location", "job_listed", "job_closing"]:
        raise ValueError("Unexpected job columns")
    title, location, listed, closing = [cell for _, cell in cells]
    link, name, agency = require(
        r'<div class="position">\s*<a href="([^"]+)"[^>]*>(.*?)</a>\s*</div>\s*<div>at (.*?)</div>',
        title, "position or agency")
    if re.fullmatch(r"/jobs/[\w%/.,()+-]+", link) and ".." not in link:
        url = "https://jobs.govt.nz" + link
    else:
        path, = require(r"^(jncustomsearch\.viewFullSingle\?in_organid=16563&amp;in_jnCounter=\d+)(?:&amp;.*)?$",
                        link, "vacancy link")
        url = BASE + html.unescape(path)
    if not all(text(value) for value in (name, agency, location)):
        raise ValueError("Missing position, agency or location")
    start = datetime.strptime(text(listed), "%d-%b-%Y").date()
    end = datetime.strptime(text(closing), "%d-%b-%Y").date()
    if not start <= today <= end:
        raise ValueError("Listing dates outside the current NZ date range, check the source page")
    return {"title": text(name), "agency": text(agency), "location": text(location),
            "listed": start.isoformat(), "closing": end.isoformat(),
            "url": url}


def parse_page(source, page, params, today, meta):
    if "in_location" in params:
        options, = require(r'<select name="in_location"[^>]*>(.*?)</select>', source, "location filter")
        supported = [html.unescape(v) for v in re.findall(r'<option\s+(?:selected )?value="([^"]+)"', options, re.I)]
        if not supported:
            raise ValueError("Missing site location options")
        if params["in_location"] not in supported:
            raise InvalidInput("Unknown location. Use an exact site value such as " + ", ".join(sorted(set(supported))[:8]))
        selected, = require(r'<option\s+selected value="([^"]*)"', options, "selected location")
        if html.unescape(selected) != params["in_location"]:
            raise ValueError("Site did not apply the requested location")
    if "in_skills" in params:
        keywords, = require(r'<input type="text" name="in_skills"\s+value="([^"]*)"', source, "keywords")
        if html.unescape(keywords) != params["in_skills"]:
            raise ValueError("Site did not echo the requested keywords")
    if '<p class="message">There are no jobs that match your search criteria.</p>' in source:
        raise InvalidInput("No jobs match this search or page")
    first, last, total = map(int, require(r"<h3>Results (\d+) to (\d+) of (\d+)</h3>", source, "result count"))
    count, = require(r'<h2 class="search_results">(\d+) jobs? available</h2>', source, "vacancy count")
    if (int(count) != total or first != params["in_pg"] + 1 or first > last
            or last != min(total, first + PAGE_SIZE - 1)):
        raise ValueError("Inconsistent totals or page range")
    table, = require(r'<table class="[^"]*\bjob_results"[^>]*>.*?<tbody>(.*?)</tbody>\s*</table>',
                     source, "complete jobs table")
    rows = [parse_job(row, today) for row in re.findall(r"<tr>(.*?)</tr>", table, re.I | re.S)]
    if len(rows) != last - first + 1 or len({r["url"] for r in rows}) != len(rows):
        raise ValueError("Incomplete or duplicate job listings")
    meta.update(total=total, page=page, first=first, last=last, returned=len(rows), complete=last == total,
                next_page=page + 1 if last < total else None, timezone="Pacific/Auckland",
                latest_data=max(r["listed"] for r in rows))
    return result_envelope(rows, meta)


def run(argv):
    meta = provenance(SEARCH, "Public Service Commission", licence=LICENCE)
    try:
        page, params = arguments(argv)
        meta["source_url"] = SEARCH + "&" + urlencode(params)
        body = nzfetch.fetch_text(meta["source_url"], timeout=12, allowed_hosts={"jobs.govt.nz"}, max_bytes=1_000_000)
        return parse_page(body, page, params, datetime.now(NZ).date(), meta)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.Blocked as exc:
        return error_envelope(4, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (nzfetch.UnexpectedReply, ValueError) as exc:
        return error_envelope(6, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(5, f"network error: {exc}", meta, retry_after=exc.retry_after)


def main(argv):
    payload = run(argv)
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], file=sys.stderr)
    else:
        m = payload["meta"]
        print(f"{m['publisher']} • results {m['first']}–{m['last']} of {m['total']} • dates in NZ time")
        print(f"{m['source_url']} • retrieved {m['retrieved_at']}")
        for job in payload["results"]:
            print(f"\n{job['title']} • {job['agency']} • {job['location']}")
            print(f"Listed {job['listed']} • closing {job['closing']}\n{job['url']}")
        print("Last page" if m["complete"] else f"Next page: --page {m['next_page']}")
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
