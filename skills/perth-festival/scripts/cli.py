#!/usr/bin/env python3
"""Find Perth Festival 2027 season pages and read one programme entry."""
import argparse
from datetime import datetime, timedelta, timezone
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import unicodedata
import nzfetch

OWNER = "Perth Festival"
HOST = "www.perthfestival.com.au"
SITE = "https://" + HOST
INDEX = SITE + "/sitemap.xml"
PREFIX = SITE + "/program/season-2027/"
LICENCE = "Copyright Perth Festival. No open licence found."
AWST = timezone(timedelta(hours=8))
NOTE = ("2027 season URL index includes past events and series pages. Times are local to Perth (AWST, UTC+8). "
        "Date spans do not imply daily sessions. Check exceptions and access notes. Ticket availability unknown.")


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


def require(ok):
    if not ok:
        raise ValueError("Incomplete or changed festival listing")


def index(body):
    require("<!DOCTYPE" not in body and "<!ENTITY" not in body and "\ufffd" not in body)
    root = ET.fromstring(body)
    require(root.tag.endswith("}urlset"))
    pages = {}
    for entry in root:
        require(entry.tag.endswith("}url"))
        loc, = entry.findall("{*}loc")
        url = (loc.text or "").strip().rstrip("/")
        if not url.startswith(PREFIX):
            continue
        slug = url[len(PREFIX):]
        require(re.fullmatch(r"[a-z0-9-]+", slug) and slug not in pages)
        stamp, = entry.findall("{*}lastmod")
        modified = datetime.fromisoformat((stamp.text or "").strip().replace("Z", "+00:00"))
        require(modified.tzinfo and modified <= datetime.now(timezone.utc))
        pages[slug] = dict(slug=slug, url=url, modified=modified.astimezone(timezone.utc).isoformat())
    require(pages)
    return pages


class Panels(HTMLParser):
    """Read the visible timetable, access labels and terms in source order."""

    def __init__(self):
        super().__init__()
        self.depth = 0
        self.field = None
        self.sections = {}
        self.icons = []
        self.labels = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "div":
            classes = (attrs.get("class") or "").split()
            if self.depth:
                self.depth += 1
            elif "content-title" in classes:
                require(not self.field)
                self.field, self.depth, self.parts = "heading", 1, []
            elif "content-details" in classes:
                require(self.field == "pending")
                self.field, self.depth, self.parts = "body", 1, []
            elif "event-status" in classes:
                require(not self.field)
                self.field, self.depth, self.parts = "badge", 1, []
        if self.field == "body":
            if tag in ("br", "p", "li", "div"):
                self.parts.append("\n")
            if self.heading == "Access" and tag == "i":
                label = (attrs.get("aria-label") or "").strip()
                require(label)
                self.icons.append(label)

    def handle_data(self, data):
        if self.depth:
            self.parts.append(data)

    def handle_endtag(self, tag):
        if not self.depth:
            return
        if tag in ("p", "li", "div"):
            self.parts.append("\n")
        if tag != "div":
            return
        self.depth -= 1
        if self.depth:
            return
        lines = [" ".join(s.split()) for s in "".join(self.parts).splitlines() if s.strip()]
        if self.field == "heading":
            self.heading, = lines
            self.field = "pending"
        elif self.field == "body":
            require(self.heading not in self.sections and (lines or (self.heading == "Access" and self.icons)))
            self.sections[self.heading] = lines
            self.field = None
        else:
            require(lines)
            self.labels.extend(lines)
            self.field = None


def day(stamp):
    value = datetime.fromisoformat(stamp)
    require(value.utcoffset() == timedelta(hours=8))
    return value.date()


def detail(doc, row):
    require("</html>" in doc and "\ufffd" not in doc and 'rel="next"' not in doc)
    canonical, = re.findall(r'<link rel="canonical" href="([^"]+)"', doc)
    canonical = html.unescape(canonical).rstrip("/")
    blocks = [json.loads(s) for s in re.findall(r'<script type="application/ld\+json">(.*?)</script>', doc, re.S)]
    event, = [e for e in blocks if isinstance(e, dict) and e.get("@type") == "Event"]
    require(event["url"].rstrip("/") == canonical and event["eventStatus"].endswith("/EventScheduled"))
    if canonical != row["url"]:
        # Some canonical links use the event title. Check the actual programme route separately.
        require(canonical.startswith(SITE + "/") and "/" not in canonical[len(SITE) + 1:])
        payload, = re.findall(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', doc, re.S)
        current = json.loads(payload)["props"]["pageProps"]["globalUrls"]["currentUrl"]
        require(current.rstrip("/") == row["url"])
    heading, = re.findall(r"<h1\b[^>]*>(.*?)</h1>", doc, re.S)
    name = " ".join(html.unescape(re.sub(r"<[^>]*>", "", heading)).split())
    require(name and name == " ".join(event["name"].split()))
    first, last = day(event["startDate"]), day(event["endDate"])
    require(first <= last and first.year in (2026, 2027) and last.year in (2026, 2027))
    panels = Panels()
    panels.feed(doc)
    panels.close()
    require(not panels.field and {"Dates & Times", "Location", "Tickets"} <= panels.sections.keys())
    require(doc.count('class="content-title"') == len(panels.sections))
    return dict(row, name=name, start_date=first.isoformat(), end_date=last.isoformat(),
                past_date_span=last < datetime.now(AWST).date(), page_labels=panels.labels,
                access_icons=panels.icons, sections=panels.sections)


def get(url):
    return nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=15, max_bytes=2000000)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    who = parser.add_mutually_exclusive_group(required=True)
    who.add_argument("--search", help="words in the 2027 season URL, or * for all")
    who.add_argument("--event", help="exact slug from search")
    parser.add_argument("--json", action="store_true")
    retry = None
    meta = provenance(INDEX, OWNER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        term = (args.search if args.search is not None else args.event).strip().lower()
        if not term or (args.search is not None and not plain(term)) or (args.event is not None and not re.fullmatch(r"[a-z0-9-]+", term)):
            raise Invalid("Supply URL words or an exact season slug")
        pages = index(get(INDEX))
        if args.event is not None:
            if term not in pages:
                raise Invalid("No matching slug in the season index")
            page = pages[term]
            url = page["url"]
            meta = provenance(url, OWNER, licence=LICENCE)
            rows = [detail(get(url), page)]
        else:
            url = INDEX
            rows = [v for k, v in pages.items() if term == "*" or all(w in plain(k) for w in plain(term).split())]
            if not rows:
                raise Invalid("No matching 2027 season URL. Other listings unknown.")
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=max(r["modified"] for r in rows))
        meta.update(total_season_pages=len(pages), returned=len(rows), paging_finished=True,
                    index_url=INDEX, note=NOTE, timezone="Australia/Perth", currency="AUD")
        return result_envelope(rows, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = str(exc), exc.retry_after
    except (ValueError, KeyError, TypeError, OSError, OverflowError, AttributeError, ET.ParseError) as exc:
        code, message = 6, f"Could not verify the season listing ({exc})"
    return error_envelope(code, message, meta, retry_after=retry)


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(m["source_url"], data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, m["source_url"], "retrieved", m["retrieved_at"])
        print(f"{m['returned']}/{m['total_season_pages']} season URLs. Prices in AUD.", NOTE)
        for row in data["results"]:
            print(row["slug"], row["url"], "sitemap modified", row["modified"])
            if "sections" in row:
                print(row["name"], row["start_date"], "to", row["end_date"], *row["page_labels"])
                if row["past_date_span"]:
                    print("Past date range")
                print("Access icons", ", ".join(row["access_icons"]) or "unknown")
                for heading, lines in row["sections"].items():
                    print(heading, *lines, sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
