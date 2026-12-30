#!/usr/bin/env python3
"""Search the Enterprise Motor Group NZ index or read a vehicle by stock number."""
import html
import unicodedata
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
from html import unescape
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
from urllib.parse import unquote_plus
from xml.etree import ElementTree as ET

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "www.enterprisecars.co.nz"
OWNER = "Enterprise Motor Group"
BASE = "https://" + HOST
ROOT = BASE + "/sitemap.xml"
LIST = BASE + "/listings_sitemap_1.xml"
# XML namespace only. No requests to the sitemap standards body.
SITEMAP_SCHEMA = "www.sitemaps.org/schemas/sitemap/0.9"
NOTICE = ("Sitemap entries can lag dealer listings. Index terms come from URL paths and modification dates "
          "refer to pages. Availability and price date unknown. +ORC means on-road costs extra. "
          "Missing cost labels and zero price placeholders are unknown.")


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


def fetch(url):
    data, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=3000000)
    # Vehicle links in the sitemap redirect to /used-cars/ but retain
    # /usedcar/ in the canonical URL and structured offer checked by detail().
    alias = url.replace(BASE + "/usedcar/", BASE + "/used-cars/", 1)
    if final.removesuffix("/") not in (url.removesuffix("/"), alias):
        raise ValueError("Redirect changed the requested page")
    return data.decode("utf-8-sig")


def xml(body, kind, child):
    if "<!DOCTYPE" in body or "<!ENTITY" in body:
        raise ValueError("unexpected XML declaration")
    root = ET.fromstring(body)
    namespace, _, local = root.tag.partition("}")
    if namespace.removeprefix("{").split("://") != ["http", SITEMAP_SCHEMA]:
        raise ValueError("unexpected sitemap namespace")
    if local != kind or not len(root) or any(row.tag != namespace + "}" + child for row in root):
        raise ValueError("missing or changed sitemap")
    return root


def field(node, name):
    item, = node.findall(node.tag.partition("}")[0] + "}" + name)
    if not item.text or "\ufffd" in item.text:
        raise ValueError(f"unreadable {name}")
    return item.text.strip()


def modified(node, now):
    stamp = field(node, "lastmod")
    dt = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    if dt.tzinfo is None or dt > now + timedelta(minutes=10):
        raise ValueError("unverified or future sitemap timestamp")
    return stamp


def check_index(body, now):
    root = xml(body, "sitemapindex", "sitemap")
    maps = [row for row in root if "listings_sitemap" in field(row, "loc")]
    if len(maps) != 1 or field(maps[0], "loc") != LIST:
        raise ValueError("listing sitemap missing, changed or split")
    return modified(maps[0], now)


def catalogue(body, now):
    root = xml(body, "urlset", "url")
    records, skipped = [], []
    for pos, entry in enumerate(root, 1):
        stock = None
        try:
            url = field(entry, "loc")
            match = re.fullmatch(re.escape(BASE) + r"/usedcar/([a-z-]+)/([a-zA-Z0-9._+%/-]+)/([a-z]{2}[0-9]+)\.html", url)
            if not match:
                suffix = re.search(r"/([a-zA-Z]{2}[0-9]+)\.html$", url)
                stock = suffix[1].upper() if suffix else None
                raise ValueError("unrecognised vehicle path")
            branch, path, stock = match.groups()
            stock = stock.upper()
            terms = unquote_plus(path, errors="strict").split("/")
            if any(not t.strip() or t in (".", "..") or not t.isprintable() for t in terms):
                raise ValueError("unreadable index terms")
            row = dict(stock=stock, branch=branch, index_terms=" ".join(terms).strip(),
                       listing_url=url, page_modified=modified(entry, now))
            records.append((pos, row))
        except ValueError as exc:
            skipped.append(dict(position=pos, stock=stock, reason=str(exc)))
    counts = Counter(row["stock"] for _, row in records)
    rows = []
    for pos, row in records:
        if counts[row["stock"]] > 1:
            skipped.append(dict(position=pos, stock=row["stock"], reason="duplicate stock number"))
        else:
            rows.append(row)
    if not rows and skipped:
        raise ValueError("no verified vehicle links")
    return rows, skipped


def index_model(row):
    # Some URLs omit the model. Only use the make/model/year path shape.
    parts = row["listing_url"][len(BASE + "/usedcar/"):].split("/")
    if len(parts) < 5 or not re.fullmatch(r"[0-9]{4}", parts[3]):
        return "", ""
    return plain(unquote_plus(parts[1])), plain(unquote_plus(parts[2]))


def search_terms(query, rows):
    """Keep model codes together so that CX and a 5 in the trim cannot match CX-5."""
    models = {index_model(row) for row in rows}
    numeric_makes = {make for make, name in models if name.isdigit()}
    codes = {name.replace(" ", "") for _, name in models
             if " " in name or re.fullmatch(r"[a-z]+[0-9]+[a-z]*", name)}
    prefixes = {m[1] for code in codes if (m := re.fullmatch(r"([a-z]+)[0-9]+[a-z]*", code))}
    terms = []
    model = None
    for word in plain(query).split():
        previous = terms[-1] if terms else ""
        if model is None and previous and (previous + word in codes or
                (previous in prefixes and re.fullmatch(r"[0-9]{1,3}[a-z]?", word))):
            model = terms.pop() + word
        elif model is None and (word in codes or (word.isdigit() and previous in numeric_makes
                                                 and (len(word) < 4 or (previous, word) in models))):
            model = word
        else:
            terms.append(word)
    return terms, model


class Description(HTMLParser):
    """Only trust plain, complete cost lines inside the primary dealer description."""

    def __init__(self):
        super().__init__()
        self.panels = 0
        self.stack = []
        self.text = []
        self.uncertain = False
        self.bodies = 0

    def handle_starttag(self, tag, attrs):
        if ("id", "collapse-desc") in attrs:
            self.panels += 1
            if tag != "div" or any(k not in {"id", "class", "role"} for k, _ in attrs):
                self.uncertain = True
            if dict(attrs).get("class") != "accordion-collapse collapse":
                self.uncertain = True
        elif not self.stack:
            return
        elif len(self.stack) == 1:
            self.bodies += 1
            if tag != "div" or attrs not in ([("class", "panel-body")], [("class", "panel-body p-3")]):
                self.uncertain = True
        elif attrs or tag not in {"br", "p", "div", "strong"}:
            self.uncertain = True
        if tag in {"br", "p", "div"}:
            self.text.append("\n")
        if tag != "br":
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if self.stack and tag != "br":
            if self.stack.pop() != tag:
                self.uncertain = True
            if tag in {"div", "p"}:
                self.text.append("\n")

    def handle_data(self, data):
        if self.stack:
            if len(self.stack) < 2 and data.strip():
                self.uncertain = True
            self.text.append(data)


def cost_notes(html):
    panel = Description()
    panel.feed(html)
    panel.close()
    unknown = ["Description on-road costs unknown. Check listing for terms."]
    if panel.uncertain or panel.panels != 1 or panel.bodies != 1 or panel.stack:
        return unknown
    lines = [" ".join(line.split()) for line in "".join(panel.text).splitlines()
             if re.search(r"\bon[ -]?road costs?\b|\bORCs?\b", line, re.I)]
    if not lines:
        return []
    if len(lines) == 1 and re.fullmatch(
            r"(?:\$[1-9][0-9]* on[ -]?road costs? apply|ORC \$[1-9][0-9]*)\.?", lines[0], re.I):
        return lines
    return unknown


def specifications(page):
    """Read labelled values from the dealer's desktop and mobile specification tables."""
    fields = {"Type": "body_type", "Fuel": "fuel", "Transmission": "transmission",
              "Colour": "colour", "Seats": "seats"}
    values = {key: set() for key in fields.values()}
    page = re.sub(r"<!--.*?-->|<(script|style|template|noscript)\b.*?</\1>", "", page, flags=re.I)
    for table in re.findall(r'<table class="[^"]*\btable-specs\b[^"]*">(.*?)</table>', page):
        for label, cell in re.findall(r'<tr>\s*<td><strong>([^<]+)</strong></td>\s*<td>(.*?)</td>\s*</tr>', table):
            if label not in fields:
                continue
            match = re.fullmatch(r'(?:<a href="[^"]+">([^<]+)</a>|([^<]+))', cell)
            # An unreadable copy cannot corroborate a different table's value.
            value = unescape(match[1] or match[2]).strip() if match else ""
            values[fields[label]].add(value if value and "\ufffd" not in value else None)
    result = {key: next(iter(items)) if len(items) == 1 else None for key, items in values.items()}
    seats = result["seats"]
    result["seats"] = int(seats) if seats and re.fullmatch("[1-9][0-9]?", seats) else None
    return result


def detail(page, row):
    html = " ".join(page.split())
    canonical, = re.findall(r'<link rel="canonical" href="([^"]+)">', html)
    primary, title = html.split("<h1 ")
    stocks = set(re.findall(r'<td id="stocknumber">([^<]+)</td>', title))
    name, = re.findall(r'^[^>]*>([^<]+)</h1>', title)
    if (canonical != row["listing_url"] or stocks != {row["stock"]} or not name.strip()
            or not html.endswith("</html>") or "\ufffd" in unescape(name)):
        raise ValueError("unexpected or incomplete stock page")
    (amount, display, orc), = re.findall(
        r'<span class="listing-price" data-vehicleprice="([0-9]+)"> (\$[0-9,]+) '
        r'(?:<small class="orcincluded">(\+ORC)</small> )?</span>', primary)
    if display != f"${int(amount):,}":
        raise ValueError("conflicting display price")
    products = []
    for script in re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S):
        doc = json.loads(script)
        if isinstance(doc, dict) and doc.get("@type") == "Product":
            products.append(doc)
    if int(amount) or products:
        product, = products
        offer = product["offers"]
        if (product["sku"] != row["stock"] or offer["priceCurrency"] != "NZD"
                or type(offer["price"]) is not int or offer["price"] != int(amount)
                or product["url"] != canonical or offer["url"] != canonical):
            raise ValueError("conflicting product data")
    (specs,) = re.findall(r"<!-- horizontal section 2 --> (.*?) <!-- horizontal buttons 3 -->", primary)
    distance, = re.findall(r'alt="mileage"[^>]*> ([0-9]{1,3}(?:,[0-9]{3})*) Kms </div>', specs)
    location, = re.findall(r'alt="map marker"[^>]*> ([^<]+) </div>', specs)
    if "\ufffd" in unescape(location) or not location.strip():
        raise ValueError("unknown location")
    notes = cost_notes(html)
    return dict(row, name=unescape(name).strip(), location=unescape(location), kilometres=int(distance.replace(",", "")),
                price_nzd=int(amount) or None, on_road_costs=orc or (notes[0] if notes else None),
                description_costs=notes, **specifications(title))


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--branch", help="exact branch from the index")
    parser.add_argument("--query", help="words in the vehicle link")
    parser.add_argument("--keywords-only", action="store_true", help="match all query words anywhere in the vehicle terms")
    parser.add_argument("--stock", help="look up one vehicle, e.g. MN12345")
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--json", action="store_true")
    url = ROOT
    try:
        args = parser.parse_args(argv)
        if args.keywords_only and not args.query:
            raise Invalid("Use --keywords-only with --query")
        if not 1 <= args.limit <= 1000 or any(v is not None and not v.strip()
                                             for v in (args.query, args.stock, args.branch)):
            raise Invalid("Use nonblank filters and a limit of 1 to 1000")
        if args.stock and (args.query or args.branch or not re.fullmatch("[A-Za-z]{2}[0-9]+", args.stock)):
            raise Invalid("Supply the stock number alone, two letters followed by digits")
        now = datetime.now(timezone.utc)
        stamp = check_index(fetch(ROOT), now)
        url = LIST
        rows, skipped = catalogue(fetch(url), now)
        branch = plain(args.branch)
        if args.branch and (not branch or (rows and not skipped and branch not in {plain(r["branch"]) for r in rows})):
            raise Invalid("Unknown branch. Indexed branches: " + ", ".join(sorted({r["branch"] for r in rows})))
        if args.query and not args.keywords_only:
            terms, model = search_terms(args.query, rows)
        else:
            terms, model = plain(args.query).split(), None
        if args.query and not terms and not model:
            raise Invalid("Enter vehicle keywords")
        selected = [r for r in rows if (not branch or plain(r["branch"]) == branch)
                    and (not args.stock or r["stock"] == args.stock.upper())
                    and (not model or index_model(r)[1].replace(" ", "") == model)
                    and all(t in plain(r["index_terms"]) for t in terms)]
        if args.stock and selected:
            url = selected[0]["listing_url"]
            selected = [detail(fetch(url), selected[0])]
        meta = provenance(url, OWNER, latest_data=stamp)
        meta.update(index_url=ROOT, listings_index=LIST, total=len(rows) + len(skipped), matched=len(selected),
                    returned=min(len(selected), args.limit), paging_complete=True, truncated=len(selected) > args.limit,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped, notice=NOTICE)
        if now - datetime.fromisoformat(stamp.replace("Z", "+00:00")) > timedelta(days=7):
            meta["notice"] += " Listing index over seven days old."
        if model:
            meta["notice"] += " Model search uses the model field only. Use --keywords-only to include trim mentions."
        if not selected:
            if skipped:
                return error_envelope(6, "No confirmed match in partial sitemap", meta)
            hint = ". Try --keywords-only to include trim mentions" if model else ""
            return error_envelope(2, "No matching indexed vehicles" + hint, meta)
        return result_envelope(selected[:args.limit], meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        if isinstance(exc, nzfetch.UnexpectedReply):
            code = 6
        return error_envelope(code, str(exc), provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, ET.ParseError) as exc:
        return error_envelope(6, f"Cannot verify Enterprise listing: {exc}", provenance(url, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    else:
        print(OWNER, m["source_url"], "retrieved", m["retrieved_at"])
        if m.get("partial"):
            print("Partial index. Skipped", m["skipped_count"], m["skipped"])
        if "error" in data:
            print(data["error"]["message"], file=sys.stderr)
        else:
            print("Index modified", m["latest_data"], "| returned", m["returned"], "of", m["matched"],
                  "matches from", m["total"])
            print(m["notice"])
            for row in data["results"]:
                print(row["stock"], row["branch"], row.get("name", row["index_terms"]),
                      row["listing_url"], row["page_modified"], sep=" | ")
                if "name" in row:
                    print(row["location"], row["kilometres"], "km | NZD", row["price_nzd"] or "unknown",
                          row["on_road_costs"] or "ORC unknown")
                    specs = [str(row[k]) for k in ("body_type", "fuel", "transmission", "colour") if row[k]]
                    if row["seats"]:
                        specs.append(f"{row['seats']} seats")
                    if specs:
                        print(" | ".join(specs))
                    for note in row["description_costs"]:
                        if note != row["on_road_costs"]:
                            print("Description", note)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
