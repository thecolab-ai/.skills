#!/usr/bin/env python3
"""Find advertised Christchurch rentals on Braziers' public directory."""
import html
import unicodedata
import argparse
from datetime import datetime, timedelta, timezone
from html import unescape
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

INDEX = "https://braziers.co.nz/for-renters/properties-for-rent/"
SITEMAP = "https://braziers.co.nz/property-sitemap.xml"
SCOPE = ("Advertised $ amounts in New Zealand. Rent period and availability unknown. "
         "May include rooms. Modified dates refer to pages only.")
NEXT_LINK = re.compile(r"""\srel\s*=\s*(?:["'](?:[^"'<>]*\s)?next(?=["'\s])|next(?=[\s>]))""", re.I)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def unit_numbers(text):
    return re.sub(r"(?<=\d)\s*/\s*(?=\d)", " ", text)


def suburb_spelling(text):
    # A trailing "St." is a literal substring, not a prefix for "Street".
    return re.sub(r"\bst\.(?=\s)", "st", text)


def matches(row, term):
    reference = re.sub(r"^baz (?=\d+$)", "baz", term)
    address = plain(row["address"])
    if term in address or term in plain(row["title"]) or reference in plain(row["reference"]):
        return True
    term, address = unit_numbers(term), unit_numbers(address)
    return term in address or suburb_spelling(term) in suburb_spelling(address)


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    return " ".join(unescape(text).split())


def single(pattern, text, label):
    values = re.findall(pattern, text, re.S)
    if len(values) != 1:
        raise ValueError(f"missing or ambiguous {label}")
    return values[0]


def listing(card):
    if re.search(r'<(?:s|strike|del|template|script|style)\b|<[^>]*\bhidden\b|display\s*:\s*none|'
                 r'visibility\s*:\s*hidden|line-through', card, re.I):
        raise ValueError("hidden or withdrawn content")
    url, title = single(r'<h3>\s*<a href="([^"]+)">([^<]+)</a>\s*</h3>', card, "title")
    ref = re.fullmatch(r"https://braziers\.co\.nz/property/[a-z0-9-]+-(baz[0-9]+)/", url)
    if not ref or set(re.findall(r'href="([^"]+)"', card)) != {url}:
        raise ValueError("inconsistent property link")
    address = single(r'<div class="listing-address">([^<]+)</div>', card, "address")
    state = single(r'<span class="status">([^<]+)</span>', card, "rental status")
    price = clean(single(r'<p class="price">([^<]+)</p>', card, "price"))
    if not clean(title) or not clean(address) or clean(state) != "For Rent":
        raise ValueError("unverified title, address or rental status")
    if not re.fullmatch(r"\$(?:[1-9][0-9]*|[1-9][0-9]{0,2}(?:,[0-9]{3})+)(?:\.[0-9]{2})?", price):
        raise ValueError("unverified amount")
    row = dict(reference=ref[1].upper(), title=clean(title), address=clean(address),
               url=url, advertised=price, rent_period=None, bedrooms=None, bathrooms=None)
    parts = card.split('<div class="rh_prop_card__meta">')[1:]
    for key in ("bedrooms", "bathrooms"):
        values = []
        for part in parts:
            labels = re.findall(r'<span class="rh_meta_titles">([^<]+)</span>', part)
            if [clean(label).casefold() for label in labels] == [key]:
                values.append(re.findall(r'<span class="figure">\s*([0-9]{1,2})\s*</span>', part))
        if len(values) == 1 and len(values[0]) == 1:
            row[key] = int(values[0][0])
    return row


class CardVisibility(HTMLParser):
    """Track enclosing elements, including containers outside each article."""
    VOID = set("area base br col embed hr img input link meta param source track wbr".split())

    def __init__(self):
        super().__init__()
        self.stack = []
        self.hidden = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        style = (attrs.get("style") or "").lower()
        hidden = (tag in {"template", "del", "s", "strike", "noscript"} or "hidden" in attrs
                  or (attrs.get("aria-hidden") or "").lower() == "true"
                  or bool(re.search(r"display\s*:\s*none|visibility\s*:\s*hidden|line-through", style))
                  or bool(self.stack and self.stack[-1][1]))
        if tag == "article" and "rh_list_card" in (attrs.get("class") or "").split():
            self.hidden.append(hidden)
        if tag not in self.VOID:
            self.stack.append((tag, hidden))

    def handle_endtag(self, tag):
        for i in reversed(range(len(self.stack))):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                return


def directory(html):
    html = re.sub(r"<!--.*?-->|<script\b[^>]*>.*?</script>", "", html, flags=re.S | re.I)
    if f'<link rel="canonical" href="{INDEX}"' not in html or "</html>" not in html:
        raise ValueError("wrong or truncated directory")
    total, stats = single(r'<p class="rh_pagination__stats" data-page="1" data-max="1" '
                          r'data-total-properties="([0-9]+)"[^>]*>(.*?)</p>', html,
                          "single-page property count")
    cards = re.findall(r'<article\s+class="rh_list_card\b.*?</article>', html, re.S)
    visibility = CardVisibility()
    visibility.feed(html)
    visibility.close()
    if total == "0":
        if (cards or visibility.hidden or NEXT_LINK.search(html)
                or clean(re.sub("<[^>]+>", " ", stats)) != "0 to 0 out of 0 properties"
                or re.search(r"rh_list_card|/property/|unavailable|unable to load|failed to load|access denied", html, re.I)):
            raise ValueError("Conflicting empty rental directory")
        return [], []
    if (len(visibility.hidden) != len(cards) or str(len(cards)) != total or not cards
            or NEXT_LINK.search(html)
            or clean(re.sub("<[^>]+>", " ", stats)) != f"1 to {total} out of {total} properties"):
        raise ValueError("incomplete directory, changed count or extra page")
    ids = [set(x.upper() for x in re.findall(r"-(baz[0-9]+)/", card)) for card in cards]
    seen = set()
    duplicates = set()
    for refs in ids:
        duplicates.update(seen & refs)
        seen.update(refs)
    rows, skipped = [], []
    for i, (card, refs) in enumerate(zip(cards, ids), 1):
        try:
            if visibility.hidden[i-1]:
                raise ValueError("hidden or withdrawn listing")
            if refs & duplicates:
                raise ValueError("duplicate reference")
            rows.append(listing(card))
        except ValueError as exc:
            skipped.append(f"card {i} {' '.join(sorted(refs))} {exc}")
    if not rows:
        raise ValueError(f"no readable rentals. {skipped}")
    return rows, skipped


def add_dates(rows, xml, now):
    root = ET.fromstring(xml)
    if not root.tag.endswith("}urlset") or not root.findall("{*}url"):
        raise ValueError("unexpected property sitemap")
    dates = {}
    for link in root.findall("{*}url"):
        dates.setdefault(link.findtext("{*}loc"), []).append(link.findtext("{*}lastmod"))
    warnings = []
    for row in rows:
        ref = row["reference"]
        row["page_modified"] = None
        try:
            stamp, = dates.get(row["url"], [])
            dt = datetime.fromisoformat((stamp or "").replace("Z", "+00:00"))
            if not dt.tzinfo or dt > now:
                raise ValueError
            row["page_modified"] = dt.astimezone(timezone.utc).isoformat()
            if now - dt > timedelta(days=7):
                warnings.append(f"{ref} page modification over seven days old")
        except (ValueError, OverflowError):
            warnings.append(f"{ref} missing or invalid page modification date")
        for field in ("bedrooms", "bathrooms"):
            if row[field] is None:
                warnings.append(f"{ref} unknown {field}")
    return warnings


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"braziers.co.nz"}, timeout=20, max_bytes=3_000_000)
    if final.rstrip("/") != url.rstrip("/"):
        raise ValueError("Unexpected redirect away from the requested source")
    return body.decode("utf-8", "replace")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--search", help="Text in title, address or reference")
    parser.add_argument("--bedrooms", type=int, help="Exact bedroom count")
    parser.add_argument("--json", action="store_true")
    url = INDEX
    try:
        args = parser.parse_args(argv)
        term = plain(args.search)
        if args.search is not None and not term:
            raise Invalid("Provide nonblank search text")
        if args.bedrooms is not None and args.bedrooms < 0:
            raise Invalid("Provide a nonnegative bedroom count")
        rows, skipped = directory(fetch(INDEX))
        if not rows:
            meta = provenance(INDEX, "Braziers", latest_data=None)
            meta.update(scope="No rentals listed. Availability unknown. " + SCOPE, date_source=None,
                        total=0, returned=0, paging_complete=True, partial=False, warnings=[],
                        skipped_count=0, skipped=[])
            return result_envelope([], meta)
        url = SITEMAP
        warnings = add_dates(rows, fetch(SITEMAP), datetime.now(timezone.utc))
        url = INDEX
        hits = [r for r in rows if matches(r, term)
                and (args.bedrooms is None or r["bedrooms"] == args.bedrooms)]
        if not hits:
            if skipped or (args.bedrooms is not None and any(r["bedrooms"] is None for r in rows)):
                raise ValueError(f"No verified match in partial directory. {skipped + warnings}")
            raise Invalid("No matching Braziers listing")
        latest = max((r["page_modified"] for r in hits if r["page_modified"]), default=None)
        meta = provenance(INDEX, "Braziers", latest_data=latest)
        meta.update(scope=SCOPE, date_source=SITEMAP, total=len(rows)+len(skipped), returned=len(hits),
                    paging_complete=True, partial=bool(warnings or skipped), warnings=warnings,
                    skipped_count=len(skipped), skipped=skipped)
        return result_envelope(hits, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc),
                              provenance(url, "Braziers"), retry_after=exc.retry_after)
    except (ValueError, ET.ParseError) as exc:
        code, message = 6, f"Could not verify listings. {exc}"
    return error_envelope(code, message, provenance(url, "Braziers"))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], m["source_url"], m["retrieved_at"], file=sys.stderr)
    else:
        print("Braziers", INDEX, "retrieved", m["retrieved_at"])
        if m["date_source"]:
            print("Dates from", m["date_source"])
        print(m["returned"], "of", m["total"], "listings, paging complete.", m["scope"])
        if m["partial"]:
            print("Partial.", *m["skipped"], *m["warnings"])
        for r in data["results"]:
            print(r["reference"], r["title"], r["address"], r["advertised"])
            for key in ("bedrooms", "bathrooms", "page_modified"):
                print(key, r[key] if r[key] is not None else "unknown", end="  ")
            print(r["url"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
