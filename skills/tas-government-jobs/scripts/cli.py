#!/usr/bin/env python3
"""Read Tasmanian Government job listings, including employment registers."""
import argparse
import html
import json
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "careers.jobs.tas.gov.au"
URL = f"https://{HOST}/jobs/search"
OWNER = "Tasmanian Government, Department of Premier and Cabinet"
LIMIT = 9


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def clean(text):
    return " ".join(html.unescape(text).split())


def card(article):
    def labels(key):
        pattern = rf'<span id="{key}_icon_text_[^"]+">([^<]+)</span>'
        values = [clean(v) for v in re.findall(pattern, article)]
        if not values or not all(values) or len(values) != article.count(f'id="{key}_icon_text_'):
            raise ValueError(f"missing or malformed {key}")
        return values

    (url, title), = re.findall(
        r'<a id="link_job_title_[^"]+" href="(https://careers\.jobs\.tas\.gov\.au/jobs/[a-z0-9-]+)">([^<]+)</a>',
        article)
    agency, = labels("dropdown_field_1")
    closing, = labels("closing_at")
    value, zone = closing.rsplit(" ", 1)
    if not clean(title) or zone not in ("AEST", "AEDT"):
        raise ValueError("unrecognised title or closing time")
    deadline = datetime.strptime(value, "Closing at: %d %b %Y - %I:%M%p")
    deadline = deadline.replace(tzinfo=timezone(timedelta(hours=10 if zone == "AEST" else 11)))
    return dict(title=clean(title), url=url, agency=agency, locations=labels("location"),
                employment_types=labels("employment_type"), closes_at=deadline.isoformat(), zone=zone)


def listings():
    jobs = []
    total = None
    for page in range(1, LIMIT + 1):
        if page > 1:
            time.sleep(5)
        url = URL if page == 1 else f"{URL}?page={page}"
        body = nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=10, max_bytes=1_000_000)
        if not body.strip():
            raise nzfetch.Blocked(f"empty response on page {page}, access may be restricted")
        if "</html>" not in body or "\ufffd" in body:
            raise ValueError(f"incomplete HTML on page {page}")
        counts = re.findall(r"Displaying <b>(\d+)&nbsp;-&nbsp;(\d+)</b> of <b>(\d+)</b> in total", body)
        if len(set(counts)) != 1:
            raise ValueError("missing or inconsistent page totals")
        first, last, size = map(int, counts[0])
        articles = re.findall(r"<article\b[^>]*>(.*?)</article>", body, re.S)
        if (total not in (None, size) or first != len(jobs) + 1 or not first <= last <= size
                or len(articles) != last - first + 1 or len(articles) != body.count("<article")):
            raise ValueError(f"listing count or range changed on page {page}")
        total = size
        jobs.extend(map(card, articles))
        links = set(re.findall(r'rel="next" href="([^"]+)"', body))
        if links != ({f"/jobs/search?page={page + 1}"} if last < size else set()):
            raise ValueError(f"unexpected next link on page {page}")
        if last == size:
            if len({r["url"] for r in jobs}) != total:
                raise ValueError("duplicate job across listings")
            return jobs, page
    raise ValueError(f"more than {LIMIT} pages, cannot verify all listings")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--agency", type=str.strip, help="exact agency label")
    parser.add_argument("--title", type=str.strip, help="text anywhere in title")
    parser.add_argument("--json", action="store_true", help="JSON is the default")
    meta = provenance(URL, OWNER, licence="Non-commercial use with attribution")
    try:
        args = parser.parse_args(argv)
        if "" in (args.title, args.agency):
            raise InvalidInput("empty search text")
        jobs, pages = listings()
        now = datetime.now(timezone.utc)
        for job in jobs:
            job["deadline_passed"] = datetime.fromisoformat(job["closes_at"]) <= now
        if all(r["deadline_passed"] for r in jobs):
            raise ValueError("all closing times have passed")
        meta.update(total=len(jobs), pages=pages, complete=True, availability="unknown",
                    retrieved_at=now.strftime("%Y-%m-%dT%H:%M:%SZ"))
        if args.agency and not any(r["agency"].casefold() == args.agency.casefold() for r in jobs):
            raise InvalidInput("agency absent from listings, found " + ", ".join(sorted({r["agency"] for r in jobs})))
        results = [r for r in jobs if (not args.agency or args.agency.casefold() == r["agency"].casefold())
                   and (not args.title or args.title.casefold() in r["title"].casefold())]
        if not results:
            raise InvalidInput("no advertised titles match the filters")
        meta["returned"] = len(results)
        return result_envelope(results, meta)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify job listings: {exc}", meta)


def main(argv):
    data = lookup(argv)
    print(json.dumps(data, ensure_ascii=False))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
