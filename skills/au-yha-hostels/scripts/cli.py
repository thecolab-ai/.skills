#!/usr/bin/env python3
"""Find YHA Australia hostels or read arrival details for one listed property."""
import html
import unicodedata
import argparse
from collections import Counter
from html import unescape
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch

BASE = "https://www.yha.com.au"
INDEX = BASE + "/hostels/"
STATES = {"NSW": "New South Wales", "QLD": "Queensland", "VIC": "Victoria",
          "SA": "South Australia", "TAS": "Tasmania", "WA": "Western Australia"}
NOTICE = ("Undated listings may include future openings. Availability unknown. Read property and "
          "arrival conditions together. Times are property local. Commercial use needs prior written permission.")
LICENCE = "© YHA Australia. All rights reserved. " + BASE + "/disclaimer/"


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


def require(ok, message):
    if not ok:
        raise ValueError(message)


class PublishedMarkup(HTMLParser):
    """Keep the original markup outside comments, templates and hidden subtrees."""

    VOID = set("area base br col embed hr img input link meta param source track wbr".split())

    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.parts = []
        self.hidden = None
        self.depth = 0

    def handle_starttag(self, tag, attrs):
        self.open_element(tag, attrs, tag in self.VOID)

    def handle_startendtag(self, tag, attrs):
        self.open_element(tag, attrs, True)

    def open_element(self, tag, attrs, closed):
        if self.hidden:
            if tag == self.hidden and not closed:
                self.depth += 1
            return
        a = {key: (value or "").strip().lower() for key, value in attrs}
        if (tag in {"template", "script", "style", "noscript"} or "hidden" in a
                or a.get("aria-hidden") == "true" or "hidden" in a.get("class", "").split()
                or re.search(r"display\s*:\s*none|visibility\s*:\s*hidden", a.get("style", ""))):
            if not closed:
                self.hidden, self.depth = tag, 1
        else:
            self.parts.append(self.get_starttag_text())

    def handle_endtag(self, tag):
        if not self.hidden:
            self.parts.append(f"</{tag}>")
        elif tag == self.hidden:
            self.depth -= 1
            if self.depth == 0:
                self.hidden = None

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)

    def handle_entityref(self, name):
        self.handle_data(f"&{name};")

    def handle_charref(self, name):
        self.handle_data(f"&#{name};")


def published(body):
    parser = PublishedMarkup()
    parser.feed(body)
    parser.close()
    require(not parser.hidden, "unfinished hidden element")
    return "".join(parser.parts)


def visible(fragment):
    require(not re.search(r'<(?:s|del|strike|script|style|template)\b|\shidden\b|aria-hidden="true"|'
                          r'class="[^"]*\bhidden\b|display\s*:\s*none|visibility\s*:\s*hidden', fragment, re.I),
            "hidden or withdrawn text")
    value = " ".join(unescape(re.sub("<[^>]+>", " ", fragment)).split())
    require(value and "\ufffd" not in value and "\x00" not in value, "missing or corrupt field")
    return value


def page(body, url, title):
    require(body.rstrip().lower().endswith("</html>"), "incomplete page")
    require(re.findall(r'<link href="([^"]*)" rel="canonical"', body) == [url], "unexpected canonical URL")
    heading, = re.findall(r"<h1\b[^>]*>.*?</h1>", body, re.S)
    require(visible(heading) == title, "page heading disagrees with listing")


def card(fragment, state):
    block, = re.findall(r'^<div class="hostelListingTile .*?data-partial="HostelListingTile">.*?'
                         r'<a class="hostelListingTile-detailsBtn [^"]+" href="[^"]+">Details</a>', fragment, re.S)
    visible(block)
    path, title = re.findall(r'<h3 class="hostelListingTile-name">\s*<a href="([^"]+)" class="link">'
                             r'(.*?)</a>\s*</h3>', block, re.S)[0]
    require(block.count('class="hostelListingTile-name"') == 1 and
            re.findall(r'href="([^"]+)"', block) == [path] * 3, "conflicting listing links")
    match = re.fullmatch(r"/hostels/" + state.lower() + r"/[a-z0-9-]+/([a-z0-9-]+)/", path)
    require(match, "unexpected listing path")
    location, = re.findall(r'<div class="hostelListingTile-location">(.*?)</div>', block, re.S)
    return dict(name=visible(title), location=visible(location), state=state, hostel=match[1], url=BASE + path)


def listings(body, state):
    # Preserve replacement characters for visible() to reject the affected card.
    checked = re.sub(r'<div class="hostelListingTile .*?Details</a>',
                     lambda m: m[0].replace("�", "&#xfffd;"), body, flags=re.S)
    empty_page.whole_list(checked)
    body = published(body)
    page(body, INDEX + state.lower() + "/", "Explore " + STATES[state] + " with YHA")
    require(not re.search(r'''rel=["']next|load more|show more|pagination''', body, re.I),
            "unexpected paging on state page")
    parts = re.split(r'(?=<div\b[^>]*class="hostelListingTile )', body)[1:]
    require(parts and len(parts) >= max(body.count('data-partial="HostelListingTile"'),
                                        body.count('class="hostelListingTile-detailsBtn ')), "cannot account for all listing cards")
    parsed, skipped, rows = [], [], []
    for pos, part in enumerate(parts, 1):
        try:
            parsed.append((pos, card(part, state)))
        except (IndexError, ValueError):
            skipped.append(dict(position=pos, reason="unverified listing name, location or links"))
    counts = Counter(r["hostel"] for _, r in parsed)
    for pos, row in parsed:
        if counts[row["hostel"]] > 1:
            skipped.append(dict(position=pos, reason="duplicate hostel", hostel=row["hostel"]))
        else:
            rows.append(row)
    require(rows, "no verified listings")
    return rows, skipped


def field(body, label, copies):
    values = re.findall(r'(<tr\b[^>]*>)\s*<td class="findUs-fieldname">\s*' + label + r':</td>\s*<td>(.*?)</td>\s*</tr>', body, re.S)
    require(len(values) == copies, "missing or changed " + label + " rows")
    values = [tag + v for tag, v in values]
    if label == "Address":
        values = [re.sub(r'<a itemprop="showlocation"[^>]*>Show location map</a>', "", v) for v in values]
    values = {visible(v).replace(" ,", ",") for v in values}
    require(len(values) == 1, "conflicting " + label + " rows")
    first = values.pop()
    return first.rstrip(",") if label == "Address" else first


def details(body, row):
    body = published(body)
    page(body, row["url"], row["name"])
    copies = body.count('class="findUs-fieldname">Property:')
    require(copies in (1, 2), "missing or repeated property tables")
    region = field(body, "State", copies)
    require(re.fullmatch(row["state"] + r", [0-9]{4}", region), "unexpected state or postcode")
    if '<h2 class="mode-heading">Facilities</h2>' in body:
        items = re.findall(r'<span class="mode-amenity__label">(.*?)</span>', body, re.S)
        count = body.count('data-block="ModeAmenityBlock"')
    else:
        require('<h3 class="hostelFeatureBlock-header">Facilities</h3>' in body, "missing facilities heading")
        section, = re.findall(r'<ul class="hostelFeatureBlock-list">(.*?)</ul>', body, re.S)
        items = re.findall(r'<li class="hostelFeatureBlock-item">(.*?)</li>', section, re.S)
        count = section.count("<li")
    require(items and len(items) == count, "cannot verify facilities list")
    return dict(row, address=field(body, "Address", copies), state_postcode=region,
                property=field(body, "Property", copies), reception=field(body, "Reception", copies),
                check_in=field(body, "Check in", copies), check_out=field(body, "Check out", copies),
                facilities=[visible(item) for item in items])


def fetch(url):
    return nzfetch.fetch_text(url, allowed_hosts={"www.yha.com.au"}, max_bytes=2000000, timeout=25, same_page=True)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--state", required=True, choices=STATES, type=str.upper)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--query", help="substring of name or location")
    group.add_argument("--hostel", help="exact hostel slug from state results")
    parser.add_argument("--json", action="store_true", help="always JSON")
    url = INDEX
    summary = {"notice": NOTICE}
    try:
        args = parser.parse_args(argv)
        if args.query is not None and not plain(args.query):
            raise Invalid("Enter a nonblank search term")
        if args.hostel is not None and not re.fullmatch("[a-z0-9-]+", args.hostel):
            raise Invalid("Use the hostel slug from the state listing")
        url += args.state.lower() + "/"
        rows, skipped = listings(fetch(url), args.state)
        summary.update(state_url=url, total=len(rows)+len(skipped), partial=bool(skipped),
                       skipped_count=len(skipped), skipped=skipped, paging_complete=True)
        query = plain((args.query or ""))
        results = [r for r in rows if (not args.hostel or r["hostel"] == args.hostel)
                   and any(query in plain(r[key]) for key in ("name", "location"))]
        if not results:
            if skipped:
                raise ValueError("no verified match in partial listing")
            raise Invalid("No matching hostel on this state page")
        if args.hostel:
            url = results[0]["url"]
            results = [details(fetch(url), results[0])]
        meta = provenance(url, "YHA Australia", licence=LICENCE)
        return result_envelope(results, dict(meta, returned=len(results), **summary))
    except (Invalid, ValueError, nzfetch.FetchError) as exc:
        meta = dict(provenance(url, "YHA Australia", licence=LICENCE), **summary)
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            return error_envelope(code, str(exc), meta, retry_after=exc.retry_after)
        if isinstance(exc, Invalid):
            return error_envelope(2, str(exc), meta)
        return error_envelope(6, f"Cannot verify YHA listing: {exc}", meta)


if __name__ == "__main__":
    result = lookup(sys.argv[1:])
    print(json.dumps(result, ensure_ascii=False))
    sys.exit(result.get("error", {}).get("code", 0))
