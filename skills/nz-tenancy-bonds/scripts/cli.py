#!/usr/bin/env python3
"""Read one NZ rental bond guidance page with its general website disclaimer."""
import argparse
import json
import re
import sys
import time
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

SITE = "https://www.tenancy.govt.nz"
HOME = SITE + "/rent-bond-and-bills/bond/"
DISCLAIMER = SITE + "/about-tenancy-services/disclaimer/"
OWNER = "Tenancy Services (Ministry of Business, Innovation and Employment)"
LICENCE = ("Crown copyright. Personal or non-commercial reproduction with attribution and applicable "
           "disclaimers. See https://www.tenancy.govt.nz/about-tenancy-services/copyright/")
PAGES = {
    "general": (
        "charging-a-bond/charging-a-general-bond", "Charging a general bond",
        (
            "6700-intro",
            "6701-what-a-general-bond-covers",
            "6702-how-much-landlords-can-charge-for-general-bond",
            "6703-what-can-be-used-as-bond",
            "6704-once-a-landlord-charges-a-general-bond",
        ),
    ),
    "pet": (
        "charging-a-bond/charging-a-pet-bond", "Charging a pet bond",
        (
            "6705-when-landlords-can-charge-a-pet-bond",
            "6706-what-a-pet-bond-covers",
            "6707-how-much-landlords-can-charge-for-pet-bond",
            "6708-if-the-landlord-asks-for-a-guarantor",
            "6709-once-a-landlord-charges-a-pet-bond",
        ),
    ),
    "paying": (
        "paying-a-bond", "Paying a bond",
        (
            "6710-intro",
            "6711-how-tenants-can-pay-the-bond",
            "6712-bond-receipts",
            "6713-the-landlord-must-lodge-a-bond",
            "6714-do-a-property-inspection",
        ),
    ),
    "lodging": (
        "about-lodging-a-bond", "Lodging a bond",
        (
            "6776-who-needs-to-lodge-a-bond",
            "6777-when-a-bond-does-not-have-to-be-lodged",
            "6778-timeframe-to-lodge-a-bond",
            "6779-how-to-lodge-a-bond",
            "6780-once-the-bond-is-lodged",
        ),
    ),
    "changes": (
        "increasing-or-decreasing-a-bond", "Increasing or decreasing a bond",
        (
            "6737-when-the-landlord-can-increase-the-bond",
            "6738-what-happens-if-the-bond-is-increased",
            "6739-when-the-landlord-can-decrease-the-bond",
            "6740-what-happens-if-the-bond-is-decreased",
        ),
    ),
}


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


class Text(HTMLParser):
    """Preserve headings, list boundaries, link targets and the order of conditions."""
    BLOCK = {"p", "li", "h2", "h3", "h4", "h5", "br", "td", "tr", "ul", "ol", "div"}

    def __init__(self):
        super().__init__()
        self.lines = []
        self.line = ""
        self.links = []
        self.depth = 0

    def flush(self):
        value = " ".join(self.line.split())
        if value and self.lines[-1:] != [value]:
            self.lines.append(value)
        self.line = ""

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "iframe", "style", "form"):
            raise ValueError("Unexpected embedded content in page text.")
        if tag == "div":
            self.depth += 1
        if tag in self.BLOCK:
            self.flush()
        if tag == "li":
            self.line = "• "
        href = dict(attrs).get("href")
        if tag == "a" and href:
            url = urljoin(SITE, href)
            if url.startswith(("https://", "http://")):
                self.links.append(url)

    def handle_endtag(self, tag):
        if tag == "div":
            self.depth -= 1
        if tag in self.BLOCK:
            self.flush()

    def handle_data(self, data):
        self.line += data

    def read(self, fragment):
        self.feed(fragment)
        self.close()
        self.flush()
        if self.depth or not self.lines:
            raise ValueError("Incomplete or blank content block.")
        return {"text": "\n".join(self.lines), "links": self.links}


def single(pattern, page):
    found = re.findall(pattern, page, re.S)
    if len(found) != 1:
        raise ValueError("Expected one matching Tenancy Services page element.")
    return found[0]


def parse(page, title, url):
    if ("</html>" not in page or "\ufffd" in page or re.search(r'rel=["\x27]next|[?&]page=', page, re.I)
            or single(r"<h1>(.*?)</h1>", page).strip() != title):
        raise ValueError("Unexpected page title or incomplete response.")
    empty_page.no_next_page(page)
    date = single(r'<p class="content-lastupdated">\s*Last updated:\s*([^<]+)</p>', page)
    updated = datetime.strptime(date.strip(), "%d %B %Y").date()
    if updated > datetime.now(NZ).date() or (url != DISCLAIMER and updated.isoformat() < "2026-06-29"):
        raise ValueError("Unexpected update date.")
    if url == DISCLAIMER:
        # Only the general terms apply. The following accordions cover interactive tools.
        end = '<div class="element elementaccordion"'
    else:
        end = '<div class="rating rating--pad"'
    start = '<div class="introduction">'
    if page.count(start) != 1 or end not in page.split(start)[1]:
        raise ValueError("Missing article boundaries.")
    article = start + page.split(start)[1].split(end)[0]
    sections = re.split(r'(?=<div class="element )', article)
    rows = [{"url": url, **Text().read(sections[0])}]
    anchors = []
    for block in sections[1:]:
        anchor = single(r'^<div class="element dnadesign__elemental__models__elementcontent" id="([\w-]+)">', block)
        if (block.count("<li") != block.count("</li>") or block.count("<p>") != block.count("</p>")
                or not re.search(r"<p>[^<\s]", block)):
            raise ValueError("Missing or incomplete guidance.")
        anchors.append(anchor)
        rows.append({"url": url + "#" + anchor, **Text().read(block)})
    if url == DISCLAIMER:
        if not anchors:
            raise ValueError("Missing general disclaimer.")
    else:
        expected, = [ids for slug, name, ids in PAGES.values() if title == name]
        if tuple(anchors) != expected:
            raise ValueError("Changed bond guidance sections. Check for new or missing conditions.")
    return updated.isoformat(), rows


def read(url, title):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"www.tenancy.govt.nz"},
                                        timeout=15, max_bytes=500_000, same_page=True)
    if final != url:
        raise ValueError("Unexpected Tenancy Services redirect.")
    updated, rows = parse(body.decode("utf-8"), title, url)
    meta = provenance(url, OWNER, licence=LICENCE, latest_data=updated)
    meta.update(title=title, total=len(rows), paging_complete=True)
    return result_envelope(rows, meta)


def run(argv):
    url = HOME
    try:
        parser = Parser(description=__doc__, allow_abbrev=False)
        parser.add_argument("topic", choices=PAGES)
        parser.add_argument("--json", action="store_true")
        args = parser.parse_args(argv)
        slug, title, _ = PAGES[args.topic]
        url = HOME + slug + "/"
        output = read(url, title)
        time.sleep(5)  # Tenancy Services robots.txt crawl delay.
        url = DISCLAIMER
        output["meta"]["general_disclaimer"] = read(url, "Disclaimer")
        output["meta"]["scope"] = ("Published guidance text only. Dollar figures are NZD. Images, tools and linked documents "
                                   "are excluded. Page update dates do not establish current law.")
        return output
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER),
                              retry_after=getattr(exc, "retry_after", None))
    except ValueError as exc:
        return error_envelope(2 if isinstance(exc, Invalid) else 6, str(exc), provenance(url, OWNER))


def display(data):
    meta = data["meta"]
    print(f"{meta['publisher']} | {meta['title']} | updated {meta['latest_data']}")
    print(f"{meta['source_url']} | retrieved {meta['retrieved_at']}")
    for row in data["results"]:
        print("\n" + row["text"])
        for link in row["links"]:
            print(link)


def main(argv):
    output = run(argv)
    error = output.get("error")
    if "--json" in argv:
        print(json.dumps(output, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        print(output["meta"]["licence"])
        print(output["meta"]["scope"])
        display(output)
        print()
        display(output["meta"]["general_disclaimer"])
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
