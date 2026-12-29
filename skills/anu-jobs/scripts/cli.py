#!/usr/bin/env python3
"""Read the ANU public jobs board or a single advertisement."""
import unicodedata
import argparse
import html
import json
import re
import sys
import time
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

ROOT = "https://jobs.anu.edu.au/jobs/"
URL = ROOT + "search"
OWNER = "The Australian National University"
LICENCE = "ANU copyright, personal non-commercial use only"
SLUG = re.compile(r"[a-z0-9][a-z0-9-]{0,255}")
FIELD = re.compile(r'<li class="job-component-icon-and-text job-component-([\w-]+)">'
                   r'\s*<i [^>]+></i>\s*<span[^>]*>([^<>]+)</span>\s*</li>')


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def fetch_page(url):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={"jobs.anu.edu.au"}, max_bytes=1_000_000, timeout=14,
        expect_json=False)
    requested, received = urlsplit(url), urlsplit(final)
    query = parse_qsl(received.query, keep_blank_values=True, strict_parsing=True)
    # A populated first page proves its position again through the range checks.
    # An empty block can also be returned for an out-of-range page.
    if url == URL and query == [("page", "1")] and b'<article ' in body and b'No results found' not in body:
        query = []
    if (received.scheme != "https" or received.hostname != requested.hostname
            or received.path.removesuffix("/") != requested.path.removesuffix("/")
            or sorted(query) != sorted(parse_qsl(requested.query))):
        raise ValueError("Redirect changed the requested jobs page")
    return body.decode("utf-8", "replace")


def fetch(url, canonical):
    page = fetch_page(url)
    if not page.strip():
        raise nzfetch.FetchError("empty response from ANU, try a home connection")
    if (f'<link href="{canonical}" rel="canonical"' not in page or "</html>" not in page
            or "\ufffd" in page):
        raise ValueError("unrecognised or incomplete ANU page")
    return page


def label(text):
    value = " ".join(html.unescape(text).split())
    if not value:
        raise ValueError("missing label")
    return value


def fields(block, required, closing):
    items = FIELD.findall(block)
    if len(items) != block.count('job-component-icon-and-text'):
        raise ValueError("incomplete job labels")
    values = {}
    for key, raw in items:
        values.setdefault(key, []).append(label(raw))
    if set(values) - {closing} != required:
        raise ValueError("job fields changed")
    if len(values.get(closing, [])) != len(re.findall(r"Closing (?:on|at):", block)) or len(values.get(closing, [])) > 1:
        raise ValueError("unexpected deadline label")
    return values


def parse_card(card, today):
    card = visible_html(card)
    (url, title), = re.findall(r'<h3 class="card-title job-search-results-card-title">\s*'
                               r'<a [^>]*href="([^"]+)">([^<>]+)</a>\s*</h3>', card)
    slug = url.removeprefix(ROOT)
    if not SLUG.fullmatch(slug) or url != ROOT + slug or card.count(f'href="{url}"') != 2:
        raise ValueError("unverified job link")
    values = fields(card, {"category", "employment-type", "dropdown-field-1"}, "closing-on")
    closing = values.get("closing-on", [None])[0]
    past = None
    if closing:
        past = datetime.strptime(closing, "Closing on: %b %d %Y").date() < today
    return dict(title=label(title), slug=slug, url=url, categories=values["category"],
                employment_types=values["employment-type"], classifications=values["dropdown-field-1"],
                closing_on=closing, closing_date_in_past=past)


class BoardGuard(HTMLParser):
    def __init__(self):
        super().__init__()
        self.targets = set()
        self.hidden = []

    def handle_starttag(self, tag, attrs):
        if any(k == "rel" and v and "next" in v.casefold().split() for k, v in attrs):
            self.targets.add(dict(attrs).get("href"))
        fields = dict(attrs)
        if tag in {"area", "base", "br", "col", "embed", "hr", "img", "input", "link",
                   "meta", "param", "source", "track", "wbr"}:
            return
        if (self.hidden or "hidden" in fields or fields.get("aria-hidden") == "true"
                or re.search(r"display\s*:\s*none|visibility\s*:\s*hidden", fields.get("style") or "", re.I)):
            self.hidden.append(tag)

    def handle_endtag(self, tag):
        if self.hidden and self.hidden[-1] == tag:
            self.hidden.pop()

    def handle_data(self, data):
        if self.hidden and data.strip() == "No results found":
            raise ValueError("Hidden absence message")


def board(today, skipped=None):
    if skipped is None:
        skipped = []
    rows = []
    seen = set()
    total = None
    for number in range(1, 11):
        if number > 1:
            time.sleep(5)
        page = fetch(URL if number == 1 else f"{URL}?page={number}", URL)
        page = re.sub(r"<!--.*?-->|<(script|style|template|noscript)\b.*?</\1>", "", page, flags=re.I | re.S)
        links = BoardGuard()
        links.feed(page)
        links.close()
        if "<p>No results found</p>" in page:
            # ANU also sends this block beyond the last page. Never end a partial scan here.
            empty = (r'data-jobs--search-target="jobsSearchResults"[^>]*>\s*'
                     r'<div class="row job-search-results-card-row">\s*</div>\s*'
                     r"<div class='bottom-pagination'>\s*"
                     r'<div class="row pagination-container">\s*<div class="col-md-4">\s*'
                     r'<div class="table-counts" role="alert" aria-live="polite">\s*'
                     r'<p>No results found</p>(?:\s*</div>){5}')
            if (number != 1 or links.targets or not re.search(empty, page) or page.count("<p>No results found</p>") != 1
                    or page.count('class="table-counts"') != 1
                    or page.count('class="row job-search-results-card-row"') != 1
                    or re.search(r"""<article|Displaying <b>|job-search-results-card-title|"""
                                 r"""href=['"](?:https://jobs\.anu\.edu\.au)?/jobs/(?!search['"])|"""
                                 r"""unavailable|unable to load|error loading|maintenance|service outage|"""
                                 r"""something went wrong|try again later|>\s*Next\b""", page, re.I)):
                raise ValueError("Conflicting or incomplete empty job board")
            return [], 1
        span, = re.findall(r'Displaying <b>(\d+)&nbsp;-&nbsp;(\d+)</b> of <b>(\d+)</b> in total', page)
        start, end, size = map(int, span)
        cards = re.findall(r'<article class="col-12 job-search-results-card-col"[^>]*>(.*?)</article>', page, re.S)
        if (not cards or start != len(rows) + len(skipped) + 1 or end != start + len(cards) - 1 or end > size
                or len(cards) != page.count("<article") or total not in (None, size)):
            raise ValueError("incomplete or changing board")
        total = size
        for index, card in enumerate(cards, start):
            link = re.search(r'<h3\b[^>]*>\s*<a [^>]*href="' + re.escape(ROOT) + r'([a-z0-9-]+)"', card)
            if link:
                if link[1] in seen:
                    raise ValueError("repeated advert")
                seen.add(link[1])
            try:
                rows.append(parse_card(card, today))
            except ValueError:
                skipped.append(f"advert {index}" + (f" ({link[1]})" if link else ""))
        next_path = f"/jobs/search?page={number + 1}"
        expected = {next_path} if end < total else set()
        if links.targets != expected or (end == total and f'href="{next_path}"' in page):
            raise ValueError("unexpected pagination")
        if end == total:
            if not rows:
                raise ValueError("no readable job cards")
            return rows, number
    raise ValueError("more than ten pages")


def advert_facts(page):
    """Only labelled facts from the opening paragraph, never the advert body."""
    keys = {"classification": "classification", "classifications": "classification",
            "salary package": "salary_package", "salary": "salary_package", "terms": "terms"}
    facts = dict.fromkeys(keys.values())
    page = re.sub(r"<!--.*?-->|<(script|style|template|noscript)\b.*?</\1>", "", page, flags=re.I | re.S)
    paragraphs = re.findall(r'<div (?:id="[^"]+" )?class="job-description">\s*<p>(.*?)</p>', page, re.S)
    if len(paragraphs) != 1:
        return facts
    seen = set()
    for line in re.split(r"<br\s*/?>", paragraphs[0]):
        match = re.fullmatch(r"\s*<strong>([^<:]+):?\s*</strong>\s*:?\s*(.*)", line, re.S)
        if not match:
            continue
        key = keys.get(plain(match[1]))
        if key:
            value = " ".join(html.unescape(match[2]).split())
            contact = re.search(r"@|\b(?:contact|phone|mobile|email|telephone)\b|"
                                r"(?:\+|\b0)(?:[ ()-]*\d){8}", value, re.I)
            valid = key not in seen and 0 < len(value) <= 250 and not contact and not re.search("[<>]", value)
            facts[key] = value if valid else None
            seen.add(key)
    return facts


def advert(url, now):
    page = fetch(url, url)
    title, = re.findall(r'<h3 [^>]*class="job-title">([^<>]+)</h3>', page)
    raw, = re.findall(r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', page, re.S)
    posting = json.loads(raw)
    if (not isinstance(posting, dict) or posting.get("@type") != "JobPosting"
            or posting.get("title") != label(title)):
        raise ValueError("inconsistent advertisement")
    posted = posting.get("datePosted")
    if not isinstance(posted, str) or datetime.strptime(posted, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc) > now:
        raise ValueError("invalid posting date")
    block, = re.findall(r'(<div class="job-component-details .*?)<turbo-frame', page, re.S)
    values = fields(block, {"requisition-identifier", "location", "employment-type"}, "closing-at")
    reference, = values["requisition-identifier"]
    closing = values.get("closing-at", [None])[0]
    past = None
    if closing:
        stamp, zone = closing.rsplit(" ", 1)
        local = datetime.strptime(stamp, "Closing at: %b %d %Y - %H:%M").replace(tzinfo=now.tzinfo)
        if (local.tzname() != zone or local.utcoffset() != local.replace(fold=1).utcoffset()):
            raise ValueError("unexpected Canberra closing time or zone")
        past = local <= now
    return dict(title=label(title), reference=reference, url=url, locations=values["location"],
                employment_types=values["employment-type"], posted_at=posted, closing_at=closing,
                closing_time_passed=past, **advert_facts(page))


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--title", type=plain, help="title substring, matched locally")
    mode.add_argument("--job", help="exact slug or public URL from an ANU board result")
    parser.add_argument("--json", action="store_true", help="JSON is the default")
    url = URL
    meta = provenance(url, OWNER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        now = datetime.now(ZoneInfo("Australia/Sydney"))
        latest = None
        skipped = []
        if args.job is not None:
            slug = args.job.removeprefix(ROOT)
            if not SLUG.fullmatch(slug) or slug == "search":
                raise InvalidInput("expected an ANU job slug or exact advert URL")
            url = ROOT + slug
            meta["source_url"] = url
            record = advert(url, now)
            results, pages, total = [record], 1, 1
            latest = record["posted_at"]
        else:
            if args.title == "":
                raise InvalidInput("empty title")
            rows, pages = board(now.date(), skipped)
            total = len(rows) + len(skipped)
            results = [r for r in rows if not args.title or args.title in plain(r["title"])]
            if skipped and not results:
                raise ValueError("cannot confirm matches, unreadable " + ", ".join(skipped))
            if total and not results:
                raise InvalidInput("no advertised title matches")
        meta = provenance(url, OWNER, licence=LICENCE)
        meta.update(latest_data=latest, latest_data_kind="posting time UTC" if latest else "unknown",
                    pages=pages, paging_complete=True, total=total, returned=len(results),
                    partial=bool(skipped), skipped=skipped, skipped_count=len(skipped),
                    timezone="Australia/Sydney", availability="unknown",
                    warning="Listings can be stale. Confirm any deadline in the advertisement. "
                            "Missing dates are unknown. Structured expiry may differ from visible labels.")
        if skipped:
            meta["warning"] += " Some adverts could not be read. Matches may be incomplete."
        if not total:
            meta["warning"] += " No jobs listed. Confirm vacancies with ANU."
        return result_envelope(results, meta)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "missing Canberra time zone data", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, RecursionError) as exc:
        return error_envelope(6, f"Cannot verify ANU job data: {exc}", meta)


def main(argv):
    data = lookup(argv)
    print(json.dumps(data, ensure_ascii=False))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
