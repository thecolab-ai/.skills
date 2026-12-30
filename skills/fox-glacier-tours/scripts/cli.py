#!/usr/bin/env python3
"""Read the Fox Glacier Guiding English experience directory or one tour."""
import argparse
from collections import Counter
from datetime import datetime, timezone
from html import unescape
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from nztime import NZ
import nzfetch

OWNER = "Fox Glacier Guiding"
HOST = "www.foxguides.co.nz"
BASE = "https://" + HOST
INDEX = BASE + "/experiences-sitemap.xml"
PREFIX = BASE + "/experiences/"
NS = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
ZONE = "Pacific/Auckland"
SCOPE = ("English experience pages only. Listing does not establish a current offer. "
         "Tour times are local, subject to change. Availability and operation unknown.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def stamp(raw, now):
    value = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    require(value.tzinfo and value <= now, "Missing or future page date")
    return value.isoformat()


def directory(xml, now):
    root = ET.fromstring(xml)
    require(root.tag == NS + "urlset" and all(e.tag == NS + "url" for e in root),
            "Expected one complete experience sitemap")
    urls = [e.findtext(NS + "loc", "") for e in root]
    counts = Counter(urls)
    tours, skipped = [], []
    for pos, (entry, url) in enumerate(zip(root, urls), 1):
        if url.startswith(BASE + "/zh-hans/experiences/"):
            continue
        slug = url.removeprefix(PREFIX).removesuffix("/")
        if (len(entry.findall(NS + "loc")) != 1 or url != PREFIX + slug + "/"
                or not re.fullmatch("[a-z0-9-]+", slug) or counts[url] != 1):
            label = slug if re.fullmatch("[a-z0-9-]+", slug) else "unknown"
            skipped.append(f"Entry {pos} ({label}): unexpected or repeated experience link")
            continue
        try:
            modified = stamp(entry.findtext(NS + "lastmod", ""), now)
        except ValueError:
            modified = None
            skipped.append(f"{slug}: unknown page date")
        tours.append(dict(slug=slug, url=url, modified=modified))
    require(tours, "No readable English experience pages")
    return tours, skipped


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def visible_text(raw):
    return " ".join(unescape(re.sub("<[^>]*>", " ", raw)).split())


def single(pattern, raw):
    found = re.findall(pattern, raw, re.S)
    require(len(found) == 1, "Missing or repeated tour field")
    return found[0]


def check_visible(raw):
    require(not re.search(r"<(?:del|strike|s|template|script|style|noscript)\b|line-through|display\s*:\s*none|visibility\s*:\s*hidden"
                          r"|\shidden(?:\s|=|>)", raw, re.I), "Hidden or withdrawn tour details")


class InclusionHeading(HTMLParser):
    """Check the heading and open wrappers, excluding closed siblings."""

    def __init__(self):
        super().__init__()
        self.stack = []
        self.found = False

    def handle_starttag(self, tag, attrs):
        if tag not in "area base br col embed hr img input link meta param source track wbr".split():
            self.stack.append((tag, self.get_starttag_text()))

    def handle_endtag(self, tag):
        for i in reversed(range(len(self.stack))):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break

    def handle_data(self, data):
        if data.strip() == "What we provide" and self.stack and self.stack[-1][0] == "h2":
            require(not self.found, "Repeated inclusion heading")
            check_inclusions("".join(markup for _, markup in self.stack))
            self.found = True


def check_inclusions(raw):
    check_visible(raw)
    require(not re.search(r"""aria-hidden\s*=\s*['"]?true|<!--""", raw, re.I), "Hidden tour inclusions")


def provided(page):
    """Only take the operator's inclusion list, never the adjacent packing list."""
    if ">What we provide</h2>" not in page:
        return None
    heading = InclusionHeading()
    heading.feed(page)
    require(heading.found and page.count(">What we provide</h2>") == 1, "Unverified inclusion heading")
    section = single(r">What we provide</h2>(.*?)<h2\b[^>]*>What to bring</h2>", page)
    check_inclusions(section)
    items = [visible_text(p) for p in re.findall(r"<p\b[^>]*>(.*?)</p>", section, re.S)]
    require(items and all(item.startswith("⊕ ") for item in items)
            and " ".join(items) == visible_text(section), "Unverified tour inclusions")
    return [item.removeprefix("⊕ ") for item in items]


def detail(page, tour, now):
    require("</html>" in page and "\ufffd" not in page and not re.search(r"""rel=['"]next""", page)
            and single(r'<link rel="canonical" href="([^"]+)"', page) == tour["url"],
            "Unexpected or incomplete experience page")
    title = visible_text(single(r"<h1\b[^>]*>(.*?)</h1>", page))
    require(any(re.sub("[^a-z0-9]+", "-", version).strip("-") == tour["slug"]
                for version in (title.lower(), plain(title))), "Unexpected tour title")
    modified = stamp(single(r'article:modified_time" content="([^"]+)"', page), now)
    raw = single(r">Tour Details</h2>(.*?)<span[^>]*>BOOK NOW<", page)
    raw = re.sub(r"<svg\b.*?</svg>", " ", raw, flags=re.S | re.I)
    check_visible(raw)
    details = visible_text(raw)
    overview, fitness, experience, times, _, rates, end = single(
        r"^(.+?) FITNESS LEVEL (.+?) EXPERIENCE LEVEL (.+?) Tour Times (.+?) "
        r"Understanding the Risks (.+?) READ HERE Price (.+?) Prices? valid to (.+)$", details)
    expiry = datetime.strptime(end, "%d %B %Y").date()
    clock = r"(?:[1-9]|1[012]):[0-5]\d ?[ap]m"
    # The historical Mt Fox page prints a duration range and "Check in -20".
    duration = re.match(r"([1-9]\d?)- ?([1-9]\d?) hours\b", overview, re.I)
    require(re.search(r"\b[1-9]\d? years minimum age", overview)
            and (re.match(r"Up to [1-9]\d? (?:hours|days)\b", overview, re.I)
                 or duration and int(duration[1]) < int(duration[2]))
            and re.fullmatch(clock + r"(?:(?:, | and )" + clock + r")*(?: year round)?"
                             r"(?: Additional departures on demand)? (?:Check-in |Check in -)[1-9]\d? minutes before"
                             r"(?: Season: \d+ \w+ – \w+ \d+)?", times),
            "Incomplete tour conditions or times")
    amount = r"\$[1-9]\d{0,2}(?:,\d{3})*"
    require(re.fullmatch(amount + r" per (?:person|adult)(?: " + amount + r" per child \(\d+-\d+\)"
                         r" Family Deal – " + amount + r" \(SAVE " + amount +
                         r" for \d+ Adults \+ \d+ Children \(\d+-\d+ years\)! No promo code needed\.)?", rates),
            "Unverified tour prices or fare conditions")
    faq = single(r"ARE THERE MINIMUM NUMBERS FOR THIS TRIP\?(.*?)WHAT DO I NEED TO BRING\?", page)
    # The answer panel is collapsed until the FAQ is expanded.
    # Use the next question as the boundary so nested divs retain every condition.
    opening = single(r'<div [^>]*class="pp-accordion-tab-content"[^>]*>', faq)
    faq = faq.split(opening)[1]
    require("</div>" in faq, "Incomplete minimum group note")
    check_visible(faq)
    minimum = visible_text(faq)
    require(re.search(r"require \d+ people", minimum), "Unverified minimum group note")
    return dict(slug=tour["slug"], url=tour["url"], modified=modified, name=title, duration_and_age=overview,
                fitness=fitness, experience=experience, times_and_check_in=times,
                minimum_numbers=minimum, prices_nzd_incl_gst=rates, price_valid_to=expiry.isoformat())


def fetch(url):
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=1_000_000,
                                        expect_json=False)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != expected.scheme or actual.netloc.lower().removesuffix(":443") != expected.netloc
            or actual.path.removesuffix("/") != expected.path.removesuffix("/") or actual.query):
        raise ValueError("Redirect changed the requested source")
    return raw.decode("utf-8", "replace")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("slug", nargs="?", help="Slug or unique tour name phrase, omit for the directory")
    parser.add_argument("--json", action="store_true")
    url = INDEX
    try:
        args = parser.parse_args(argv)
        phrase = plain(args.slug)
        if args.slug is not None and not re.fullmatch(r"[a-z0-9 ]+", phrase):
            raise Invalid("Provide a tour name or slug from the directory")
        tours, skipped = directory(fetch(url), datetime.now(timezone.utc))
        if args.slug:
            tour = next((t for t in tours if t["slug"] == phrase.replace(" ", "-")), None)
            if not tour:
                require(not skipped, f"No exact match in partial sitemap. {skipped}")
                matches = [t for t in tours if f" {phrase} " in f" {plain(t['slug'])} "]
                if not matches:
                    raise Invalid("No matching English experience page")
                if len(matches) > 1:
                    raise Invalid("Choose a tour slug from " + ", ".join(t["slug"] for t in matches))
                tour = matches[0]
            url = tour["url"]
            page = fetch(url)
            row = detail(page, tour, datetime.now(timezone.utc))
            try:
                row["what_we_provide"] = provided(page)
            except ValueError:
                row["what_we_provide"] = None
                skipped.append(f"{tour['slug']}: unverified inclusions")
            rows = [row]
        else:
            rows = tours
        latest = max((r["modified"] for r in rows if r["modified"]), key=datetime.fromisoformat, default=None)
        meta = provenance(url, OWNER, latest_data=latest, licence="All rights reserved")
        scope = SCOPE
        if args.slug and rows[0]["price_valid_to"] < datetime.now(timezone.utc).astimezone(NZ).date().isoformat():
            scope = "Expired offer. Historical prices only. Current rates and times unknown. " + scope
        meta.update(scope=scope, timezone=ZONE, total=len(tours), returned=len(rows), paging_complete=True,
                    partial=bool(skipped), skipped=skipped, skipped_count=len(skipped))
        return result_envelope(rows, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, ET.ParseError) as exc:
        code, message = 6, f"Cannot verify experience: {exc}"
    return error_envelope(code, message, provenance(url, OWNER))


def main(argv):
    result = lookup(argv)
    m = result["meta"]
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], m["source_url"], m["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, m["source_url"], "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "readable listings.", ZONE, m["scope"])
        if m["partial"]:
            print("Partial results.", *m["skipped"])
        for row in result["results"]:
            print(row["slug"], row["url"], "modified", row["modified"] or "unknown")
            for key, value in row.items():
                if key not in ("slug", "url", "modified"):
                    if key == "what_we_provide":
                        value = " | ".join(value) if value else "unknown"
                    print(" ", key.replace("_", " "), value)
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
