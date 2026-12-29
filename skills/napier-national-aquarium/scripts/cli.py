#!/usr/bin/env python3
"""Read Napier National Aquarium admission, local rates, hours and feeding times."""
import argparse
from html import unescape
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "www.nationalaquarium.co.nz"
VISIT = "https://" + HOST + "/visit/plan-your-visit/"
LOCAL = "https://" + HOST + "/home/hawkes-bay-local-rates/"
OWNER = "National Aquarium of New Zealand, Napier City Council"
LICENCE = "Council copyright and third-party rights. See the page copyright notice."
NOTE = "Effective dates unknown. Published visitor information only. Temporary changes and availability unknown."
TIME = r"(?:1[0-2]|[1-9])(?:[.:][0-5]\d)?\s*[ap]m"
PRICE = r"\$[0-9]+(?:\.\d{2})?"


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise argparse.ArgumentTypeError(message)


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.netloc.lower().removesuffix(":443") != expected.netloc
            or actual.path.removesuffix("/") != expected.path.removesuffix("/") or actual.query):
        raise ValueError("Redirect changed the requested source")
    return body.decode("utf-8", "replace")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def plain(fragment):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def fold(text):
    """Compare visitor terms without changing the displayed source text."""
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    text = re.sub(r"""["'`‘’“”ʼʻ]""", "", text)
    return " ".join(re.sub("[-‐‑‒–—―−]", " ", text).casefold().split())


def prices(section):
    rows = {}
    cards = re.findall(r'<div class="\s*hm_(?:free|price_item(?:_ad)?)\b[^"]*">(.*?)</div>', section, re.S)
    require(len(cards) >= section.count("<h3>"), "Unrecognised admission card")
    for card in cards:
        label, = re.findall(r"<strong>(.*?)</strong>", card, re.S)
        category = plain(label).rstrip(" -–—")
        require(category and category not in rows, "Missing or duplicate admission label")
        try:
            rows[category] = ticket(card, category)
        except ValueError:
            rows[category] = None
    require({"Babies & Toddlers", "Kids", "Students", "Adults", "Seniors", "Family Pass"} <= rows.keys(),
            "Incomplete admission categories")
    return rows


def ticket(card, category):
    parts = re.fullmatch(
        r"\s*<h3>(.*?)</h3>\s*<p><strong>.*?</strong>(.*?)</p>(?:\s*<p>\s*</p>)?\s*",
        card, re.S)
    require(parts, "Changed admission card layout")
    amount, details = parts.groups()
    if re.fullmatch(r'<img [^>]*alt="Free entry\.\s*"[^>]*>', amount):
        standard = "Free"
    else:
        standard = plain(amount)
        require(re.fullmatch(PRICE, standard), "Missing standard price")
    match = re.fullmatch(r"\(([^()]+)\)(?: HB Locals (?:[-–—] )?(" + PRICE + r"))?", plain(details))
    require(category and match and bool(match[2]) == (standard != "Free"), "Missing conditions or local price")
    formats = {"Kids": r"\d+[-–—]\d+ years", "Adults": r"\d+ years\+",
               "Babies & Toddlers": r"under \d+ years", "Family Pass": r"\d+x adults / \d+x kids"}
    if category in formats:
        require(re.fullmatch(formats[category], match[1]), "Incomplete admission conditions")
    return dict(category=category, conditions=match[1], standard=standard, hb_locals=match[2])


def talks(section):
    pairs = re.findall(r'<div class="keeper_tab_heading">\s*<h3>([^<]+)</h3>\s*</div>\s*(?:<p>([^<]*)</p>)?',
                       section)
    require(pairs and len(pairs) == section.count("<h3>") == section.count("keeper_tab_heading"),
            "Missing keeper talk or time")
    rows = {}
    for name, times in pairs:
        name = plain(name)
        require(name and name not in rows, "Missing or duplicate keeper talk")
        times = [t.strip() for t in plain(times).split(",")]
        rows[name] = dict(talk=name, times=times) if all(re.fullmatch(TIME, t) for t in times) else None
    return rows


def consistent(desktop, mobile, skipped):
    require(desktop.keys() == mobile.keys(), "Visitor listing labels disagree")
    rows = []
    for label, row in desktop.items():
        if row is None or row != mobile[label]:
            skipped.append(f"{label} (incomplete or conflicting details)")
        else:
            rows.append(row)
    require(rows, "No consistent visitor listings")
    return rows


def visitor_details(page, skipped):
    # Keep the parking limit attached to the parking paragraph, and the
    # supervision threshold separate from the ticket age bands.
    fields = {
        "address": r"<h3[^>]*>\s*<strong>\s*Address\s*</strong></h3>\s*<p[^>]*>(.*?)</p>",
        "parking": r"<h3[^>]*>\s*<strong>\s*Parking\s*</strong></h3>((?:\s*<p[^>]*>.*?</p>)+)",
        "accessible_parking": r"<h4>Parking</h4>\s*<p>(.*?)</p>",
        "wheelchair_access": r"<h4>Wheelchair Access</h4>\s*<p>(.*?)</p>",
        "child_supervision": r"<p>(To enter the facility children [^<]+)</p>",
    }
    details = {}
    for key, pattern in fields.items():
        values = [plain(v) for v in re.findall(pattern, page, re.S)]
        # A phone number and a map link follow the address in separate
        # paragraphs. Neither is a substitute if the address disappears.
        if key == "address" and len(values) == 1 and not re.search(r"\bNapier\b", values[0], re.I):
            values = []
        if len(values) != 1 or not values[0]:
            skipped.append(key + " (missing or ambiguous)")
            details[key] = None
        else:
            details[key] = values[0].replace("( ", "(")
    return details


def visit(page, skipped):
    (hours,) = re.findall(r"<h2[^>]*>Opening Hours</h2>(.*?)<h2[^>]*>Ticket Prices</h2>", page, re.S)
    hours = plain(hours)
    require(re.fullmatch(rf"{TIME} [-–—] {TIME} Last entry at {TIME} Open Daily \(except [^)]+\).*", hours),
            "Opening hours or exceptions changed")
    price_area = page.split('id="hm_price">')[1].split('id="myCarouselPrice"')[0]
    mobile = page.split('id="myCarouselPrice"')[1].split('<ol class="carousel-indicators">')[0]
    tickets = consistent(prices(price_area), prices(mobile), skipped)
    _, desktop, carousel = re.split(r"<h2[^>]*>Keeper Talks</h2>", page)
    feeding = consistent(talks(desktop), talks(carousel.split('<div id="element-')[0]), skipped)
    require(LOCAL in page, "Local conditions link changed")
    return dict(hours=hours, admission=tickets, keeper_talks=feeding, **visitor_details(page, skipped))


def conditions(page):
    (block,) = [plain(p) for p in re.findall(r'<div class="page_content">(.*?)</div>', page, re.S)
                if "proof of address" in fold(plain(p))]
    text = fold(block)
    require(all(fold(term) in text for term in ("Hawke's Bay residents", "photo identification",
            "Waipukurau", "Wairoa", "in-person", "not available to purchase online")),
            "Incomplete local discount conditions")
    return block


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--json", action="store_true")
    url = VISIT

    def source():
        return provenance(url, OWNER, licence=LICENCE)

    def fetch():
        page = fetch_text(url, allowed_hosts={HOST}, timeout=10, max_bytes=300_000)
        page = re.sub(r"<!--.*?-->|<(script|style|template)\b[^>]*>.*?</\1>", "", page, flags=re.I | re.S)
        require("National Aquarium of New Zealand" in page and "</html>" in page and "\ufffd" not in page
                and not re.search(r"""\brel\s*=\s*(?:["'](?:[^"']*\s)?next(?=\s|["'])|next(?=[\s/>]))|pagination|<del\b|<s\b|<strike\b""", page, re.I),
                "Incomplete or changed aquarium page")
        return page

    try:
        parser.parse_args(argv)
        skipped = []
        data = visit(fetch(), skipped)
        meta = source()
        url = LOCAL
        data["local_rates"] = dict(conditions=conditions(fetch()), **source())
        meta.update(currency="NZD", time_zone="Pacific/Auckland", note=NOTE, total=1,
                    admission_categories=len(data["admission"]), keeper_talks=len(data["keeper_talks"]),
                    partial=bool(skipped), skipped=skipped, skipped_count=len(skipped), paging_complete=True)
        return result_envelope([data], meta)
    except argparse.ArgumentTypeError as exc:
        return error_envelope(2, str(exc), source())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"network error: {exc}", source(), retry_after=exc.retry_after)
    except (ValueError, IndexError) as exc:
        return error_envelope(6, f"Could not verify aquarium visitor information: {exc}", source())


def main(argv):
    result = lookup(argv)
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], file=sys.stderr)
    else:
        meta, row = result["meta"], result["results"][0]
        print("{publisher} | {source_url} | retrieved {retrieved_at}".format(**meta))
        print("{time_zone} | {note}".format(**meta))
        print(row["hours"])
        if meta["partial"]:
            print(f"Skipped {meta['skipped_count']} items", *meta["skipped"], sep="\n")
        for key in ("child_supervision", "address", "parking", "accessible_parking", "wheelchair_access"):
            if row[key]:
                print(key.replace("_", " ").capitalize(), row[key], sep=" | ")
        print("{admission_categories} admission categories | NZD".format(**meta))
        for ticket in row["admission"]:
            print("{category} ({conditions}) | {standard}".format(**ticket),
                  "| HB Locals " + (ticket["hb_locals"] or "no separate price shown"))
        print("{source_url} | retrieved {retrieved_at}\n{conditions}".format(**row["local_rates"]))
        print("{keeper_talks} keeper talks".format(**meta))
        for talk in row["keeper_talks"]:
            print(talk["talk"], ", ".join(talk["times"]))
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
