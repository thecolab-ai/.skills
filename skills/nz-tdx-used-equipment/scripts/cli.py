#!/usr/bin/env python3
"""Look up equipment hours and advertised prices on the TDX NZ used list."""
import argparse
from collections import Counter
from html import unescape
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "www.tdxltd.co.nz"
BASE = "https://" + HOST
URL = BASE + "/used"
OWNER = "TDX Ltd"
NOTICE = ("Undated dealer catalogue. Availability, condition and refresh time unknown. "
          "Quote NZ dollars with the GST label. Repeated links and references are unverified.")


import html, re, unicodedata


def read_source(url):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={HOST}, timeout=15, max_bytes=2000000, expect_json=False)
    requested, landed = urlsplit(url), urlsplit(final)
    if (landed.scheme != "https" or landed.netloc.lower() not in (requested.netloc, requested.netloc + ":443")
            or landed.path not in (requested.path, requested.path + "/")
            or landed.query):
        raise ValueError("Unexpected destination or changed request parameters")
    return body.decode("utf-8", "replace")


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


def groups(page):
    if (not page.endswith("</html>") or "<h1>Used Equipment</h1>" not in page
            or re.search(r'pagination|load more|rel=["\x27]next|[?&]page=', page, re.I)):
        raise ValueError("unrecognised, paged or truncated catalogue")
    toc = re.findall(r'<a href="' + re.escape(URL) + r'#(cat_\w+)">([^<]+) \(([0-9]+)\)</a>', page)
    sections = re.findall(r'<article class="grid productTeasers" id="(cat_\w+)">(.*?)</article>', page)
    if (not toc or len(toc) != len(sections) or len(toc) != page.count(URL + "#cat_")
            or len(set(k for k, _, _ in toc)) != len(toc)):
        raise ValueError("category inventory changed")
    result, empty = [], set()
    for (key, name, count), (anchor, section) in zip(toc, sections):
        if (key != anchor or f"<h2>{name}</h2>" not in section or "\ufffd" in unescape(name)
                or section.count('<div class="item"') != int(count)):
            raise ValueError("category or item count mismatch")
        cards = re.split(r'<div class="item" ?', section)[1:]
        if len(cards) != int(count):
            raise ValueError("incomplete equipment category")
        if not cards:
            content = re.sub(r'</?(?:header|div|section)(?: class="scontain")?>', '', section)
            content = content.replace('<h3>USED</h3> <span>&nbsp;&nbsp;//&nbsp;&nbsp;</span>', '', 1)
            if content.strip() != f"<h2>{name}</h2>":
                raise ValueError("unexpected content in zero-count category")
            empty.add(unescape(name))
        result.extend((unescape(name), c) for c in cards)
    if page.count('id="UsedEquipment_') != sum(card.count('id="UsedEquipment_') for _, card in result):
        raise ValueError("incomplete or empty list")
    # A name such as Other can occur under multiple category IDs.
    populated = {plain(name) for name, _ in result}
    return result, {name for name in empty if plain(name) not in populated}


def fields(card):
    raw, = re.findall(r'<div class="summarySpecs"> <p>(.*?)</p>', card)
    specs = unescape(re.sub(r'<i [^>]+></i>', '', raw))
    parts = [" ".join(x.split()) for x in re.split(r"<br\s*/?>", specs)]
    hours = None
    if len(parts) == 2:
        value = re.fullmatch(r"([0-9]+(?:\.[0-9]+)?) hrs", parts[0])
        if not value:
            raise ValueError("unverified hours")
        hours = value[1]
    if len(parts) not in (1, 2) or not re.fullmatch(
            r"\$[1-9][0-9]{0,2}(?:,[0-9]{3})*(?:\.[0-9]{2})? NZD (?:ex|incl)-GST", parts[-1]):
        raise ValueError("unverified price or GST")
    return hours, parts[-1]


def parse(page):
    records = []
    urls = Counter()
    page = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.S | re.I)
    cards, empty = groups(" ".join(page.split()))
    for pos, (category, card) in enumerate(cards, 1):
        ids = re.findall(r'^id="UsedEquipment_([0-9]+)">', card)
        links = re.findall(r'<a href="/used/([0-9]+)">', card)
        # A broken item ID must not hide a second copy of a listing link.
        urls.update(BASE + "/used/" + n for n in re.findall(r"""<a\b[^>]*\shref=["']/used/([0-9]+)["']""", card))
        titles = re.findall(r'<h3\b[^>]*>(.*?)</h3>', card)
        headings = [" ".join(unescape(re.sub(r"<[^>]*>", "", t)).split()) for t in titles]
        title = headings[0] if len(headings) == 1 else ""
        # A readable duplicate still matters if its other fields are damaged.
        labels = headings + [unescape(t) for t in re.findall(r'<img [^>]*alt="([^"]+)"', card)]
        codes = {m[1] + m[2] for label in labels
                 if (m := re.search(r"\b([A-Z]+)[\s\-\u2010-\u2015\u2212]*([0-9]+)\W*$", label.upper()))}
        ref = next(iter(codes)) if len(codes) == 1 else None
        link = BASE + "/used/" + links[0] if ids == links and len(links) == 1 else None
        records.append((dict(position=pos, category=category, reference=ref, listing_url=link), title, card, codes))
    refs = Counter(code for _, _, _, codes in records for code in codes)
    rows, skipped = [], []
    for row, title, card, _ in records:
        try:
            if (not row["reference"] or not row["listing_url"] or row["reference"] not in title.upper()
                    or card.count('id="UsedEquipment_') != 1
                    or "\ufffd" in unescape(card)):
                raise ValueError("unverified title, reference or link")
            if refs[row["reference"]] > 1 or urls[row["listing_url"]] > 1:
                raise ValueError("repeated reference or link, price unknown")
            if (not re.search(r'<div class="commonInfo"> <h3>[^<]+</h3>', card)
                    or re.search(r'<(?:s|strike|del)\b|<[^>]+(?:\shidden\b|line-through|display:\s*none)', card, re.I)):
                raise ValueError("possibly withdrawn or reformatted listing, price unknown")
            hours, price = fields(card)
            year = re.match(r"Used ((?:19|20)\d{2})\b", title, re.I)
            rows.append(dict(row, title=title, year=year[1] if year else None, hours=hours, price_display=price))
        except ValueError as exc:
            skipped.append(dict(row, title=title if title and "�" not in title else None, reason=str(exc)))
    return rows, skipped, empty


def matches(query, title):
    title = plain(title)
    if query in title:
        return True
    # Model and reference codes can be printed with or without separators.
    if not re.search(r"\d", query) or not re.search("[a-z]", query):
        return False
    compact = query.replace(" ", "")
    if compact in title:
        return True
    # Start at a word boundary when joining title words. Otherwise the
    # last letter of "Used" and the year would form a model like D2020.
    joined = title.replace(" ", "")
    offset = 0
    for word in title.split():
        if joined.startswith(compact, offset):
            return True
        offset += len(word)
    return False


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--query", help="part of title or reference")
    parser.add_argument("--category", help="exact category, e.g. Excavators")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        query = plain((args.query or ""))
        category = plain((args.category or ""))
        if (args.query is not None and not query) or (args.category is not None and not category):
            raise Invalid("Enter nonblank filters")
        rows, skipped, empty = parse(read_source(URL))
        categories = sorted({r["category"] for r in rows + skipped} | empty)
        if category and category not in {plain(c) for c in categories}:
            raise Invalid("Choose a category from " + ", ".join(categories))
        selected = [r for r in rows if (not category or category == plain(r["category"]))
                    and matches(query, r["title"])]
        meta = provenance(URL, OWNER)
        meta.update(total=len(rows) + len(skipped), returned=len(selected), verified=len(rows), paging_complete=True,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped, notice=NOTICE)
        if empty:
            meta["notice"] += " No equipment listed in " + ", ".join(sorted(empty)) + "."
        if not selected and (rows or skipped) and category not in map(plain, empty):
            if not rows or any((not category or category == plain(s["category"]))
                               and (not s["title"] or matches(query, s["title"])) for s in skipped):
                return error_envelope(6, "No verified match in partial catalogue", meta)
            return error_envelope(2, "No matching equipment", meta)
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        if isinstance(exc, nzfetch.UnexpectedReply):
            code = 6
        return error_envelope(code, str(exc), provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify equipment: {exc}", provenance(URL, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    else:
        print(OWNER, URL, "retrieved", m["retrieved_at"])
        if m.get("partial"):
            print("Partial catalogue. Skipped", m["skipped_count"], m["skipped"])
        if "error" in data:
            print(data["error"]["message"], file=sys.stderr)
        else:
            print(m["returned"], "matches from", m["verified"], "verified listings of", m["total"])
            print(m["notice"])
            for row in data["results"]:
                print(row["category"], row["title"], (row["hours"] or "unknown") + " hrs",
                      row["price_display"], row["listing_url"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
