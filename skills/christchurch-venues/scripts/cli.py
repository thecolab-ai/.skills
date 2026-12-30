#!/usr/bin/env python3
"""Find Venues Ōtautahi event links or read one public Christchurch listing."""
import unicodedata
import argparse
from datetime import date, datetime
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

HOST = "venuesotautahi.co.nz"
BASE = "https://" + HOST
INDEX = BASE + "/sitemap.xml"
PREFIX = BASE + "/whats-on/"
OWNER = "Venues Ōtautahi"
CAUTION = ("Partial coverage including archives. Sitemap dates are page modifications. "
           "Headline times may differ from performance times. Check notes and source for changes, "
           "additional sessions and cancellations. Ticket availability unknown.")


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
    raw, _, final = nzfetch.fetch_bytes(url, expect_json=False,
                                      allowed_hosts=[HOST], timeout=12, max_bytes=1_500_000)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != expected.scheme or actual.hostname != expected.hostname
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")
            or actual.query != expected.query):
        raise ValueError("Redirect changed the requested page or filters")
    return raw.decode("utf-8")


def links(xml, today, skipped=None):
    root = ET.fromstring(xml)
    rows = {}
    seen = set()
    if skipped is None:
        skipped = []
    if not root.tag.endswith("}urlset") or not xml.strip().endswith("</urlset>"):
        raise ValueError("Unexpected sitemap")
    for number, item in enumerate(root, 1):
        locs = item.findall("{*}loc")
        if not item.tag.endswith("}url"):
            raise ValueError("Unexpected sitemap entry")
        if len(locs) != 1 or not locs[0].text:
            skipped.append(f"sitemap entry {number}")
            continue
        url = locs[0].text
        if not url.startswith(PREFIX) or url == PREFIX:
            continue
        slug = url.removeprefix(PREFIX)
        if slug in seen:
            raise ValueError("Duplicate event link")
        seen.add(slug)
        try:
            modified, = item.findall("{*}lastmod")
            stamp = modified.text or ""
            if not re.fullmatch("[a-z0-9-]+", slug) or date.fromisoformat(stamp) > today:
                raise ValueError
        except ValueError:
            skipped.append(slug if re.fullmatch("[a-z0-9-]+", slug) else f"sitemap entry {number}")
            continue
        rows[slug] = dict(slug=slug, url=url, page_modified=stamp)
    if not rows:
        raise ValueError("No verifiable event links in sitemap")
    return rows


def clean(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def parse_day(value):
    day = datetime.strptime(value, "%A, %d %B %Y").date()
    if not value.startswith(day.strftime("%A,")):
        raise ValueError("Day and date disagree")
    return day


def withdrawn(markup):
    return re.search(
        r"<!--|<(?:del|s|strike|script|style|template)\b|<[^>]*(?:\bhidden\b|display\s*:\s*none|line-through)",
        markup, re.I)


class VisiblePanels(HTMLParser):
    """Keep the original markup for panel checks, omitting hidden subtrees."""

    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.parts = []
        self.hidden = []

    def handle_starttag(self, tag, attrs):
        markup = self.get_starttag_text()
        fields = dict(attrs)
        # The map container uses overflow-hidden, which only clips its edges.
        if (self.hidden or tag in ("template", "script", "style", "del", "s", "strike")
                or "hidden" in fields or "hidden" in (fields.get("class") or "").split()
                or fields.get("aria-hidden") == "true"
                or re.search(r"display\s*:\s*none|line-through", fields.get("style") or "", re.I)):
            if not self.hidden:
                self.handle_comment("")
            if tag not in ("area", "base", "br", "col", "embed", "hr", "img", "input",
                           "link", "meta", "param", "source", "track", "wbr"):
                self.hidden.append(tag)
        else:
            self.parts.append(markup)

    def handle_endtag(self, tag):
        if not self.hidden:
            self.parts.append(f"</{tag}>")
        elif tag == self.hidden[-1]:
            self.hidden.pop()

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)

    def handle_entityref(self, name):
        self.handle_data(f"&{name};")

    def handle_charref(self, name):
        self.handle_data(f"&#{name};")

    def handle_comment(self, data):
        # A removal inside a schedule must still invalidate the whole panel.
        self.handle_data("<!-- omitted -->")


def details(page, link, today):
    if (f'<link rel="canonical" href="{link["url"]}">' not in page or "</html>" not in page
            or "\ufffd" in page or page.count("<!-- Event Description -->") != 1):
        raise ValueError("Wrong or incomplete event page")
    headers = re.findall(r'<h1 class="h5 text-offset-y">([^<]+)</h1>\s*<ul [^>]+>(.*?)</ul>', page, re.S)
    if len(headers) != 2 or headers[0] != headers[1]:
        raise ValueError("Missing or inconsistent event headers")
    title, fields = headers[0]
    values = [clean(s) for s in re.findall(r'<span class="text-offset-y">([^<]+)</span>', fields)]
    if (len(values) not in (2, 3, 4) or fields.count("<li ") != len(values)
            or not all(values) or not clean(title) or re.search(r"<[^>]*(?:\bhidden\b|display\s*:\s*none|line-through)", fields, re.I)):
        raise ValueError("Missing or changed event fields")
    venue = values.pop() if "icon-pin.svg" in fields.split("<li ")[-1] else None
    doors = None
    if len(values) > 1 and re.fullmatch(r"Doors open\s+.+", values[-1], re.I):
        doors = values.pop()
    if len(values) > 2:
        raise ValueError("Unexpected event time fields")
    start, _, end = values[0].partition(" - ")
    day = parse_day(start)
    last_day = parse_day(end) if end else None
    if last_day and last_day < day:
        raise ValueError("Reversed headline dates")
    time = end_time = None
    if len(values) == 2:
        time, _, end = values[1].partition(" - ")
        datetime.strptime(time, "%I:%M %p")
        if end:
            datetime.strptime(end, "%I:%M %p")
            end_time = end
    # This optional panel can contain more dates, gate times or presale information.
    before = page.split("<!-- Event Description -->")[0].rsplit("</section>", 1)[-1]
    panels = re.findall(r'<div class="rich-text" data-testid="rich-text-block">\s*(.*?)</div>', before, re.S)
    if (len(panels) > 1 or (not panels and clean(before))
            or (panels and (not clean(panels[0]) or "<div" in panels[0]))):
        raise ValueError("Unrecognised event information panel")
    # Some listings have a second, separately labelled schedule below the description.
    parser = VisiblePanels()
    parser.feed(page.split("<!-- Event Description -->")[1])
    parser.close()
    visible = "".join(parser.parts)
    description = visible.split("<section", 1)[0]
    shows = re.findall(r'<p class="body-1 text-offset-y">Show Information</p>\s*</div>\s*'
                       r'<div class="rich-text" data-testid="rich-text-block">(.*?)</div>', description, re.S)
    show = clean(shows[0]) if len(shows) == 1 and "<div" not in shows[0] and not withdrawn(shows[0]) else None
    addresses = re.findall(r'<div class="rich-text w-1/2 md:w-full md:col-span-2" data-testid="rich-text-block">'
                           r'\s*<p>([^<>]+)</p>\s*<p><a [^>]+>(?:<span[^>]*>)?(?:<u>)?GOOGLE MAPS', visible)
    address = clean(addresses[0]) if venue and len(addresses) == 1 else None
    return dict(link, name=clean(title), headline_date=day.isoformat(), headline_date_past=day < today,
                headline_end_date=last_day.isoformat() if last_day else None,
                headline_time=time, headline_end_time=end_time,
                doors_open=doors, venue=venue, venue_address=address, show_information=show,
                information=clean(panels[0]) if panels and not withdrawn(before) else None)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--search", help="words in the event page slug")
    mode.add_argument("--event", help="exact slug from --search")
    parser.add_argument("--json", action="store_true")
    url = INDEX
    try:
        args = parser.parse_args(argv)
        terms = plain(args.search).split()
        if args.event is None and not terms:
            raise Invalid("Supply event search words")
        today = datetime.now(NZ).date()
        skipped = []
        pages = links(fetch(INDEX), today, skipped)
        if args.event is not None:
            if args.event in skipped:
                raise ValueError(f"Unverified sitemap entry for {args.event}")
            if args.event not in pages:
                raise Invalid("Unknown event slug. Use --search to find listed pages.")
            link = pages[args.event]
            url = link["url"]
            rows = [details(fetch(url), link, today)]
        else:
            # Apostrophes may become slug separators (bluey-s) or disappear (womens).
            rows = [r for s, r in pages.items() if all(t in s or t in re.sub(r"-(?=[a-z]\b)", "", s) for t in terms)]
            if not rows and skipped:
                raise ValueError(f"Cannot verify match. Skipped {len(skipped)} entries: " + ", ".join(skipped))
            if not rows:
                raise Invalid("No matching URL in sitemap. Event coverage unknown.")
        meta = provenance(url, OWNER, latest_data=max((r["page_modified"] for r in rows), default=None))
        meta.update(sitemap=INDEX, indexed=len(pages), matches=len(rows), paging_complete=True,
                    partial=True, timezone="Pacific/Auckland", warning=CAUTION,
                    skipped_count=len(skipped), skipped=skipped)
        result = result_envelope(rows, meta)
    except (ValueError, ET.ParseError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        msg = ("network error: " if code in (4, 5) else "") + str(exc)
        result = error_envelope(code, msg, provenance(url, OWNER), retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], url, file=sys.stderr)
    else:
        print(f"{OWNER} | {url} | retrieved {meta['retrieved_at']}")
        print(f"{len(rows)} matches from {len(pages)} indexed links | full sitemap | {meta['warning']}")
        if skipped:
            print("Skipped", len(skipped), "sitemap entries |", ", ".join(skipped))
        for r in rows:
            print(r["slug"], r["url"], "modified", r["page_modified"])
            if "name" in r:
                dates = " - ".join(filter(None, (r["headline_date"], r["headline_end_date"])))
                hours = " - ".join(filter(None, (r["headline_time"], r["headline_end_time"])))
                print(r["name"], r["venue"] or "venue unknown", dates, hours or "time unknown",
                      "Pacific/Auckland", "(first headline date has passed)" if r["headline_date_past"] else "")
                if r["doors_open"]:
                    print(r["doors_open"], "Pacific/Auckland")
                print("Information panel |", r["information"] or "unknown")
                if r["show_information"]:
                    print("Show Information |", r["show_information"])
                if r["venue_address"]:
                    print("Venue address |", r["venue_address"])
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
