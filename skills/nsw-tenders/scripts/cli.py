#!/usr/bin/env python3
"""Read one public buy NSW open opportunity results page."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qs, urlencode, urlsplit
from zoneinfo import ZoneInfo

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

ROOT = "https://buy.nsw.gov.au"
SEARCH = ROOT + "/opportunity/search/"
OWNER = "NSW Treasury"
LICENCE = "State of New South Wales, NSW Treasury. For current information go to buy.nsw. See terms of use."
SYDNEY = ZoneInfo("Australia/Sydney")
WARNING = ("Listing only. Page update date and actual availability unknown. Closing times have no zone label. "
           "Australia/Sydney assumed for elapsed checks. Distant dates such as 2099 may be placeholders. "
           "Proposed opportunities may have separate bid dates. Verify each notice.")


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, **options)
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != requested.scheme or actual.netloc.lower() != requested.netloc.lower()
            or actual.path.removesuffix("/") != requested.path.removesuffix("/")
            or parse_qs(actual.query, keep_blank_values=True) != parse_qs(requested.query, keep_blank_values=True)):
        raise ValueError("Redirect changed the requested source or query")
    return body.decode("utf-8", "replace")


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def search_term(text):
    # Keep the ASCII punctuation used in notice IDs, including hyphens.
    text = unicodedata.normalize("NFKD", html.unescape(text))
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    text = re.sub("[‐‑‒–—―−]", "-", text)
    text = re.sub("[‘’ʼ]", "'", text).strip(" \t\r\n'\"“”")
    return " ".join(text.split())


def card(block, now):
    if "\ufffd" in block:
        raise ValueError("Unreadable listing text")
    title, = re.findall(r"<h3>(.*?)</h3>", block, re.S)
    closes, = re.findall(r"<b>Closes:</b>\s*([^<>]+)</p>", block)
    due = datetime.strptime(closes, "%d-%b-%Y %H:%M")
    if due <= now.astimezone(SYDNEY).replace(tzinfo=None):
        raise ValueError("Elapsed closing time in open results")
    categories = [clean(c) for c in re.findall(r'<p class="subcat">(.*?)</p>', block, re.S)]
    pill, = re.findall(r'<ul class="pills">(.*?)</ul>', block, re.S)
    reference, = re.findall(r"<li>(.*?)</li>", pill, re.S)
    labels = [clean(c) for c in re.findall(r"<dt>(.*?)</dt>", block, re.S)]
    kind, agency = [clean(c) for c in re.findall(r"<dd>(.*?)</dd>", block, re.S)]
    path, = re.findall(r'href="(/(?:scheme|prcOpportunity)/[0-9A-Fa-f-]{35})"', block)
    expected = "Type" if path.startswith("/scheme/") else "Opportunity type"
    if (labels != [expected, "Agency"] or not categories or not all(categories)
            or not all([clean(title), clean(reference), kind, agency])
            or block.count('class="subcat"') != len(categories)):
        raise ValueError("Missing or changed listing fields")
    description = re.search(r'<p class="limit L5">(.*?)</p>', block, re.S)
    return dict(title=clean(title), reference=clean(reference), closes=closes,
                description=clean(description[1]) if description else None,
                opportunity_type=kind, agency=agency, categories=categories, url=ROOT + path)


def listing_blocks(panel):
    """Keep nested reference lists inside their card, even with multiple pills."""
    depth = end = 0
    for tag in re.finditer(r"</?li\b[^>]*>", panel):
        if depth == 0:
            if panel[end:tag.start()].strip() or tag[0] != "<li>":
                raise ValueError("Unexpected listing markup")
            start = tag.start()
        depth += -1 if tag[0].startswith("</") else 1
        if depth == 0:
            end = tag.end()
            yield panel[start:end]
    if depth or panel[end:].strip():
        raise ValueError("Incomplete listing range")


def parse(text, query, page, now):
    raw = text
    text = re.sub(r"<!--.*?-->|<(script|style)\b[^>]*>.*?</\1>", "", text, flags=re.I | re.S)
    if "</html>" not in text or text.count('id="search-results"') != 1:
        raise ValueError("Incomplete buy NSW results")
    echoed, = re.findall(r'<input [^>]*id="query"[^>]*value="([^"]*)"', text)
    if html.unescape(echoed) != query:
        raise ValueError("Search term not confirmed by buy NSW")
    area, = re.findall(r'id="search-results"([^>]*>.*?<nav aria-label="Bottom pagination".*?</nav>)',
                       text, re.S)
    panel, = re.findall(r'<ul class="cards [^>]+>(.*?)</ul>\s*<nav aria-label="Bottom pagination"', area, re.S)
    outside = text.replace(panel, "", 1)
    if "\ufffd" in outside or re.search(
            r"temporarily unavailable|service unavailable|unable to load|internal server error|"
            r"something went wrong|under maintenance", clean(outside), re.I):
        raise ValueError("Incomplete buy NSW results")
    if page == 1 and not panel.strip():
        # Both pagers are present on buy NSW even when there are no cards.
        # Inspect the entire result area, including the bottom navigation.
        if (area not in raw or area.count('<ul class="cards ') != 1
                or area.count('<nav aria-label="Top pagination"') != 1
                or area.count("<nav ") != 2 or area.count("</nav>") != 2
                or re.search(r'unavailable|unable to load|[?&]page=|<h3|<a\b|<li\b', area, re.I)
                or re.search(r"""<(?:a|link)\b[^>]*\srel\s*=\s*['"]?next\b""", text, re.I)
                or re.search(r"Displaying \d+-\d+ of \d+ results", clean(text), re.I)):
            raise ValueError("Unverified empty results")
        heading, = re.findall(r"<h2\b[^>]*>(.*?)</h2>", area, re.S)
        if heading.strip() == "No opportunity matched your search.":
            return [], 0, 0, []
    span, = re.findall(r"Displaying (\d+)-(\d+) of (\d+) results", area)
    first, last, total = map(int, span)
    if page > 1 and (page - 1) * 10 >= total:
        raise Invalid("Page outside current results")
    if first != (page - 1) * 10 + 1 or last != min(page * 10, total) or last < first:
        raise ValueError("Unexpected result range")
    parts = list(listing_blocks(panel))
    if len(parts) != last - first + 1:
        raise ValueError("Incomplete listing range")
    rows, skipped = [], []
    for position, block in enumerate(parts, first):
        try:
            rows.append(card(block, now))
        except ValueError:
            ref = re.search(r'<ul class="pills">\s*<li>(.*?)</li>', block, re.S)
            title = re.search(r"<h3>(.*?)</h3>", block, re.S)
            name = clean(ref[1]) if ref else ""
            skipped.append(name or (clean(title[1]) if title else "") or f"listing {position}")
    if not rows:
        raise ValueError(f"No verifiable listings. Skipped {len(skipped)}: {', '.join(skipped)}")
    if len({r["url"] for r in rows}) != len(rows):
        raise ValueError("Missing or repeated listing")
    return rows, total, last, skipped


def run(argv, now=None):
    url = SEARCH
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--query", help="buy NSW search term or opportunity ID")
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        params = {}
        if args.query is not None:
            query = search_term(args.query)
            if not 1 <= len(query) <= 120 or not any(c.isalnum() for c in query):
                raise Invalid("Use 1–120 characters including a letter or digit")
            params["query"] = query
        if not 1 <= args.page <= 1000:
            raise Invalid("Use a page number from 1 to 1000")
        if args.page > 1:
            params["page"] = args.page
        if params:
            url += "?" + urlencode(params)
        text = fetch_text(url, allowed_hosts={"buy.nsw.gov.au"}, timeout=20, max_bytes=1000000)
        if not text.strip():
            raise nzfetch.Blocked("Empty response from buy NSW.")
        rows, total, last, skipped = parse(text, params.get("query", ""), args.page, now or datetime.now(SYDNEY))
        meta = provenance(url, OWNER, licence=LICENCE)
        meta.update(latest_data=None, total=total, page=args.page, returned=len(rows), paging_finished=last == total,
                    next_page=None if last == total else args.page + 1, warning=WARNING,
                    time_zone_assumption="Australia/Sydney", skipped_count=len(skipped), skipped=skipped)
        if skipped:
            meta["warning"] += f" Skipped {len(skipped)} invalid or elapsed listings: {', '.join(skipped)}."
        if not rows:
            meta["warning"] = "No opportunities listed for this search. Check buy NSW for updates. " + WARNING
        return result_envelope(rows, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) or exc.status == 405 else 5
        message = f"network error fetching buy NSW. {exc}"
        if code == 4:
            message += " Some networks get blocked. Try an Australian connection."
        return error_envelope(code, message, provenance(url, OWNER, licence=LICENCE), retry_after=exc.retry_after)
    except ValueError as exc:
        code, message = 6, f"Cannot verify opportunity results. {exc}"
    return error_envelope(code, message, provenance(url, OWNER, licence=LICENCE))


def main(argv):
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(LICENCE, meta["source_url"], "retrieved", meta["retrieved_at"])
        print("Page {page} | {returned} of {total} | next page {next_page}".format(**meta))
        print(meta["warning"])
        for row in data["results"]:
            print(row["reference"], row["title"], row["opportunity_type"], row["agency"],
                  ", ".join(row["categories"]), "Closes " + row["closes"], row["url"], sep=" | ")
            if row["description"] and row["description"] != row["title"]:
                print("  " + row["description"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
