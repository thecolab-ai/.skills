#!/usr/bin/env python3
"""Read one NZ Health Consultation Hub search page, optionally verifying one notice's dates."""
import argparse
from collections import Counter
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import time
import unicodedata
from urllib.parse import parse_qs, urlencode, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from nztime import NZ
import nzfetch  # noqa: E402

HOST = "consult.health.govt.nz"
BASE = "https://" + HOST + "/"
FINDER = BASE + "consultation_finder/"
OWNER = "New Zealand Ministry of Health"
SIZE = 30
NOTE = ("NZ calendar dates. Listing cards usually give only one date. Null means unknown. "
        "Check the linked notice for exact times and whether feedback is still accepted.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def fetch_text(url, **kwargs):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, **kwargs)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != HOST or actual.port not in (None, 443)
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")
            or parse_qs(actual.query, keep_blank_values=True) != parse_qs(expected.query, keep_blank_values=True)):
        raise ValueError("Redirect changed the requested URL or filters")
    return body.decode("utf-8")


def fetch(url):
    page = fetch_text(url, allowed_hosts={HOST}, timeout=18, max_bytes=600_000)
    if "</html>" not in page or ("\ufffd" in page and not url.startswith(FINDER)):
        raise ValueError("Incomplete page")
    return page


def today():
    return datetime.now(NZ).date().isoformat()


def dates(labels, state):
    result = dict(opening_date=None, closing_date=None)
    valid = {"open": ("Opened", "Closes"), "closed": ("Opened", "Closed"),
             "forthcoming": ("Opens", "Closes")}
    if state not in valid:
        raise ValueError("Unknown consultation state")
    for line in labels:
        key, value = clean(line).split(" ", 1)
        field = "opening_date" if key.startswith("Open") else "closing_date"
        if key not in valid[state] or result[field]:
            raise ValueError("Inconsistent date labels")
        try:
            day = datetime.strptime(value, "%d %B %Y")
        except ValueError:
            day = datetime.strptime(value, "%d %b %Y")
        result[field] = day.date().isoformat()
    start, end = result.values()
    now = today()
    if ((start and end and start > end) or (state == "closed" and (not end or end > now))
            or (state == "open" and start and start > now)
            or (state == "forthcoming" and not start)):
        raise ValueError("Stale or inconsistent consultation dates")
    return result


def parse(page, number, status, keyword=None, *, skipped=None):
    if skipped is None:
        skipped = []
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.S | re.I)
    if re.search(r"<(?:h1|title)\b[^>]*>[^<]*(?:service unavailable|internal server error|bad gateway)", page, re.I):
        raise ValueError("Finder outage heading")
    listing, = re.findall(r'<ul id="consultations"[^>]*>(.*?)</ul>', page, re.S)
    if "\ufffd" in page and page.count("\ufffd") != listing.count("\ufffd"):
        raise ValueError("Unreadable finder page")
    if keyword or not listing.strip() or 'id="basic_search_text"' in page:
        field, = re.findall(r'<input\b[^>]*name="keyword"[^>]*id="basic_search_text"[^>]*>', page)
        values = re.findall(r'value="([^"]*)"', field)
        if [html.unescape(v) for v in values] != ([keyword] if keyword else []):
            raise ValueError("Keyword not applied")
    if status or not listing.strip() or '<select name="st"' in page:
        options, = re.findall(r'<select name="st"[^>]*>(.*?)</select>', page, re.S)
        selected = re.findall(r'<option value="([^"]+)"\s+selected\b', options)
        if selected != ([status] if status else []):
            raise ValueError("Status not applied")
    counts = re.findall(r"(\d+) results?\.\s+Page (\d+) of (\d+)", page)
    if not listing.strip():
        panel, = re.findall(r'<main\b[^>]*>(.*?)</main>', page, re.S)
        results, = re.findall(r'id="cs-finder-results-container">(.*)', panel, re.S)
        if ('id="consultations"' not in results
                or re.search(r"unable to load|unavailable|maintenance|internal server error", clean(page), re.I)
                or "dss-card" in results
                or re.search(r"""data-consultation-state=|rel\s*=\s*['"]?next""", page, re.I)):
            raise ValueError("Unverified empty finder")
        # Beyond the last page the Hub echoes that page's number with an empty list.
        if counts and "No results found" not in results:
            total, current, pages = map(int, counts[0])
            summary = re.findall(r'<p class="cs-results-count">\s*(\d+) results?\s*</p>', results)
            if (len(counts) == 1 and summary == [str(total)] and total
                    and number > pages == current == (total + SIZE - 1) // SIZE):
                raise InputError("Only 1 page listed" if pages == 1 else f"Only {pages} pages listed")
        if (results.count("<p>No results found</p>") != 1
                or re.search(r"\d+ results?\b|Page \d+ of|cs-pagination-widget", results, re.I)):
            raise ValueError("Unverified empty finder")
        if number > 1:
            raise InputError("Page outside matching results")
        return [], 0, 1
    (total, current, pages), = counts
    total, current, pages = int(total), int(current), int(pages)
    if not total or pages != (total + SIZE - 1) // SIZE:
        raise ValueError("Unexpected pagination")
    if number > pages:
        raise InputError("Only 1 page listed" if pages == 1 else f"Only {pages} pages listed")
    cards = re.findall(r'<li\b([^>]*)>(.*?)</li>', listing, re.S)
    if (number != current or len(cards) != min(SIZE, total - SIZE * (number - 1))
            or len(cards) != listing.count("</li>") or listing.count("<li") != len(cards)
            or page.count("data-consultation-state=") != listing.count("data-consultation-state=")
            or "<p>No results found</p>" in page):
        raise ValueError("Missing or repeated listing page")
    # A repeated link can carry different states or dates. Neither card verifies the other.
    title_link = r'<h2><a class="cs-no-underline" href="([^"]+)">(.*?)</a></h2>'
    links = Counter(url for _, card in cards for url, _ in re.findall(title_link, card, re.S))
    rows = []
    for pos, (attrs, card) in enumerate(cards, (number - 1) * SIZE + 1):
        heading = re.search(r'<h2>(.*?)</h2>', card, re.S)
        name = clean(heading[1]) if heading else "unknown title"
        try:
            state, = re.findall(r'data-consultation-state="([^"]+)"', attrs)
            (url, title), = re.findall(title_link, card, re.S)
            label, = re.findall(r'<div class="cs-date-delta">(.*?)</div>', card, re.S)
            slug = url.removeprefix(BASE)
            if (not url.startswith(BASE) or not re.fullmatch(r"[\w-]+/[\w-]+/", slug)
                    or not clean(title) or "\ufffd" in html.unescape(card) or links[url] != 1
                    or (status and state != status)):
                raise ValueError("Changed consultation identity or status")
            summary = re.search(r'<div class="col-md-9">\s*<span>(.*?)</span>\s*<a class="text-nowrap"', card, re.S)
            rows.append(dict(id=slug.rstrip("/"), title=clean(title), state=state, url=url,
                             summary=clean(summary[1]) if summary else None,
                             listing_label=clean(label), **dates([label], state)))
        except ValueError:
            skipped.append(f"result {pos} ({name})")
    if not rows:
        raise ValueError("No verifiable notices on a populated page")
    return rows, total, pages


def verify(page, row):
    title, = re.findall(r'<h1 id="cs-consultation-title-in-banner">(.*?)</h1>', page, re.S)
    labels = re.findall(r'<p class="cs-consultation-sidebar-(?:primary|secondary)-date">(.*?)</p>', page, re.S)
    heading = plain(clean(title))
    if not heading or heading != plain(row["title"]) or len(labels) != 2:
        raise ValueError("Unexpected notice or missing dates")
    verified = dates(labels, row["state"])
    if any(row[key] and row[key] != value for key, value in verified.items()):
        raise ValueError("Notice dates disagree with listing")
    row.update(verified)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--status", choices=["open", "closed", "forthcoming"])
    parser.add_argument("--keyword", help="Hub title or description search")
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--detail", help="exact ID on the requested page for both dates")
    parser.add_argument("--json", action="store_true")
    url = FINDER

    def meta():
        return provenance(url, OWNER, licence="No explicit reuse licence identified")

    try:
        args = parser.parse_args(argv)
        if args.page < 1:
            raise InputError("Pages start at 1")
        params = {}
        if args.status:
            params["st"] = args.status
        if args.keyword is not None:
            word = args.keyword.strip()
            if not any(c.isalnum() for c in word) or not word.isprintable():
                raise InputError("Supply a keyword")
            params["keyword"] = word
        if args.page > 1:
            params["b_start"] = (args.page-1)*SIZE
        if params:
            url += "?" + urlencode(params)
        listing = url
        skipped = []
        rows, total, pages = parse(fetch(url), args.page, args.status, params.get("keyword"), skipped=skipped)
        issues = dict(skipped=skipped, skipped_count=len(skipped), partial=bool(skipped))
        if not total:
            return result_envelope([], dict(meta(), listing_url=listing, page=1, pages=pages, listing_total=0,
                                            returned=0, paging_complete=True, **issues,
                                            note="No consultations listed for this query. Check for later updates. " + NOTE))
        if args.detail is not None:
            rows = [r for r in rows if r["id"] == args.detail]
            if not rows:
                if skipped:
                    return error_envelope(6, "Cannot verify selected ID on a partial page", dict(meta(), **issues))
                raise InputError("No such ID on this page. Repeat the listing query to check IDs.")
            url = rows[0]["url"]
            time.sleep(5)
            verify(fetch(url), rows[0])
        now = today()
        stale = [r["id"] for r in rows if
                 (r["state"] == "open" and r["closing_date"] and r["closing_date"] < now)
                 or (r["state"] == "forthcoming" and r["opening_date"] < now)]
        warning = f" Status may be stale for {len(stale)} notices: {', '.join(stale)}." if stale else ""
        latest = max(r[k] for r in rows for k in ("opening_date", "closing_date") if r[k])
        return result_envelope(rows, dict(meta(), listing_url=listing, page=args.page, pages=pages,
                                          listing_total=total, returned=len(rows), paging_complete=pages == 1 and not skipped, **issues,
                                          latest_data=latest, note=NOTE + warning))
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              meta(), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError) as exc:
        return error_envelope(6, f"Cannot verify Health Consultation Hub: {exc}", meta())


def main(argv):
    data = lookup(argv)
    info = data["meta"]
    if "--json" not in argv and info.get("partial"):
        print("Partial listing. Skipped", info["skipped_count"], ", ".join(info["skipped"]))
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], info["source_url"], file=sys.stderr)
    else:
        print(OWNER, f"| page {info['page']} of {info['pages']} | {info['returned']} shown of {info['listing_total']}")
        print(info["note"])
        for row in data["results"]:
            print(row["id"], row["title"], row["state"], row["listing_label"], sep=" | ")
            if row["summary"]:
                print(row["summary"])
            print("Opening", row["opening_date"] or "unknown", "closing", row["closing_date"] or "unknown", row["url"])
        print(info["listing_url"], "retrieved", info["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
