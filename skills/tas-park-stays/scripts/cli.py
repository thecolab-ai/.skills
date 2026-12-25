#!/usr/bin/env python3
"""Read accommodation and camping information from Tasmania Parks and Wildlife Service."""
import argparse
import html
import unicodedata
from collections import Counter
from datetime import datetime
from html import unescape
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "parks.tas.gov.au"
ROOT = "https://" + HOST
INDEX = ROOT + "/where-to-stay"
OWNER = "Tasmania Parks and Wildlife Service"
CREDIT = "© State of Tasmania. Non-commercial use with attribution."
NOTE = ("Page modification times in Australia/Hobart (assumed). AUD. Panel wording only. "
        "No confirmation of current fees, availability, access, closures or all conditions. "
        "Unlisted details are unknown.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(text):
    return " ".join(text.replace("\u200b", "").split())


def visible_text(text):
    return clean(unescape(re.sub("<[^>]+>", " ", text)))



def verify(page, title, *, listing=False):
    heading, = re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)
    if (plain(visible_text(heading)) != plain(title) or "</html>" not in page or (not listing and "\ufffd" in page)
            or empty_page.next_page(page) or re.search(r'class="pagination|>\s*Load more', page, re.I)):
        raise ValueError("Wrong, incomplete or paged listing")
    date, = re.findall(r"Last modified (\d+/\d+/\d{4} \d+:\d\d [AP]M)", page)
    modified = datetime.strptime(date, "%d/%m/%Y %I:%M %p")
    zone = ZoneInfo("Australia/Hobart")
    if modified.date() > datetime.now(zone).date():
        raise ValueError("Future page modification date")
    return modified.replace(tzinfo=zone).isoformat()


def directory(page):
    modified = verify(page, "Where to stay", listing=True)
    blocks = page.split('<div class="listing__single focus-watch-filter">')[1:]
    if not blocks or len(blocks) != page.count('class="listing__single__text"'):
        raise ValueError("Changed directory layout")
    candidates, skipped = {}, []
    for pos, block in enumerate(blocks, 1):
        try:
            (park, title, path), = re.findall(
                r'<p class="pws-pretitle">(.*?)</p><h3>(.*?)</h3>.*?<a href="(/Pages/[^"]+\.aspx)"\s*>'
                r'<span>Read more</span>', block, re.S)
            if "\ufffd" in visible_text(title) + visible_text(park) + unescape(path):
                raise ValueError("Unreadable directory label or link")
            if not visible_text(title) or not re.fullmatch(r"/Pages/[\w'(),%-]+\.aspx", unescape(path)):
                raise ValueError("Missing title or changed page link")
            candidates[pos] = dict(name=visible_text(title), park=visible_text(park) or None, url=ROOT + unescape(path))
        except ValueError as exc:
            titles = re.findall("<h3>(.*?)</h3>", block, re.S)
            skipped.append(dict(card=pos, name=visible_text(titles[0]) if titles else None, reason=str(exc)))
    counts = Counter(row["url"].casefold() for row in candidates.values())
    rows = []
    for pos, row in candidates.items():
        if counts[row["url"].casefold()] > 1:
            skipped.append(dict(card=pos, name=row["name"], reason="Repeated stay link"))
        else:
            rows.append(row)
    skipped.sort(key=lambda item: item["card"])
    if not rows:
        raise ValueError("No verifiable listings")
    return rows, skipped, modified


class Panel(HTMLParser):
    """Preserve track-info paragraphs and fee rows, including nested divs."""

    def __init__(self):
        super().__init__()
        self.depth = 0
        self.chunks = []
        self.labels = []
        self.cell_start = self.cells = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        style = (attrs.get("style") or "").lower()
        classes = (attrs.get("class") or "").lower()
        if (tag in {"s", "del", "strike"} or "hidden" in attrs
                or re.search(r"line-through|display\s*:\s*none|visibility\s*:\s*(hidden|collapse)|opacity\s*:\s*0(?:\.0+)?\s*(?:!|;|$)", style)
                or re.search(r"\b(hidden|d-none|strike(?:-?through)?|line-through)\b", classes)):
            raise ValueError("Hidden or withdrawn stay information")
        if tag == "div":
            if attrs.get("class") == "track-info":
                if self.depth:
                    raise ValueError("Nested information sections")
                self.depth = 1
            elif self.depth:
                self.depth += 1
        if self.depth and tag in ("p", "br", "li", "tr", "div", "span"):
            self.chunks.append("\n")
        if self.depth and tag == "tr":
            self.cells = []
        if self.depth and tag in ("td", "th"):
            self.cell_start = len(self.chunks)

    def handle_endtag(self, tag):
        if not self.depth:
            return
        if tag in ("th", "td"):
            if self.cell_start is None or self.cells is None:
                raise ValueError("Malformed fee table")
            self.cells.append(clean("".join(self.chunks[self.cell_start:])))
            del self.chunks[self.cell_start:]
            self.cell_start = None
        if tag == "tr":
            if not self.cells or self.cell_start is not None:
                raise ValueError("Incomplete fee row")
            if any(self.cells):
                self.chunks.append(" | ".join(cell or "[blank]" for cell in self.cells) + "\n")
            self.cells = None
        if tag == "div":
            self.depth -= 1
            if not self.depth:
                if self.cells is not None:
                    raise ValueError("Incomplete fee table")
                lines = [clean(line) for line in "".join(self.chunks).splitlines()]
                self.labels.append([line for line in lines if line and line.lower() != "book now"])
                self.chunks = []

    def handle_data(self, data):
        if self.depth:
            self.chunks.append(data)


def details(page, name):
    modified = verify(page, name)
    block, = re.findall(r'<div class="pws--walk-info-box">(.*?)<h2 class="off-left">About</h2>', page, re.S)
    parser = Panel()
    parser.feed(block)
    parser.close()
    if parser.depth or len(parser.labels) != block.count('class="track-info"') or not parser.labels:
        raise ValueError("Incomplete stay information")
    info = dict(fees=None, bookings=None, site_types=[], pass_note=None, modified=modified)
    for lines in parser.labels:
        if not lines:
            raise ValueError("Empty stay information")
        text = "\n".join(lines)
        label, _, rest = text.partition(":")
        if label.lower() in ("fees", "bookings"):
            key = label.lower()
            if info[key] or not rest.strip():
                raise ValueError("Missing or repeated stay conditions")
            info[key] = rest.strip()
        elif "parks pass" in text.lower():
            info["pass_note"] = text
        elif all(line in {"Hut", "Tent", "Caravan/Campervan", "Cabin"} for line in lines):
            info["site_types"].extend(lines)
        elif re.search(r"^fees?\b|^book|\$|^tent\b|^caravan|^campervan|^hut\b", text, re.I):
            raise ValueError("Unrecognised fee, booking or accommodation label")
    if not info["fees"] and not info["bookings"] and not info["site_types"]:
        raise ValueError("No recognised stay information")
    return info


OPTIONS = dict(allowed_hosts={HOST}, timeout=25, max_bytes=1500000)


def fetch_stay(url):
    """The directory's /Pages/ links redirect, so check the address reached is the page's own."""
    body, _, final = nzfetch.fetch_bytes(url, **OPTIONS)
    page = body.decode("utf-8", "replace")
    canonical, = re.findall(r'<link rel="canonical" href="([^"]+)"', page)
    if final != url and final != unescape(canonical).replace(HOST + ":443/", HOST + "/"):
        raise ValueError("The stay link led to a different page")
    return page


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("query", nargs="?", help="part of a park or accommodation name")
    parser.add_argument("--details", action="store_true", help="read one matching information panel")
    parser.add_argument("--json", action="store_true")
    url = INDEX
    try:
        args = parser.parse_args(argv)
        term = plain(args.query or "")
        if args.query is not None and not term:
            raise Invalid("Enter nonblank search text")
        rows, skipped, modified = directory(nzfetch.fetch_text(INDEX, **OPTIONS, same_page=True))
        selected = [r for r in rows if term in plain(r["name"]) or term in plain(r["park"] or "")]
        if not selected:
            if skipped:
                raise ValueError(f"No verified match. {len(skipped)} unreadable directory entries")
            raise Invalid("No matching park or stay")
        if args.details:
            exact = [r for r in selected if plain(r["name"]) == term]
            if len(exact) == 1:
                selected = exact
            if len(selected) != 1:
                raise Invalid("Specify one stay name. Matches include " + ", ".join(r["name"] for r in selected[:6]))
            url = selected[0]["url"]
            selected[0].update(details(fetch_stay(url), selected[0]["name"]))
        meta = provenance(url, OWNER, licence=CREDIT, latest_data=selected[0].get("modified", modified))
        meta.update(directory_url=INDEX, directory_modified=modified, total=len(rows) + len(skipped),
                    returned=len(selected), paging_complete=True, partial=bool(skipped), skipped=skipped,
                    skipped_count=len(skipped), note=NOTE)
        return result_envelope(selected, meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Install system timezone data (tzdata) for Australia/Hobart", provenance(url, OWNER))
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"Park accommodation unavailable. {exc}", provenance(url, OWNER),
                              retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify park accommodation. {exc}", provenance(url, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], m["source_url"], m["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, CREDIT, INDEX, "modified", m["directory_modified"], "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "listings.", NOTE)
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], m["skipped"])
        for row in data["results"]:
            print(row["name"], row["park"] or "Park unknown", row["url"], sep=" | ")
            if "modified" in row:
                print("Modified", row["modified"], "|", ", ".join(row["site_types"]) or "Site types unknown")
                print("Pass note:", row["pass_note"] or "Unknown")
                print("Fees:", row["fees"] or "Unknown")
                print("Bookings:", row["bookings"] or "Unknown")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
