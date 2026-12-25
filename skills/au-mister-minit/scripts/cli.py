#!/usr/bin/env python3
"""Find Mister Minit page handles and check a branch's published regular hours."""
import unicodedata
import html
import argparse
from datetime import datetime, timezone
from html import unescape
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "misterminit.co"
ROOT = "https://" + HOST
INDEX = ROOT + "/sitemap.xml"
PREFIX = ROOT + "/pages/mister-minit-"
OWNER = "Minit Australia Pty Ltd"
DAYS = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()
MIN_PAGES = 350
SCOPE = ("Candidate page handles only. Includes overseas, older and non-store pages. "
         "Check branch details before reporting a location. Sitemap dates refer to pages.")
LIMITS = ("Regular branch-local hours only. Missing days, holiday hours, current opening and "
          "specific repair availability unknown. Page modification does not date the hours.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch(url):
    return nzfetch.fetch_text(url, allowed_hosts=[HOST], max_bytes=2_000_000, timeout=12, same_page=True)


def entries(xml, root_tag, item_tag):
    root = ET.fromstring(xml)
    ns, _, tag = root.tag.rpartition("}")
    if tag != root_tag or not ns.endswith("/schemas/sitemap/0.9"):
        raise ValueError("Unexpected sitemap type")
    for item in root:
        locs = item.findall(ns + "}loc")
        if item.tag != ns + "}" + item_tag or len(locs) != 1 or not locs[0].text:
            raise ValueError("Incomplete sitemap entry")
        yield locs[0].text, item.findtext(ns + "}lastmod")


def page_index(xml):
    pages = [url for url, _ in entries(xml, "sitemapindex", "sitemap") if "sitemap_pages" in url]
    if len(pages) != 1 or not re.fullmatch(re.escape(ROOT) + r"/sitemap_pages_1\.xml\?from=\d+&to=\d+", pages[0]):
        raise ValueError("Missing or split page sitemap")
    return pages[0]


def directory(xml):
    rows = {}
    for url, stamp in entries(xml, "urlset", "url"):
        if not url.startswith(PREFIX):
            continue
        handle = url[len(PREFIX):]
        if not re.fullmatch("[a-z0-9-]+", handle) or handle in rows:
            raise ValueError("Unexpected or duplicate page handle")
        updated = datetime.fromisoformat((stamp or "").replace("Z", "+00:00"))
        if updated.tzinfo is None or updated > datetime.now(timezone.utc):
            raise ValueError("Undated or future sitemap entry")
        rows[handle] = dict(handle=handle, url=url, page_modified=stamp)
    if len(rows) < MIN_PAGES:
        raise ValueError("Unexpectedly short page directory")
    return rows


def clean(text):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", text)).split())


def single(pattern, text):
    found = re.findall(pattern, text, re.S)
    if len(found) != 1 or not found[0].strip():
        raise ValueError("Missing or ambiguous branch field")
    return found[0]


def hours(page):
    raw = empty_page.no_error(json.loads(unescape(single(r'data-hours="([^"]+)"', page))))
    table = single(r'<table class="sl-hours">(.*?)</table>', page)
    rows = re.findall(r'<tr data-day="([A-Z]+)"><td>([^<]+)</td><td>([^<]+)</td></tr>', table)
    if not rows or len(rows) != table.count("<tr") or not isinstance(raw, list) or len(raw) != len(rows):
        raise ValueError("Missing or inconsistent hours table")
    result = {}
    for data, (key, day, span) in zip(raw, rows):
        start, end = data["open"], data["close"]
        if (day not in DAYS or day in result or key != day.upper() or key != data["day"]
                or not all(re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", t) for t in (start, end))
                or start >= end or clean(span) != f"{start} – {end}"):
            raise ValueError("Unrecognised day or conflicting opening hours")
        result[day] = clean(span)
    return {day: result.get(day) for day in DAYS}


def branch(page, row):
    if ("</html>" not in page or "\ufffd" in page
            or single(r'<link rel="canonical" href="([^"]+)"', page) != row["url"]):
        raise ValueError("Different or incomplete page")
    empty_page.whole_list(page)
    if 'class="sl-name"' not in page:
        raise ValueError("no branch record on this page. It may not be a store page. Try another handle")
    name = clean(single(r'<h1 class="sl-name">([^<]+)</h1>', page))
    country = single(r'data-country="([^"]+)"', page)
    if country not in ("AU", "NZ"):
        raise Invalid("Only Australian and New Zealand branches are supported")
    fields = re.findall(r'<div class="sl-row">(.*?)</div>', page, re.S)
    if len(fields) != 2 or not name.startswith("Mister Minit "):
        raise ValueError("Unexpected name or contact fields")
    address, phone = map(clean, fields)
    if address == country:
        address = None
    elif not address.endswith(", " + country):
        raise ValueError("Unconfirmed address")
    if not re.fullmatch(r"[+() 0-9-]{8,24}", phone) or single(r'href="tel:([^"]+)"', fields[1]) != phone:
        raise ValueError("Unconfirmed branch contact")
    labels = clean(single(r'<p class="sl-cats">(.*?)</p>', page)).split(" · ")
    if not all(labels):
        raise ValueError("Missing service categories")
    return dict(row, name=name, country=country, address=address, phone=phone,
                categories=labels, regular_hours_local=hours(page))


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("command", choices=["find", "branch"])
    parser.add_argument("query", help="part of a page name for find, exact handle for branch")
    parser.add_argument("--json", action="store_true")
    url = INDEX

    def meta():
        return provenance(url, OWNER, licence="No open licence identified")

    try:
        args = parser.parse_args(argv)
        term = "-".join((plain(args.query) if args.command == "find" else args.query.lower()).split())
        if not re.fullmatch("[a-z0-9][a-z0-9-]{0,150}", term):
            raise Invalid("Enter a page name using letters, numbers, spaces and hyphens")
        url = page_index(fetch(INDEX))
        index = directory(fetch(url))
        info = meta()
        if args.command == "find":
            rows = [r for key, r in index.items() if plain(term) in plain(key)]
            if not rows:
                raise Invalid("No matching page handles. Branch coverage unknown.")
            info.update(total=len(index), note=SCOPE)
        else:
            if term not in index:
                raise Invalid("Use an exact handle returned by find")
            row = index[term]
            url = row["url"]
            rows = [branch(fetch(url), row)]
            info = dict(meta(), total=1, sitemap=info, latest_data=row["page_modified"], note=LIMITS)
        info.update(returned=len(rows), paging_complete=True, partial=True)
        return result_envelope(rows, info)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta(),
                              retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, ET.ParseError) as exc:
        return error_envelope(6, f"Could not verify branch data: {exc}", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print(f"{info['returned']} of {info['total']} | {info['note']}")
        for row in data["results"]:
            print(row["handle"], row["url"], "modified", row["page_modified"])
            if "name" in row:
                print(row["name"], row["country"], row["address"] or "address unknown", row["phone"], sep=" | ")
                print(" · ".join(row["categories"]))
                for day, span in row["regular_hours_local"].items():
                    print(day, span or "unknown")
        for src in ([info["sitemap"]] if "sitemap" in info else []) + [info]:
            print(src["source_url"], "retrieved", src["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
