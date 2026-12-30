#!/usr/bin/env python3
"""Read Onehunga Books & Stationery's School Stationery Packs category."""
import unicodedata
import argparse
from collections import Counter
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qsl, urljoin, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "www.obsonline.co.nz"
BASE = "https://" + HOST
PATH = "/school-stationery-packs/g42.aspx"
URL = BASE + PATH
OWNER = "Onehunga Books & Stationery"
PAGE_SIZE = 120
PRODUCT_URL = re.compile(re.escape(BASE) + r"/product/[a-z0-9-]+/([a-zA-Z0-9-]+)\.aspx")
QUALIFIER = r"\b(?:year|rooms?|term) "
NOTICE = ("NZD including GST. Year in pack title only. Price date, stock, dispatch and school requirements "
          "unknown. Keep class and room qualifiers. Pack descriptions may omit contents.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def fetch(url):
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts=[HOST], timeout=20, max_bytes=1_500_000)
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.netloc != HOST or actual.path.removesuffix("/") != requested.path
            or parse_qsl(actual.query, keep_blank_values=True) != parse_qsl(requested.query)):
        raise ValueError("unexpected catalogue page or pack redirect")
    page = raw.decode("utf-8", "replace")
    if ("</html>" not in page or "All prices are in $NZD and include GST." not in clean(page)
            or OWNER not in clean(page)):
        raise ValueError("incomplete page or changed price terms")
    return page


def comparison_price(card):
    """Only take a struck-through reference amount on a marked sale card."""
    if 'class="spn_CP onsale"' not in card:
        return None
    amounts = re.findall(r'(<div class="textrow div_P1"[^>]*>\s*<span class="spn_P1"[^>]*>)'
                         r'\$([0-9]+\.[0-9]{2})</span>', card)
    if len(amounts) == 1:
        tags, value = amounts[0]
        style = re.sub(r"\s+", "", tags.lower())
        if ("text-decoration:line-through" in style and "display:none" not in style
                and "hidden" not in style and value != "0.00"):
            return value
    return None


def parse_catalogue(page, number, skipped=None):
    if skipped is None:
        skipped = []
    title, = re.findall(r"<title\b[^>]*>(.*?)</title>", page, re.S | re.I)
    if not clean(title).startswith("School Stationery Packs"):
        raise ValueError("unexpected catalogue title")
    nav, = re.findall(r'<div id="tdNavPages"[^>]*>(.*?)</div>', page, re.S)
    active, = re.findall(r'<span class="active page-link">([0-9]+)</span>', nav)
    targets = re.findall(r'href="([^"]+)"', nav)
    pages = {number}
    for target in targets:
        m = re.fullmatch(re.escape(PATH) + r"\?page=([1-4])", target)
        if not m:
            raise ValueError("unknown pagination link")
        pages.add(int(m[1]))
    last = max(pages)
    for tag in re.findall(r"""<(?:link|a)\b[^>]*\brel\s*=\s*['"]?next\b[^>]*>""", page, re.I):
        href, = re.findall(r"""\bhref\s*=\s*["']([^"']+)["']""", tag, re.I)
        if number == last or urljoin(URL, html.unescape(href)) != URL + f"?page={number + 1}":
            raise ValueError("next link disagrees with catalogue page controls")
    if (number != int(active) or pages != set(range(1, last + 1))
            or ("Next" in nav) != (number < last) or ("Prev" in nav) != (number > 1)):
        raise ValueError("missing or inconsistent catalogue page")
    listing, = re.findall(r'<ul id="ulProductListContainer"[^>]*>(.*?)</ul>', page, re.S)
    # Split at opening tags so a missing closing tag cannot swallow a neighbour.
    prefix, *cards = re.split(r'<li\b[^>]*>', listing)
    if not cards or 'class="stylesummarybox"' in prefix:
        raise ValueError("missing catalogue listings")
    if (len(cards) != page.count('class="stylesummarybox"') or len(cards) > PAGE_SIZE
            or (number < last and len(cards) != PAGE_SIZE)):
        raise ValueError("missing or truncated product cards")
    packs = []
    for position, card in enumerate(cards, 1):
        title = code = None
        try:
            link, = re.findall(r'<span class="spn_ISD"[^>]*>(.*?)</span>', card, re.S)
            title = clean(link)
            if card.count("</li>") != 1 or not title or "\ufffd" in title:
                raise ValueError("unreadable title")
            if "stationery pack" not in plain(title):
                continue
            href, = re.findall(r'href="([^"]+)"', link)
            match = PRODUCT_URL.fullmatch(href)
            if not match:
                raise ValueError("unverified pack code")
            code = match[1].upper()
            year, = re.findall(r"\b20[0-9]{2}\b", title)
            price, = re.findall(r'<span class="spn_CP(?: [^"]*)?"[^>]*>\$([0-9]+\.[0-9]{2})</span>', card)
            if price == "0.00":
                raise ValueError("unverified price")
        except ValueError:
            # A damaged title can still leave an identifiable duplicate.
            if code is None:
                codes = {m[1].upper() for url in re.findall(r'href="([^"]+)"', card)
                         if (m := PRODUCT_URL.fullmatch(url))}
                if len(codes) == 1:
                    code, = codes
            skipped.append(dict(page=number, position=position, title=title, code=code,
                                reason="Unverified title, year, code or price"))
            continue
        packs.append(dict(page=number, position=position, title=title, school_year=year, code=code, price_nzd=price,
                          comparison_nzd=comparison_price(card), url=href))
    if not packs and last == 1:
        raise ValueError("No pack titles verified")
    return last, packs


def description(page, row):
    title, = re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)
    code, = re.findall(r'Code:</span>\s*<span>([^<]+)</span>', page)
    price, = re.findall(r'<span id="[^"]+_lblCurrentPrice" class="currentprice">\$([^<]+)</span>', page)
    body, = re.findall(r'<div class="productdetailrow longdescription clearfix">(.*?)</div>\s*'
                       r'<div id="trCrossPrice"', page, re.S)
    if ("\ufffd" in body or clean(title) != row["title"] or code.strip().upper() != row["code"] or price != row["price_nzd"]
            or not clean(body) or re.search(r"<(?:img|script|iframe)\b", body, re.I)):
        raise ValueError("pack detail is incomplete or differs from listing")
    return [clean(x) for x in re.split(r"<br\b[^>]*>|</(?:p|li|tr)>", body, flags=re.I) if clean(x)]


def title_matches(term, title):
    text = plain(title)
    # A school and its printed qualifier are often separated by "school",
    # "stationery pack" or the calendar year. Keep the qualifier together.
    qualifier = re.search(QUALIFIER + r"[0-9]", term)
    if qualifier:
        school = term[:qualifier.start()].strip()
        label = term[qualifier.start():]
        start = text.find(school)
        if start < 0:
            return False
        # Guard Room 1 against Room 10, but allow a longer title fragment
        # to end partway through the printed calendar year.
        boundary = r"(?![0-9])" if re.search(QUALIFIER + r"[0-9 ]+$", label) else ""
        return re.search(r"\b" + re.escape(label) + boundary, text[start + len(school):]) is not None
    return term in text


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("year", help="four-digit school year printed on pack")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--title", help="school or title fragment")
    group.add_argument("--code", help="pack code from a title result, to read its description")
    parser.add_argument("--json", action="store_true")

    def meta():
        return provenance(URL, OWNER, licence="All rights reserved")

    try:
        args = parser.parse_args(argv)
        term = args.code.strip().casefold() if args.code else plain(args.title)
        if not re.fullmatch("20[0-9]{2}", args.year) or not term:
            raise InputError("Supply the printed year and nonempty title text or pack code")
        skipped = []
        last, packs = parse_catalogue(fetch(URL), 1, skipped)
        for n in range(2, last + 1):
            end, rows = parse_catalogue(fetch(URL + f"?page={n}"), n, skipped)
            if end != last:
                raise ValueError("page count changed")
            packs.extend(rows)
        counts = Counter(p["code"] for p in packs + skipped if p["code"])
        for pack in packs:
            page, position = pack.pop("page"), pack.pop("position")
            if counts[pack["code"]] > 1:
                skipped.append(dict(page=page, position=position, title=pack["title"],
                                    code=pack["code"], reason="Duplicate code"))
        packs = [p for p in packs if counts[p["code"]] == 1]
        if not packs:
            raise ValueError("no verifiable packs")
        dated = [p for p in packs if p["school_year"] == args.year]
        matches = [p for p in dated if (term == p["code"].casefold() if args.code else title_matches(term, p["title"]))]
        if not matches:
            if skipped:
                raise ValueError("Cannot verify a match in an incomplete catalogue")
            raise InputError("No matching stationery pack for that printed year and title or code")
        if args.code:
            row, = matches
            row["description_lines"] = description(fetch(row["url"]), row)
        info = dict(meta(), school_year=args.year, total=len(dated), returned=len(matches),
                    pages=last, paging_complete=True, price_date=None,
                    note=NOTICE, partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)
        if skipped:
            info["note"] += f" Skipped {len(skipped)} catalogue entries. Totals cover verified packs only."
        return result_envelope(matches, info)
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), meta(), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Could not verify school stationery list ({exc})", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print(OWNER, info["school_year"], "•", info["returned"], "of", info["total"], "packs")
        print(info["note"])
        for entry in info["skipped"]:
            label = entry["title"] or f"page {entry['page']} item {entry['position']}"
            print("Skipped", label, entry["code"] or "", entry["reason"])
        for row in data["results"]:
            print(row["title"], "•", row["code"], "• NZD", row["price_nzd"])
            if row["comparison_nzd"]:
                print("Crossed-out price NZD", row["comparison_nzd"])
            print(row["url"])
            for line in row.get("description_lines", []):
                print(" ", line)
        print(URL, "retrieved", info["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
