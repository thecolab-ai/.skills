#!/usr/bin/env python3
"""Read the Specials & Seasonal Picks grid from Oderings New Zealand."""
import unicodedata
import argparse
from collections import Counter
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import provenance, result_envelope, error_envelope

HOST = "www.oderings.co.nz"
BASE = "https://" + HOST
URL = BASE + "/specials-seasonal-picks/specials-products-__I.710724"
NOTE = ("NZD per item including GST unless stated otherwise. Seasonal picks need not be discounted. "
        "No specific start or end dates or store stock confirmed. One grid only, catalogue total unknown.")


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


class Card(HTMLParser):
    """Distinguish the NZ price from the often hidden comparison amount."""

    def __init__(self):
        super().__init__()
        self.stack = []
        self.row = {}

    def handle_starttag(self, tag, attrs):
        if tag in ("img", "br", "hr", "input", "source", "wbr"):
            return
        attrs = dict(attrs)
        classes = (attrs.get("class") or "").split()
        active, capture = self.stack[-1][1:] if self.stack else (True, None)
        style = re.sub(r"\s+", "", attrs.get("style") or "").lower()
        if (tag in ("del", "s", "strike", "script", "template", "style", "noscript")
                or "hidden" in attrs or "hidden" in classes or attrs.get("aria-hidden") == "true"
                or any(x in style for x in ("display:none", "visibility:hidden", "line-through"))):
            active = False
        if tag == "li":
            if self.row:
                raise ValueError("Nested specials card")
            self.row = dict(item=attrs.get("id") or "", links=[])
        if self.row and active and self.stack:
            row = self.row
            if tag == "a" and "OSPTL" in classes:
                row["links"].append(attrs.get("href") or "")
            for key in ("OSPTL", "OSPTPPP", "OSPTPS", "OSPTPP"):
                if key in classes:
                    if key == "OSPTPP":
                        row["sale"] = "OSPTPPS" in classes
                    capture = []
                    row.setdefault(key, []).append(capture)
        self.stack.append((tag, active, capture))

    def handle_data(self, data):
        if self.stack and self.stack[-1][1] and self.stack[-1][2] is not None:
            self.stack[-1][2].append(data)

    def handle_endtag(self, tag):
        if not self.stack or self.stack.pop()[0] != tag:
            raise ValueError("Changed specials grid structure")


def listing(row):
    def value(key):
        chunks, = row.get(key, [])
        result = " ".join(" ".join(chunks).split())
        if not result or "\ufffd" in result:
            raise ValueError
        return result

    item = row["item"]
    path, = row["links"]
    if (not re.fullmatch(r"[0-9]+", item) or not re.fullmatch(
            r"/specials-seasonal-picks/[a-zA-Z0-9-]+__I\." + item + r"__C\.\d+__N\.710724", path)):
        raise ValueError
    current = re.fullmatch(r"NZ\s*\$\s*([0-9]+\.[0-9]{2})", value("OSPTPP"))
    if value("OSPTPPP") != "Price per item" or not current:
        raise ValueError
    if row["sale"] != ("OSPTPS" in row):
        raise ValueError
    previous = None
    if "OSPTPS" in row:
        before = re.fullmatch(r"\$\s*([0-9]+\.[0-9]{2}) now", value("OSPTPS"))
        if not before:
            raise ValueError
        previous = before[1]
    return dict(name=value("OSPTL"), item_number=item, price_nzd=current[1],
                previous_nzd=previous, url=BASE + path)


def parse(page):
    if "</html>" not in page or re.search(r"""\brel\s*=\s*['"]?next\b""", page, re.I) or "<h1>Specials & Seasonal Picks</h1>" not in page:
        raise ValueError("Unexpected or incomplete specials page")
    info, = re.findall(r'<div class=MainHTMLBody>(.*?)</div></div><div id=OSCategoryFilter>', page, re.S)
    notes = " ".join(html.unescape(re.sub("<[^>]+>", " ", info)).split())
    if not notes or "\ufffd" in notes:
        raise ValueError("Unverified offer conditions")
    content, = re.findall(r'<ul class="OSCategoryTeasers OSPDUL">(.*?)</ul>', page, re.S)
    # Isolate cards before parsing so broken markup cannot leak into a neighbour.
    prefix, *cards = re.split(r"(?=<li\b)", content, flags=re.I)
    if prefix.strip():
        raise ValueError("Unexpected specials grid content")
    parsed = []
    for fragment in cards:
        card = Card()
        try:
            card.feed(fragment)
            card.close()
            if card.stack or not card.row:
                raise ValueError
            parsed.append(card.row)
        except (ValueError, AssertionError):
            parsed.append({"item": card.row.get("item", ""), "links": []})
    counts = Counter(row["item"] for row in parsed)
    rows, skipped = [], []
    for pos, row in enumerate(parsed, 1):
        try:
            if counts[row["item"]] != 1:
                raise ValueError
            rows.append(listing(row))
        except ValueError:
            skipped.append(dict(position=pos, item_number=row["item"] or None))
    if not rows:
        raise ValueError("No verifiable listings")
    return rows, notes, skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("name", nargs="?", help="part of a product name")
    parser.add_argument("--json", action="store_true")

    def meta():
        return provenance(URL, "Oderings")

    try:
        args = parser.parse_args(argv)
        term = plain(args.name)
        if args.name is not None and not term:
            raise Invalid("Supply a name or omit it for the grid")
        raw, _, final = nzfetch.fetch_bytes(URL, allowed_hosts=[HOST], timeout=15, max_bytes=1500000)
        if final.partition("#")[0].removesuffix("/") != URL.removesuffix("/"):
            raise ValueError("Unexpected specials redirect")
        page = raw.decode("utf-8", "replace")
        rows, notes, skipped = parse(page)
        matches = [r for r in rows if term in plain(r["name"])]
        if not matches:
            if skipped:
                raise ValueError("No verified match in incomplete listings")
            raise Invalid("No matching name on this specials grid")
        return result_envelope(matches, dict(meta(), grid_count=len(rows)+len(skipped), total=None,
                               returned=len(matches), paging_complete=False, partial=True,
                               skipped_count=len(skipped), skipped=skipped, conditions=notes, note=NOTE))
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta(),
                              retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Could not verify Oderings grid ({exc})", meta())


def main(argv):
    doc = lookup(argv)
    m = doc["meta"]
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif "error" in doc:
        print(doc["error"]["message"], file=sys.stderr)
    else:
        print(m["returned"], "of", m["grid_count"], "cards. Partial.", m["note"])
        print(m["conditions"])
        for entry in m["skipped"]:
            print("Skipped card", entry["position"], "item", entry["item_number"] or "unknown")
        for r in doc["results"]:
            print(r["name"], "NZD", r["price_nzd"], "previous", r["previous_nzd"] or "unknown", r["url"])
        print(URL, "retrieved", m["retrieved_at"])
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
