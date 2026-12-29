#!/usr/bin/env python3
"""Find NSW National Parks campground URLs and read an accommodation table."""
import html, re, unicodedata
import argparse
import json
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://www.nationalparks.nsw.gov.au"
URL = ROOT + "/sitemap.xml"
PREFIX = ROOT + "/camping-and-accommodation/campgrounds/"
# XML namespace identifier, never fetched.
SITEMAP_NAMESPACE_LOCATION = "www.sitemaps.org/schemas/sitemap/0.9"
PUBLISHER = "NSW National Parks and Wildlife Service"
CREDIT = "© State of New South Wales (DCCEEW), CC BY 4.0 extracts. Personal non-commercial site use."
NOTICE = ("Sitemap modification dates only. Conditions may have changed. No availability, "
          "live access or closure checks. Missing fields are unknown.")

# The rel attribute can contain several space-separated link types.
NEXT_LINK = re.compile(r"""\srel\s*=\s*(?:["'](?:[^"']*\s)?next(?=["'\s])|next(?=[\s>]))""", re.I)


def page_link(href, url):
    target, _, query = href.partition("?")
    return (not target or target.rstrip("/") in (url, url.removeprefix(ROOT))) and bool(
        re.search(r"(?:^|&)(?:page|start)=\d+", query, re.I))


def paged(page, url):
    links = re.findall(r"""<a\b[^>]*?\shref\s*=\s*["']?([^"'\s>]+)""", page, re.I)
    return any(page_link(html.unescape(link), url) for link in links)


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def timestamp_key(stamp):
    # Compare UTC seconds and all seven fractional digits, including on Python 3.10.
    seconds, _, fraction = stamp.removesuffix("Z").partition(".")
    instant = datetime.strptime(seconds, "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
    return instant, int(fraction.ljust(7, "0"))


def directory(xml, now):
    root = ET.fromstring(xml)
    namespace, _, tag = root.tag.partition("}")
    if namespace.partition("://") != ("{http", "://", SITEMAP_NAMESPACE_LOCATION):
        raise ValueError("Unexpected sitemap namespace")
    ns = namespace + "}"
    if tag != "urlset" or any(child.tag != ns + "url" for child in root):
        raise ValueError("Unexpected sitemap or multiple pages")
    entries = {}
    skipped = []
    # Count URLs before checking timestamps, even when the first copy is damaged.
    counts = Counter(loc.text for node in root for loc in node.findall(ns + "loc"))
    current = (now.replace(microsecond=0), now.microsecond * 10)
    cutoff = (current[0] - timedelta(days=365), current[1])
    for number, node in enumerate(root, 1):
        links = node.findall(ns + "loc")
        if len(links) != 1 or not links[0].text:
            skipped.append(f"sitemap row {number}")
            continue
        url = links[0].text
        if not url.startswith(PREFIX):
            continue
        slug = url[len(PREFIX):]
        if not re.fullmatch(r"[a-z0-9-]+", slug):
            path = re.split(r"[?#]", slug, 1)[0]
            skipped.append(f"sitemap row {number} ({path[:80]})")
            continue
        if counts[url] > 1:
            skipped.append(slug)
            continue
        try:
            stamp, = node.findall(ns + "lastmod")
            if not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,7})?Z", stamp.text or ""):
                raise ValueError("Invalid sitemap modification timestamp")
            modified = timestamp_key(stamp.text)
            if modified > current:
                raise ValueError("Future modification date")
        except ValueError:
            skipped.append(slug)
            continue
        entries[slug] = dict(slug=slug, url=url, modified_utc=stamp.text,
                             older_than_year=modified < cutoff)
    if not entries:
        raise ValueError("No verifiable campground directory entries")
    return entries, skipped


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def details(page, url):
    if "</html>" not in page or "\ufffd" in page or NEXT_LINK.search(page) or paged(page, url):
        raise ValueError("Incomplete or paginated campground page")
    canonical = re.findall(r'<meta property="og:url" content="([^"]+)"', page)
    titles = re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)
    parks = re.findall(r'<p class="tabbedPageSubTitle">(.*?)</p>', page, re.S)
    if canonical != [url] or len(titles) != 1 or not clean(titles[0]) or len(parks) > 1:
        raise ValueError("Unexpected campground identity")
    park = clean(parks[0]) if parks else None
    fields = {}
    result = dict(name=clean(titles[0]), park=park or None, accommodation=fields)
    intro = re.search(r'<div class="overviewIntro">(.*?)</div>', page, re.S)
    if intro and clean(intro[1]):
        result["overview"] = clean(intro[1])
    if not re.search(r"</?table\b|Accommodation Details", page, re.I):
        # Some small campgrounds publish facilities and access only in prose.
        if intro:
            section = page[intro.end():].partition("<h2>Nearby</h2>")[0]
            section = re.sub(r"<link\b[^>]*>|<(section|button)\b.*?</\1>", "", section, flags=re.S).strip()
            paragraphs = []
            while section.startswith("<p>") and "</p>" in section:
                body, _, section = section.partition("</p>")
                paragraphs.append(clean(body))
                section = section.lstrip()
            if any(paragraphs):
                result["description"] = " ".join(paragraphs)
        return result
    tables = re.findall(r'<table class="itemDetails[^"]*">(.*?)</table>', page, re.S)
    if len(tables) != 1:
        raise ValueError("Expected one complete accommodation table")
    table = tables[0]
    if clean(table.split("<tr", 1)[0]) != "Accommodation Details":
        raise ValueError("Missing accommodation table")
    rows = re.findall(r"<tr>(.*?)</tr>", table, re.S)
    if not rows or len(rows) != table.count("<tr") or len(rows) != table.count("</tr>"):
        raise ValueError("Incomplete accommodation rows")
    for row in rows:
        match = re.fullmatch(r'\s*<th\b[^>]*>([^<]+)</th>\s*<td\b[^>]*>(.*?)</td>\s*', row, re.S)
        if not match or row.count("<td") != 1 or row.count("</td>") != 1:
            raise ValueError("Changed accommodation row")
        key, value = map(clean, match.groups())
        if key in fields or not key or not value:
            raise ValueError("Duplicate or blank accommodation field")
        fields[key] = value
    if "Camping type" not in fields:
        raise ValueError("No camping type in table")
    return result


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"www.nationalparks.nsw.gov.au"},
                                         timeout=20, max_bytes=2500000)
    if final not in (url, url + "/"):
        raise ValueError("Unexpected redirect away from the requested page.")
    text = body.decode("utf-8")
    if url != URL:
        text = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", text, flags=re.I | re.S)
        # A facility can be temporarily unavailable on a working detail page.
        status = re.sub(r"\b(?:toilets?|showers?|facilities|barbecues?|paths?|tracks?|roads?) "
                        r"(?:(?:is|are) )?(?:temporarily unavailable|under maintenance)\b",
                        "", clean(text), flags=re.I)
        if re.search(r"service unavailable|unable to load|temporarily unavailable|under maintenance", status, re.I):
            raise ValueError("Unavailable detail page")
    return text


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("command", choices=["search", "details"])
    parser.add_argument("query", help="name fragment for search or exact campground slug for details")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, PUBLISHER, licence=CREDIT)
    try:
        args = parser.parse_args(argv)
        query = args.query.strip().lower()
        if args.command == "search":
            query = plain(query)
            if any(c.isalnum() for c in query):
                query = " ".join(query.replace("&", " and ").split())
        if not re.fullmatch(r"[a-z0-9][a-z0-9 -]*", query):
            raise InvalidInput("Use letters, numbers, spaces and hyphens from the URL name")
        xml = fetch(URL)
        entries, skipped = directory(xml, datetime.now(timezone.utc))
        warning = f"Skipped {len(skipped)} sitemap records: " + ", ".join(skipped)
        if args.command == "search":
            rows = [v for k, v in sorted(entries.items()) if query in plain(k)]
            if not rows:
                if skipped:
                    raise ValueError("Cannot rule out a match. " + warning)
                raise InvalidInput("No campground URL match. Try a shorter fragment.")
        else:
            if query not in entries:
                if skipped:
                    raise ValueError("Cannot verify requested slug. " + warning)
                raise InvalidInput("Unknown campground slug. Use search first.")
            entry = entries[query]
            meta["source_url"] = entry["url"]
            row = details(fetch(entry["url"]), entry["url"])
            rows = [dict(entry, **row)]
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, ET.ParseError) as exc:
        return error_envelope(6, f"Cannot verify campground data: {exc}", meta)
    meta = provenance(meta["source_url"], PUBLISHER, licence=CREDIT,
                      latest_data=max((r["modified_utc"] for r in rows), key=timestamp_key, default=None))
    meta.update(directory_url=URL, total=len(entries), returned=len(rows), paging_complete=True, notice=NOTICE)
    if any(r["older_than_year"] for r in rows):
        meta["notice"] += " Some entries are over 365 days old. Details may be outdated."
    if args.command == "details" and rows:
        meta["partial"] = not row["accommodation"] or not row["park"]
        if not row["accommodation"]:
            meta["notice"] += " No accommodation table found. Only details stated in the page text are known."
        if not row["park"]:
            meta["notice"] += " No park subtitle found. Check the overview for location details."
    if skipped:
        meta["partial"] = True
        meta["notice"] += " " + warning
    return result_envelope(rows, meta)


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{CREDIT}\n{URL} • retrieved {meta['retrieved_at']}")
        print(f"{meta['returned']}/{meta['total']} campground URLs • {meta['notice']}")
        for row in data["results"]:
            print(row["slug"], row["modified_utc"], row["url"], "older than a year" if row["older_than_year"] else "")
            if "accommodation" in row:
                print(row["name"], row["park"] or "Unknown park", sep=" | ")
                for key in ("overview", "description"):
                    if key in row:
                        print(row[key])
                for field, value in row["accommodation"].items():
                    print(field, value, sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
