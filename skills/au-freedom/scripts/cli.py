#!/usr/bin/env python3
"""Find Freedom Australia stores and service links."""
import unicodedata
import argparse
import html
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

# HTML rel is a space-separated list of link types.
NEXT_LINK = re.compile(
    r"""\srel\s*=\s*(?:["'](?:[^"'<>]*\s)?next(?=[\s"'])|next(?=[\s>]))"""
    r"""|\shref\s*=\s*["']?[^"'<>\s]*(?:\?page=|&(?:amp;)?page=|/page/)\d""", re.I,
)

ROOT = "https://www.freedom.com.au/store-finder/country/AU"
NOTE = ("Undated directory. These are service links and store badges only. Availability and item eligibility "
        "unknown even if listed. Missing labels do not establish absence. Badge times are branch local. "
        "Trading hours omitted due to "
        "conflicting holiday dates.")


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


def require(value, message):
    if not value:
        raise ValueError(message)


def clean_markup(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def one(pattern, text):
    matches = re.findall(pattern, text, re.S)
    require(len(matches) == 1, "Missing or ambiguous product field")
    return matches[0]


STATES = "ACT NSW NT QLD SA TAS VIC WA".split()
STATE_NAMES = {
    "australian capital territory": "ACT", "new south wales": "NSW",
    "northern territory": "NT", "queensland": "QLD", "south australia": "SA",
    "tasmania": "TAS", "victoria": "VIC", "western australia": "WA",
}


def state_code(value):
    term = plain(value)
    return STATE_NAMES.get(term, term.upper())


def service_name(value):
    term = plain(value)
    return {"click + collect": "collect", "click and collect": "collect",
            "collect badge": "collect-badge"}.get(term, term)


def service_links(card):
    areas = re.findall(r'class="row services-row[^"]*">(.*?)View Details', card, re.S)
    if not areas:
        require("Services" not in clean_markup(card) and "services-row" not in card, "Incomplete services")
        return None
    require(len(areas) == 1 and "Services" in clean_markup(card), "Unexpected services section")
    links = []
    for href in re.findall(r'<a\b[^>]+href="([^"]+)"', areas[0]):
        link = urlsplit(html.unescape(href))
        require(link.scheme in ("", "https"), "Unexpected service link scheme")
        local = link.netloc in ("", "www.freedom.com.au")
        if local and link.path == "/click-and-collect-on-homewares-customer-care":
            links.append("collect")
        elif local and link.path == "/interior-decorator-service":
            links.append("decorator")
        elif link.netloc == "freedomkitchens.com.au" and link.path == "/":
            links.append("kitchens")
        else:
            raise ValueError("Unrecognised service link")
    require(links and len(links) == areas[0].count("<gb-general-link"),
            "Incomplete service link")
    return list(dict.fromkeys(links))


def store(card):
    header = one(r'class="name-title">(.*?)</h3>', card)
    name = clean_markup(header.split("</div>")[0])
    require(name.startswith("Freedom - ") and len(name) > 10, "Unknown branch name")
    badge = clean_markup(header).removeprefix(name).strip()
    require(not badge or re.fullmatch(r"Available for Click \+ Collect(?:: .+)?", badge), "Changed pickup badge")
    address = re.findall(r'class="address-line[^"]*">([^<]+)</div>', card)
    require(len(address) == 2 and all(clean_markup(v) for v in address), "Missing address")
    address = " ".join(clean_markup(v) for v in address)
    state, postcode = one(r" ([A-Z]{2,3}) (\d{4})$", address)
    number, text = one(r'href="tel:([^"]+)">([^<]+)</a>', card)
    require(state in STATES and number == text and
            re.fullmatch(r"(?:0[2378]|\(0[2378]\)) \d{4} \d{4}", text),
            "Check state or branch phone number")
    emails = re.findall(r'href="mailto:([\w.+-]+@freedom\.com\.au)">\s*\1\s*</a>', card, re.I)
    return dict(name=name, address=address, state=state, postcode=postcode, phone=text,
                email=emails[0] if len(emails) == 1 else None,
                collect_badge=badge or None, service_links=service_links(card))


def parse(page, url, args):
    page = visible_html(page)
    require("</html>" in page, "Incomplete store directory")
    page = re.sub(r"<script\b.*?</script>|<!--.*?-->", "", page, flags=re.S)
    require(not re.search(r"service (?:temporarily )?unavailable|under maintenance|error loading stores",
                          clean_markup(page), re.I), "Store directory unavailable")
    total = int(one(r">\s*(\d+) STORES\s*</h3>", page))
    cards = re.findall(r'(<h3 [^>]*class="position-relative store-name-title">.*?View Details )</button>',
                       page, re.S)
    require(len(cards) == total == page.count('class="position-relative store-name-title"')
            == clean_markup(page).count("View Details"), "Store total mismatch")
    require(page.count('class="name-title"') == sum(card.count('class="name-title"') for card in cards),
            "Branch heading outside a store card")
    require(total > 0, "Unverified empty store list")
    require(not (NEXT_LINK.search(page) or re.search(r"[?&]page=\d", page, re.I)), "Paged store list")
    stores, skipped = [], []
    for index, card in enumerate(cards, 1):
        try:
            require("\ufffd" not in card, "Unreadable branch")
            stores.append(store(card))
        except ValueError:
            heading = clean_markup(card.split("</div>", 1)[0])
            skipped.append(heading or f"Store #{index}")
    require(stores, "No readable branches")
    require(len({s["name"] for s in stores}) == len(stores), "Duplicate branch")
    term = plain(args.place)
    rows = []
    for s in stores:
        if args.state and s["state"] != args.state:
            continue
        if term not in plain(s["name"] + " " + s["address"]):
            continue
        if args.service == "collect-badge":
            if not s["collect_badge"]:
                continue
        elif args.service and args.service not in (s["service_links"] or []):
            continue
        rows.append(s)
    if not rows and skipped:
        raise ValueError(f"Cannot rule out matches. Skipped {len(skipped)}: " + ", ".join(skipped))
    if not rows:
        raise InputError("No matching store listing for these filters")
    return rows, dict(place=args.place, state=args.state, service=args.service, directory_total=total,
                      skipped_count=len(skipped), skipped=skipped,
                      total=len(rows), latest_data=None, paging_complete=True,
                      note=NOTE)


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, **options)
    if not final or final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirect changed the requested source page")
    return body.decode("utf-8", "replace")


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("place", nargs="?", help="Store name, address fragment or postcode")
    parser.add_argument("--state", type=state_code, choices=STATES, help="state or territory name or abbreviation")
    parser.add_argument("--service", type=service_name, choices=("kitchens", "decorator", "collect", "collect-badge"))
    parser.add_argument("--json", action="store_true")
    url = ROOT
    retry = None

    def metadata():
        return provenance(url, "Freedom", licence="© Freedom. Personal non-commercial use only.")

    try:
        args = parser.parse_args(argv)
        if args.place is not None and not plain(args.place):
            raise InputError("Supply a store name, address fragment or postcode")
        page = fetch_text(url, allowed_hosts={"www.freedom.com.au"}, timeout=14, max_bytes=5_000_000)
        rows, info = parse(page, url, args)
        doc = result_envelope(rows, dict(metadata(), **info))
        code = 0
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        retry = exc.retry_after
        if isinstance(exc, nzfetch.Blocked):
            code, message = 4, f"network error: blocked: {exc}"
        elif exc.status == 404 and not exc.limited:
            code, message = 2, "Freedom store directory not found (HTTP 404)"
        elif isinstance(exc, (nzfetch.UnexpectedReply, nzfetch.ResponseTooLarge)):
            code, message = 6, f"Unexpected response: {exc}"
        else:
            code, message = 5, f"network error: {exc}"
    except (ValueError, KeyError, TypeError, RecursionError) as exc:
        code, message = 6, f"Cannot verify Freedom store directory: {exc}"
    if code:
        doc = error_envelope(code, message, metadata(), retry_after=retry)
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif code:
        print(f"Error: {message} ({url})", file=sys.stderr)
    else:
        meta = doc["meta"]
        print(f"{url} • {meta['retrieved_at']} • {meta['note']}")
        print(len(rows), "of", meta["directory_total"], "stores")
        if meta["skipped"]:
            print("Skipped", meta["skipped_count"], ", ".join(meta["skipped"]))
        for row in rows:
            print(row["name"], "•", row["address"], "•", row["phone"])
            if row["email"]:
                print("Email", row["email"])
            print("Badge", row["collect_badge"] or "unlisted", "| Links",
                  ", ".join(row["service_links"] or []) or "unlisted")
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
