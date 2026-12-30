#!/usr/bin/env python3
"""Find NSW National Parks walking tracks and check grading against visitor information."""
import html, re, unicodedata
import argparse
import json
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://www.nationalparks.nsw.gov.au"
URL = ROOT + "/sitemap.xml"
PREFIX = ROOT + "/things-to-do/walking-tracks/"
# XML namespace identifier, never fetched.
SITEMAP_NAMESPACE_LOCATION = "www.sitemaps.org/schemas/sitemap/0.9"
PUBLISHER = "NSW National Parks and Wildlife Service"
CREDIT = "© State of New South Wales (DCCEEW), CC BY 4.0 extracts. Personal non-commercial site use."
NOTICE = ("Sitemap modification dates only. Conditions may have changed. No live conditions, "
          "live access or closure checks. Missing fields are unknown.")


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
        raise ValueError("No verifiable track directory entries")
    return entries, skipped


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def page_link(href, url):
    target, _, query = href.partition("?")
    return (not target or target.rstrip("/") in (url, url.removeprefix(ROOT))) and bool(
        re.search(r"(?:^|&)(?:page|start)=\d+", query, re.I))


class PaginationCheck(HTMLParser):
    def __init__(self, url):
        super().__init__()
        self.url = url

    def handle_starttag(self, tag, attrs):
        if tag in ("a", "area", "link"):
            for name, value in attrs:
                if tag == "a" and name == "href" and value and page_link(value, self.url):
                    raise ValueError("Paginated track page")
                if name == "rel" and value and "next" in value.lower().split():
                    raise ValueError("Paginated track page")


def check_page(page, url):
    if "</html>" not in page or "\ufffd" in page:
        raise ValueError("Incomplete track page")
    parser = PaginationCheck(url)
    parser.feed(page)
    parser.close()
    canonical, = re.findall(r'<meta property="og:url" content="([^"]+)"', page)
    if canonical != url:
        raise ValueError("Unexpected track identity")


def fields(pairs):
    result = {}
    for key, value in pairs:
        key, value = clean(key), clean(value)
        if not key or not value or key in result:
            raise ValueError("Missing or repeated track field")
        result[key] = value
    return result


def details(page, visitor, url):
    check_page(page, url)
    check_page(visitor, url + "/visitor-info")
    title, = re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)
    overviews = re.findall(r'<dl class="itemDetails">(.*?)</dl>', page, re.S)
    if len(overviews) != 1:
        raise ValueError("Expected one track overview with distance, time and grade")
    overview = overviews[0]
    summary = fields(re.findall(r"<dt\b[^>]*>(.*?)</dt>\s*<dd\b[^>]*>(.*?)</dd>", overview, re.S))
    if (not clean(title) or any(overview.count(tag) != len(summary)
                                for tag in ("<dt", "</dt>", "<dd", "</dd>"))
            or not {"Where", "Distance", "Time suggested", "Grade"} <= summary.keys()):
        raise ValueError("Incomplete walk description")
    grades = re.findall(r'<h3 class="headingIcon icon grade[1-5]">(Grade [1-5])</h3>', visitor)
    if len(grades) != 1:
        raise ValueError("Missing or repeated visitor page grade")
    grade = grades[0]
    # Some tracks move longer descriptions into separate multi-paragraph blocks.
    blocks = re.findall(r'<div class="detailLeftCol__(grade-group-item|grade__block)">(.*?)</div>',
                        visitor, re.S)
    if len(blocks) != visitor.count("grade-group-item") + visitor.count("grade__block"):
        raise ValueError("Incomplete grading blocks")
    items = []
    notes = []
    for kind, block in blocks:
        match = re.fullmatch(r'\s*<h4>([^<]+)</h4>\s*<p>(.*?)</p>\s*', block, re.S)
        if match:
            items.append(match.groups())
            continue
        # Other barriers have a bold inline label and may contain a list.
        note = re.fullmatch(r'\s*<p><b>([^<>:]+):\s*</b>(.*?)</p>\s*', block, re.S)
        if kind != "grade__block" or not note:
            raise ValueError("Changed grading block")
        notes.append(note.groups())
    terrain = fields(items)
    required = {"Distance", "Time"}
    optional = ("Gradient", "Steps", "Quality of markings", "Experience required", "Quality of path")
    if not required <= terrain.keys() <= required.union(optional):
        raise ValueError("Missing distance or time, or unrecognised grading field")
    for label in optional:
        terrain.setdefault(label, None)
    barriers = fields(notes)
    if terrain.keys() & barriers.keys():
        raise ValueError("Repeated grading label")
    terrain.update(barriers)
    if (summary["Grade"], summary["Distance"], summary["Time suggested"]) != (
            grade, terrain.pop("Distance"), terrain.pop("Time")):
        raise ValueError("Conflicting grade, distance or time across track pages")
    result = dict(name=clean(title), summary=summary, grading=terrain, visitor_url=url + "/visitor-info")
    # The grade alone can hide steps on sections beyond an accessible lookout.
    access = re.findall(r'<h3 class="headingIcon icon wheelchair">(Disability access level[^<]*)</h3>'
                        r'(.*?)</div>', visitor, re.S)
    if len(access) == 1:
        heading, text = access[0]
        result["accessibility_notes"] = clean(heading + " " + text)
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
    parser.add_argument("query", help="name fragment for search or exact track slug for details")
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
                raise InvalidInput("No track URL match. Try a shorter fragment.")
        else:
            if query not in entries:
                if skipped:
                    raise ValueError("Cannot verify requested slug. " + warning)
                raise InvalidInput("Unknown track slug. Use search first.")
            entry = entries[query]
            meta["source_url"] = entry["url"]
            row = details(fetch(entry["url"]), fetch(entry["url"] + "/visitor-info"), entry["url"])
            rows = [dict(entry, **row)]
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, ET.ParseError) as exc:
        return error_envelope(6, f"Cannot verify track data: {exc}", meta)
    meta = provenance(meta["source_url"], PUBLISHER, licence=CREDIT,
                      latest_data=max((r["modified_utc"] for r in rows), key=timestamp_key, default=None))
    meta.update(directory_url=URL, total=len(entries), returned=len(rows), paging_complete=True, notice=NOTICE)
    if args.command == "details" and rows:
        meta["partial"] = None in row["grading"].values()
        if entry["older_than_year"]:
            meta["notice"] += " The sitemap modification date is over 365 days old. Details may be outdated."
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
        print(f"{meta['returned']}/{meta['total']} track URLs • {meta['notice']}")
        for row in data["results"]:
            print(row["slug"], row["modified_utc"], row["url"], "older than a year" if row["older_than_year"] else "")
            if "summary" in row:
                print(row["name"], row["visitor_url"], sep=" | ")
                for field, value in (row["summary"] | row["grading"]).items():
                    print(field, value if value is not None else "Unknown", sep=" | ")
                if "accessibility_notes" in row:
                    print("Visitor accessibility notes", row["accessibility_notes"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
