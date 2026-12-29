#!/usr/bin/env python3
"""Read Australian Press Council adjudication citations."""
import argparse
from collections import Counter
from datetime import datetime
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "presscouncil.org.au"
BASE = "https://" + HOST
LATEST = BASE + "/latest-adjudications"
INDEX = BASE + "/sitemap.xml"
PREFIX = BASE + "/document/"
OWNER = "Australian Press Council"
CREDIT = "© Australian Press Council"
NOTE = ("Council date as listed, Australian calendar. No update time or finding inferred. "
        "Check the original adjudication for the decision.")
BY_NUMBER = ("Number-prefixed sitemap links and known archive exceptions, verified against document headers. "
             "Other URLs may omit or misstate the adjudication number.")
# Candidate paths only. These still have to appear in the current document
# sitemap and pass the same canonical URL, number, date and publication checks.
ARCHIVE_PATHS = {
    "1510": "1010-andrew-robertson", "1521": "1540", "1522": "1541",
    "1523": "1543", "1524": "1544", "1531": "1551", "1532": "1553",
    "1533": "1559", "1535": "1555", "1623": "1439", "1672": "1413",
    "1692": "complainant-65", "1762": "1262",
}
BY_PAGE = "First Latest Adjudications page only. Older pages are outside this lookup."
HIDDEN = re.compile(r"<(?:s|strike|del|template)\b|<[^>]*(?:\bhidden\b|display\s*:\s*none|line-through)", re.I)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class CouncilMarkup(HTMLParser):
    """Track withdrawal on each listing or document, including its ancestors."""

    VOID = set("area base br col embed hr img input link meta param source track wbr".split())

    def __init__(self, page):
        super().__init__()
        self.cards = []
        self.headers = []
        self.stack = []
        self.feed(page)
        self.close()

    def handle_starttag(self, tag, attrs):
        if tag in self.VOID:
            return
        hidden = bool(self.stack and self.stack[-1][1]) or tag in ("del", "s", "strike", "template")
        for key, value in attrs:
            if key == "hidden" or (key == "aria-hidden" and (value or "").strip().lower() == "true"):
                hidden = True
            if key == "style" and re.search(
                r"display\s*:\s*none|visibility\s*:\s*(?:hidden|collapse)|line-through", value or "", re.I
            ):
                hidden = True
        self.stack.append((tag, hidden))
        wrapper = "repeater-div-wrap" in (dict(attrs).get("class") or "").split()
        listing = ("data-id", "div_block-29-580") in attrs
        if wrapper or listing:
            self.cards.append(hidden or tag != "div" or not (wrapper and listing))
        if tag == "div" and ("id", "div_block-1137-7") in attrs:
            self.headers.append(hidden)

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts=[HOST], timeout=15, max_bytes=1_000_000)
    # The public sitemap index redirects to the Yoast index.
    if final != url and not (url == INDEX and final == BASE + "/sitemap_index.xml"):
        raise ValueError("Unexpected source redirect")
    return body.decode("utf-8")


def locations(raw, root_name, element, skipped=None, source=""):
    root = ET.fromstring(raw)
    if not root.tag.endswith("}" + root_name) or (root.text or "").strip():
        raise ValueError("Unexpected sitemap")
    if any((child.tail or "").strip() for child in root):
        raise ValueError("Unexpected sitemap")
    for pos, child in enumerate(root, 1):
        locs = child.findall("{*}loc")
        if not child.tag.endswith("}" + element):
            raise ValueError("Unrecognised sitemap entry")
        if len(locs) != 1 or not (locs[0].text or "").startswith(BASE + "/"):
            if skipped is None:
                raise ValueError("Unrecognised sitemap link")
            skipped.append(f"{source} entry {pos}: invalid document link")
            continue
        yield locs[0].text


def targets(number):
    maps = {}
    for url in locations(fetch(INDEX), "sitemapindex", "sitemap"):
        if url.startswith(BASE + "/document-sitemap"):
            part, = re.findall(r"/document-sitemap([1-9][0-9]?)\.xml$", url)
            if int(part) in maps:
                raise ValueError("Repeated document map")
            maps[int(part)] = url
    if not maps or sorted(maps) != list(range(1, len(maps)+1)):
        raise ValueError("Missing document map")
    urls, missing, skipped = [], [], []
    for url in maps.values():
        links = list(locations(fetch(url), "urlset", "url", skipped, url))
        if not any(link.startswith(PREFIX) for link in links):
            missing.append(url)
            continue
        for pos, link in enumerate(links, 1):
            if not link.startswith(PREFIX):  # also contains advisory guidelines
                continue
            slug = link.removeprefix(PREFIX)
            if not re.fullmatch(r"[a-z0-9-]+", slug):
                skipped.append(f"{url} link {pos}: invalid document path")
                continue
            if (slug.startswith(number + "-") or slug == ARCHIVE_PATHS.get(number)) and link not in urls:
                urls.append(link)
    return urls, missing, skipped


def verified_page(page, url):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    if "<!--" in page or "-->" in page:
        raise ValueError("Incomplete HTML comment")
    if (f'<link rel="canonical" href="{url}"' not in page or "</html>" not in page
            or page.count('rel="canonical"') != 1):
        raise ValueError("Unconfirmed Council page")
    return page


def field(block, key):
    raw, = re.findall(r'<span [^>]*\b' + key + r'[^>]*>([^<]*)</span>', block)
    value = " ".join(html.unescape(raw).split())
    if not value or "\ufffd" in value:
        raise ValueError("Unreadable field")
    return value


def citation(url, number, stamp, publisher, today):
    if not re.fullmatch(r"[1-9][0-9]*", number) or not publisher.startswith("/ ") or not publisher[2:].strip():
        raise ValueError("Unverified number or publication")
    if not url.startswith(PREFIX) or not re.fullmatch("[a-z0-9-]+", url.removeprefix(PREFIX)):
        raise ValueError("Unrecognised document URL")
    day = datetime.strptime(stamp, "%d-%b-%Y").date()
    if day > today:
        raise ValueError("Future Council date")
    return dict(number=number, date=day.isoformat(), publication=publisher[2:], url=url)


def document(page, url, number, today):
    page = verified_page(page, url)
    if CouncilMarkup(page).headers != [False]:
        raise ValueError("Missing or withdrawn adjudication header")
    header, = re.findall(r'<div id="div_block-1137-7".*?<article\b', page, re.S)
    if HIDDEN.search(header) or 'Adjudication <span id="span-164-7"' not in header:
        raise ValueError("Unverified adjudication header")
    actual = field(header, 'id="span-164-7"')
    publisher = field(header, 'id="span-2130-7"')
    if actual != number or publisher != "/ " + field(header, 'id="span-1139-7"'):
        raise ValueError("Conflicting number or publication")
    return citation(url, actual, field(header, 'id="span-190-7"'), publisher, today)


def latest(page, today):
    page = verified_page(page, LATEST)
    heading = ">Latest Adjudications</span></h1>"
    if (heading not in page or 'aria-label="Current Page, Page 1"' not in page
            or 'data-page="2">Next</a>' not in page):
        raise ValueError("Unconfirmed initial list")
    cards = re.split(r'(?=<[a-zA-Z][\w:-]*\s[^>]*(?:\brepeater-div-wrap\b|data-id="div_block-29-580"))', page)[1:]
    withdrawn = CouncilMarkup(page).cards
    if not cards or len(withdrawn) != len(cards):
        raise ValueError("Changed listing format")
    rows, skipped = [], []
    for pos, card in enumerate(cards, 1):
        label = f"Unverified listing {pos}"
        try:
            head, end, _ = card.partition("</h3>")
            if withdrawn[pos - 1] or not end or HIDDEN.search(head) or "Adjudication <span" not in head:
                raise ValueError("Unconfirmed heading")
            url, = re.findall(r'<a [^>]*href="([^"]+)"[^>]*data-id="div_block-67-580"', head)
            if url.startswith(PREFIX) and re.fullmatch("[a-z0-9-]+", url.removeprefix(PREFIX)):
                label += " " + url
            row = citation(url, field(head, 'data-id="span-32-580"'), field(head, 'data-id="span-34-580"'),
                           field(head, 'data-id="span-43-580"'), today)
            rows.append(row)
        except ValueError:
            skipped.append(label)
    counts = Counter(r["url"] for r in rows)
    skipped.extend("Duplicate " + r["url"] for r in rows if counts[r["url"]] > 1)
    return [r for r in rows if counts[r["url"]] == 1], skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("query", help="latest or an adjudication number")
    parser.add_argument("--json", action="store_true")
    meta = provenance(LATEST, OWNER, licence=CREDIT)
    try:
        query = parser.parse_args(argv).query.strip()
        recent = plain(query) == "latest"
        if not recent and not re.fullmatch(r"[1-9][0-9]{0,6}", query):
            raise Invalid("Use latest or a positive adjudication number")
        today = datetime.now(ZoneInfo("Australia/Sydney")).date()
        missing = []
        if recent:
            rows, skipped = latest(fetch(LATEST), today)
        else:
            meta = provenance(INDEX, OWNER, licence=CREDIT)
            urls, missing, skipped = targets(query)
            if not urls and (missing or skipped):
                return error_envelope(6, "Incomplete Council index", dict(
                    meta, skipped=skipped + missing, skipped_count=len(skipped) + len(missing), partial=True))
            if not urls:
                raise Invalid("No matching URL. " + BY_NUMBER)
            rows = []
            failure = None
            for pos, url in enumerate(urls):
                try:
                    rows.append(document(fetch(url), url, query, today))
                except ValueError:
                    skipped.append("Unverified document " + url)
                except nzfetch.FetchError as exc:
                    failure = exc
                    if isinstance(exc, nzfetch.Blocked):
                        skipped.append("Blocked or rate limited " + url)
                        skipped.extend("Not requested after block " + u for u in urls[pos+1:])
                        break
                    skipped.append("Could not retrieve " + url)
            if not rows and failure:
                meta.update(skipped=skipped, skipped_count=len(skipped), total=len(skipped), returned=0, partial=True)
                raise failure
        if not rows and skipped:
            return error_envelope(6, "No confirmed adjudications", dict(meta, skipped=skipped, skipped_count=len(skipped)))
        meta = provenance(LATEST if recent else INDEX, OWNER, licence=CREDIT, latest_data=max((r["date"] for r in rows), default=None))
        meta.update(total=len(rows)+len(skipped), returned=len(rows), skipped=skipped, skipped_count=len(skipped),
                    partial=True, paging_complete=not recent and not missing, scope=BY_PAGE if recent else BY_NUMBER, note=NOTE)
        if missing:
            meta["note"] += " Coverage unknown. No document links in " + ", ".join(missing) + "."
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Australia/Sydney time zone", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), meta, retry_after=exc.retry_after)
    except (ValueError, ET.ParseError) as exc:
        return error_envelope(6, f"Cannot verify Council index ({exc})", meta)


def main(argv):
    doc = lookup(argv)
    m = doc["meta"]
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif "error" in doc:
        print(doc["error"]["message"], m["source_url"], *m.get("skipped", []), file=sys.stderr)
    else:
        print(CREDIT, m["source_url"], "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "entries. Partial coverage.", m["scope"], m["note"], *m["skipped"])
        for r in doc["results"]:
            print(*r.values(), sep=" | ")
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
