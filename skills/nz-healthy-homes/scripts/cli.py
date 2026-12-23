#!/usr/bin/env python3
"""Read one NZ healthy homes guidance page with its general website disclaimer."""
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
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

SITE = "https://www.tenancy.govt.nz"
HOME = SITE + "/healthy-homes/"
DISCLAIMER = SITE + "/about-tenancy-services/disclaimer/"
OWNER = "Tenancy Services (Ministry of Business, Innovation and Employment)"
LICENCE = ("Crown copyright. Personal or non-commercial reproduction with attribution and applicable "
           "disclaimers. See https://www.tenancy.govt.nz/about-tenancy-services/copyright/")
PAGES = {
    "heating": ("heating-standard", "Heating standard"),
    "insulation": ("insulation-standard", "Insulation standard"),
    "ventilation": ("ventilation-standard", "Ventilation standard"),
    "moisture": ("moisture-ingress-and-drainage-standard", "Moisture ingress and drainage standard"),
    "draught": ("draught", "Draught stopping standard"),
    "exemptions": ("exemptions-to-the-healthy-homes-standards", "Exemptions to the healthy homes standards"),
    "statement": ("compliance-statement", "Compliance statement"),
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
    if "</html>" not in page or single(r"<h1>(.*?)</h1>", page).strip() != title:
        raise ValueError("Unexpected page title or incomplete response.")
    date = single(r'<p class="content-lastupdated">\s*Last updated:\s*([^<]+)</p>', page)
    updated = datetime.strptime(date.strip(), "%d %B %Y").date()
    if updated > datetime.now(NZ).date():
        raise ValueError("Unexpected future update date.")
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
    ids = set()
    toc = []
    accordion = False
    for block in sections[1:]:
        kind, anchor = single(r'^<div class="element ([^"]+)" id="([\w-]+)">', block)
        if kind == "elementjumplinks":
            toc.extend(re.findall(r'href="[^"]*#([\w-]+)"', block))
            continue
        if kind not in ("dnadesign__elemental__models__elementcontent", "elementaccordion") or anchor in ids:
            raise ValueError("Changed or repeated guidance section.")
        if kind == "elementaccordion":
            accordion = True
            if 'class="accordion_item_content_container"' not in block:
                raise ValueError("Missing expandable content.")
        ids.add(anchor)
        rows.append({"url": url + "#" + anchor, **Text().read(block)})
    if url == DISCLAIMER:
        if len(rows) < 2:
            raise ValueError("Missing general disclaimer.")
    elif not toc or set(toc) - ids or (title == "Heating standard" and not accordion):
        raise ValueError("Incomplete guidance sections or exemptions.")
    return updated.isoformat(), rows


def read(url, title):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"www.tenancy.govt.nz"},
                                        timeout=15, max_bytes=500_000)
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
        slug, title = PAGES[args.topic]
        url = HOME + slug + "/"
        output = read(url, title)
        time.sleep(5)  # Tenancy Services robots.txt crawl delay.
        url = DISCLAIMER
        output["meta"]["general_disclaimer"] = read(url, "Disclaimer")
        output["meta"]["scope"] = ("Published guidance text only. Images, tools and linked documents "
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
