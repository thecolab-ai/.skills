#!/usr/bin/env python3
"""Read Fullers Bay of Islands published tour and cruise panels."""
import argparse
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "www.dolphincruises.co.nz"
BASE = "https://" + HOST
TERMS = BASE + "/terms/"
OWNER = "Fullers Bay of Islands"
LICENCE = "© Explore Group. No open licence identified."
ROUTES = {
    "cape-reinga": ("tours", "cape-reinga-ninety-mile-beach"),
    "ka-uri": ("tours", "ka-uri-experiences"),
    "russell": ("tours", "discover-russell"),
    "hole-in-the-rock": ("cruises", "hole-in-the-rock-dolphin-cruise-incl-island-stop"),
    "day-in-the-bay": ("cruises", "day-in-the-bay-the-ultimate-bay-of-islands-cruise"),
    "day-sail": ("cruises", "sailing-r-tucker-thompson"),
    "sundowner": ("cruises", "sailing-r-tucker-thompson-sundowner"),
}
DOLLARS = r"\$[1-9]\d*(?:\.\d{2})?"
NOTICE = ("NZD including GST. Price date unknown. Keep all season dates as printed. "
          "Confirm current fares and departures with Fullers. No live availability or cancellation check.")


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


def product_name(value):
    aliases = {
        "ka uri experiences": "ka-uri",
        "ka uri experiences small group cape reinga and 90 mile beach": "ka-uri",
        "cape reinga and ninety mile beach": "cape-reinga",
        "cape reinga & ninety mile beach": "cape-reinga",
        "russell mini tour": "russell",
        "cream trip": "day-in-the-bay",
        "original cream trip": "day-in-the-bay",
        "day in the bay cruise original cream trip": "day-in-the-bay",
        "day in the bay: the ultimate bay of islands cruise": "day-in-the-bay",
        "r tucker day sail": "day-sail",
        "r tucker thompson day sail": "day-sail",
        "r tucker sundowner sail": "sundowner",
        "r tucker thompson sundowner sail": "sundowner",
        "sundowner sail": "sundowner",
        "hole in the rock dolphin cruise": "hole-in-the-rock",
        "hole in the rock dolphin cruise incl. island stop": "hole-in-the-rock",
    }
    key = plain(value)
    return aliases.get(key, key.replace(" ", "-"))


def clean(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def check(fragment):
    if ("\ufffd" in html.unescape(fragment)
            or re.search(r"<(?:s|strike|del)\b|line-through|display\s*:\s*none|visibility\s*:\s*hidden"
                         r"|\shidden(?=[\s=>])", fragment, re.I)):
        raise ValueError("Unreadable or withdrawn information")


def fetch(url):
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=16, max_bytes=1_000_000)
    if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirected away from the requested page")
    page = raw.decode("utf-8", "replace")
    if (f'<meta property="og:url" content="{url}"' not in page or "</html>" not in page
            or re.search(r"""\brel\s*=\s*['"]?next\b|class="[^"]*pagination""", page, re.I)):
        raise ValueError("Unverified page")
    return page


def terms(page):
    block, = re.findall(r"<p><strong>PRICING</strong></p>\s*<ul>(.*?)</ul>", page, re.S)
    check(block)
    notes = [clean(p) for p in re.findall(r"<li>(.*?)</li>", block, re.S)]
    if (" ".join(notes) != clean(block) or not all(notes) or not all(key in clean(block) for key in
            ("New Zealand Dollars", "include 15% Goods and Services Tax", "Adult fares", "Child fares", "infants"))):
        raise ValueError("Unverified pricing terms")
    return notes


def panel(raw):
    check(raw)
    name, = re.findall(r'<div class="c-product-info__name">([^<]+)</div>', raw)
    name = clean(name)
    labels = [clean(s) for s in re.findall(r'<div class="c-product-info__sub_heading">([^<]+)</div>', raw)]
    if not name or labels != ["Price", "Departing", "Times", "Duration"]:
        raise ValueError("Unexpected panel")
    prices = re.findall(r'<div class="c-product-info__prices">\s*'
                        r'<div class="c-product-info__price-description">\s*'
                        r'<div class="c-product-info__price_type">([^<]+)</div>([^<]*)</div>\s*'
                        r'<div class="c-product-info__price">\s*<span>([^<]*)</span>\s*</div>\s*</div>', raw)
    labels = [clean(r[0]) for r in prices]
    if (labels not in (["Adult", "Child"], ["Adult", "Child", "Family Pass"])
            or len(prices) != raw.count('class="c-product-info__prices"')):
        raise ValueError("Missing or repeated fare")
    fares = []
    for label, condition, amount in prices:
        condition, amount = clean(condition), clean(amount)
        if not re.fullmatch(DOLLARS, amount) or not re.search(r"[0-9]", condition):
            raise ValueError("Unverified fare")
        if clean(label) == "Child" and not re.search(r"\d+[-–]\d+ years", condition):
            raise ValueError("Missing child age band")
        if clean(label) == "Family Pass" and not re.fullmatch(r"\d+ Adults & \d+ Children", condition):
            raise ValueError("Missing family composition")
        fares.append(dict(passenger=clean(label), conditions=condition, price=amount))
    parts = re.findall(r'<div class="c-product-info__times-content">(.*?)</div>', raw, re.S)
    note, = re.findall(r'<div class="c-product-info__fineprint">(.*?)</div>', raw, re.S)
    if any("<div" in s for s in parts + [note]):
        raise ValueError("Nested schedule markup")
    days, times, duration = map(clean, parts)
    clocks = re.findall(r"\d+(?:[:.]\d+)?(?=\s*[ap]m\b|[–-]\d)", times, re.I)
    if (not days or not clocks
            or not all(re.fullmatch(r"(?:0?[1-9]|1[0-2])(?:[:.][0-5]\d)?", t) for t in clocks)
            or not re.fullmatch(r"\d+(?:\.\d+)? (?:hours?|hrs?)(?: \d+ (?:minutes|mins))?", duration, re.I)):
        raise ValueError("Missing days, times or duration")
    return dict(name=name, fares=fares, departing=days, times=times, duration=duration,
                fine_print=clean(note) or None)


def parse(page):
    overview = re.findall(r'<div class="c-experience-feature-price-item">\s*'
                          r'<div class="c-experience-feature__item-text">([^<]+)</div>\s*'
                          r'<div class="c-experience-feature__item-label">([^<]+)</div>\s*</div>', page)
    if ([clean(p[1]) for p in overview] != ["Adult", "Child"]
            or not all(re.fullmatch(r"(?:From )?" + DOLLARS, clean(p[0])) for p in overview)):
        raise ValueError("Unverified headline")
    headline = {clean(label): clean(price) for price, label in overview}
    blocks = re.findall(r'<div class="c-product-info js-product-info">(.*?)'
                        r'<div class="c-product-avail-table js-product-avail-table">', page, re.S)
    if (not blocks or len(blocks) % 2 or len(blocks) != page.count('class="c-product-info__booking"')):
        raise ValueError("Incomplete panel copies")
    count = len(blocks) // 2
    rows, skipped = [], []
    for pos, (first, second) in enumerate(zip(blocks[:count], blocks[count:]), 1):
        try:
            row = panel(first)
            if row != panel(second) or row["name"] in [r["name"] for r in rows]:
                raise ValueError("Unverified panel copies")
            rows.append(row)
        except ValueError:
            title = re.search(r'<div class="c-product-info__name">([^<]+)</div>', first)
            skipped.append(f"Option {pos}" + (": " + clean(title[1]) if title else ""))
    if not rows:
        raise ValueError("No verifiable options")
    return rows, headline, skipped


def fare_faqs(page):
    """Keep product-level conditions separate from the individual pickup panels."""
    notes, skipped = [], []
    # Bound each answer by the next question even when a closing tag is missing.
    for block in re.split(r'<li class="c-expand-collapse__item js-expand-collapse"[^>]*>', page)[1:]:
        item, closing, _ = block.partition("</li>")
        title = re.search(r'<h3 class="c-expand-collapse__item-heading">([^<]+)</h3>', item)
        if not title:
            continue
        question = clean(title[1])
        if not re.search(r"\b(depart|operate|year|children|families|included|lunch|options|join)\b", plain(question)):
            continue
        try:
            check(item)
            body, = re.findall(r'<div class="c-expand-collapse__item-body">\s*'
                               r'<div class="o-body-text">(.*?)</div>\s*</div>', item, re.S)
            if not closing or not clean(body) or "<div" in body:
                raise ValueError("Unreadable answer")
            notes.append(dict(question=question, answer=clean(body)))
        except ValueError:
            skipped.append(question)
    return notes, skipped


def lookup(args):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("product", type=product_name, choices=ROUTES)
    parser.add_argument("--json", action="store_true")
    url = BASE + "/bay-of-islands-cruises/"
    try:
        opts = parser.parse_args(args)
        group, path = ROUTES[opts.product]
        url = f"{BASE}/bay-of-islands-{group}/{path}/"
        page = fetch(url)
        rows, headline, skipped = parse(page)
        faqs, skipped_faqs = fare_faqs(page)
        notes = terms(fetch(TERMS))
        warnings = [NOTICE]
        if skipped_faqs:
            warnings.append(f"Skipped {len(skipped_faqs)} unreadable FAQs: " + ", ".join(skipped_faqs))
        if opts.product == "ka-uri":
            warnings.append("Kā Uri child ages differ from the general pricing terms. "
                            "Headline prices may apply to a different departure. Confirm the selected option.")
        if len(rows) == 1 and not skipped and any(headline[f["passenger"]].removeprefix("From ") != f["price"]
                                                  for f in rows[0]["fares"][:2]):
            warnings.append("Headline and option prices differ. Applicable fare unknown.")
        meta = provenance(url, OWNER, licence=LICENCE)
        meta.update(currency="NZD", timezone="Pacific/Auckland", price_date=None, headline=headline,
                    pricing_terms=notes, terms_url=TERMS, warnings=warnings,
                    fare_faqs=faqs, skipped_faqs=skipped_faqs, skipped_faq_count=len(skipped_faqs),
                    total=len(rows) + len(skipped), returned=len(rows), paging_complete=True,
                    partial=bool(skipped or skipped_faqs), skipped=skipped, skipped_count=len(skipped))
        return result_envelope(rows, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, OWNER, licence=LICENCE), retry_after=exc.retry_after)
    except ValueError:
        code, message = 6, "Cannot verify Fullers pricing, departure panels or terms"
    return error_envelope(code, message, provenance(url, OWNER, licence=LICENCE))


def main(args):
    data = lookup(args)
    meta = data["meta"]
    if "--json" in args:
        print(json.dumps(data, ensure_ascii=False))
    else:
        print("{publisher} | {source_url} | retrieved {retrieved_at}".format(**meta))
        if meta.get("skipped"):
            print(f"Partial. Skipped {meta['skipped_count']}:", ", ".join(meta["skipped"]))
        if "error" in data:
            print(data["error"]["message"], file=sys.stderr)
        else:
            print("{returned} of {total} options on one page | {timezone}".format(**meta))
            print(*meta["warnings"], sep="\n")
            print("Page headline", *[f"{k} {v}" for k, v in meta["headline"].items()])
            for row in data["results"]:
                print(row["name"])
                for fare in row["fares"]:
                    print(" ", fare["passenger"], fare["conditions"], fare["price"])
                print(row["departing"], row["times"], row["duration"], sep="\n")
                if row["fine_print"]:
                    print(row["fine_print"])
            for faq in meta["fare_faqs"]:
                print(faq["question"], faq["answer"])
            print("General pricing terms", meta["terms_url"])
            print(*meta["pricing_terms"], sep="\n")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
