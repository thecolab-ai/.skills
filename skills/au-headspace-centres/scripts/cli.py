#!/usr/bin/env python3
"""Find headspace youth mental health services by location in Australia."""
import argparse
from collections import Counter
import html
import unicodedata
from html import unescape
import json
from pathlib import Path
import re
import sys
from urllib.parse import urljoin

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

URL = "https://headspace.org.au/headspace-centres/"
OWNER = "headspace National Youth Mental Health Foundation Ltd"
NOTICE = "© " + OWNER + ". Reproduced with the permission of headspace from Find a centre – Australia wide."
NOTE = ("Undated directory. Listings may describe outreach or temporary sites. Freshness, hours and "
        "availability unknown. Keep the full address wording and check the linked centre page.")
STATES = {"ACT": "Australian Capital Territory", "NSW": "New South Wales", "NT": "Northern Territory",
          "QLD": "Queensland", "SA": "South Australia", "TAS": "Tasmania", "VIC": "Victoria",
          "WA": "Western Australia"}
CARD = re.compile(
    r'<a href="(/headspace-centres/[a-z0-9-]+/)" class="AccordionWidget-body-item-link">\s*'
    r'<p class="AccordionWidget-body-item-heading">([^<]+)'
    r'<span class="AccordionWidget-body-item-address">([^<]+)</span></p>\s*'
    r'<p class="AccordionWidget-body-item-address-base-screen">([^<]+)</p>\s*</a>')
MIN_ROWS = 150


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text, *, keep_commas=False):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    if not keep_commas:
        text = text.replace(",", " ")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(value):
    return " ".join(unescape(value).split())


def parse(page):
    page = visible_html(page)
    if ("</html>" not in page or "\ufffd" in page or re.search(r'rel\s*=\s*["\x27]?next\b|[?&]page=', page, re.I)):
        raise ValueError("Incomplete or paged directory")
    parts = re.split(r'<h6 class="AccordionWidget-heading"><span>([^<]+)</span></h6>', page)
    lookup = {name: code for code, name in STATES.items()}
    if sorted(parts[1::2]) != sorted(lookup):
        raise ValueError("Missing or repeated jurisdiction")
    rows, unknown, skipped = [], [], []
    for state, section in zip(parts[1::2], parts[2::2]):
        cards = re.findall(r'<li class="AccordionWidget-li">(.*?)</li>', section, re.S)
        if not cards and not section.count('class="AccordionWidget-li"') and (
                not section.removesuffix("</html>").strip()
                or re.search(r'<ul class="AccordionWidget-ul">\s*</ul>', section)):
            unknown.append(lookup[state])
            continue
        if not cards or len(cards) != section.count('class="AccordionWidget-li"'):
            raise ValueError("Incomplete state listings")
        for index, card in enumerate(cards, 1):
            matches = CARD.findall(card)
            if len(matches) == 1 and card.count('class="show-details-button"') == 1:
                path, name, address, mobile = matches[0]
                name, address = clean(name), clean(address)
                match = re.search(r", " + state + r"(?: ([0-9]{4}))?$", address)
                if name and match and clean(mobile) == address:
                    rows.append(dict(centre=name, state=lookup[state], address=address,
                                     postcode=match[1], url=urljoin(URL, path)))
                    continue
            heading = re.search(r'item-heading">([^<]+)', card)
            label = clean(heading[1]) if heading else "unnamed"
            skipped.append(f"{lookup[state]} #{index} {label}")
    counts = Counter(r["url"] for r in rows)
    skipped.extend(f"{r['centre']} (duplicate link)" for r in rows if counts[r["url"]] > 1)
    rows = [r for r in rows if counts[r["url"]] == 1]
    if (not rows or len(rows) + len(skipped) < MIN_ROWS
            or page.count('class="AccordionWidget-body-item-link"') > len(rows) + len(skipped)
            or page.count('class="show-details-button"') > len(rows) + len(skipped)):
        raise ValueError("Unexpected count or duplicate centre links")
    return rows, unknown, skipped


def state_code(value):
    return next((code for code, name in STATES.items() if plain(value) in (code.casefold(), plain(name))),
                value.upper())


def matches(row, term):
    name = plain(row["centre"])
    address = plain(row["address"])
    if term in name or term in address:
        return True
    if term.startswith("headspace ") and term.removeprefix("headspace ") in name:
        return True
    # Match the postal form of the directory's full jurisdiction names.
    code = row["state"]
    prefix, _, suffix = address.rpartition(plain(STATES[code]))
    return code.lower() in term.split() and term in prefix + code.lower() + suffix


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("query", nargs="?", help="Centre name or address text including outreach areas")
    parser.add_argument("--state", choices=sorted(STATES), type=state_code, help="State or territory name or code")
    parser.add_argument("--postcode", help="Exact four-digit postcode")
    parser.add_argument("--json", action="store_true")

    def meta():
        return provenance(URL, OWNER, licence=NOTICE)

    try:
        args = parser.parse_args(argv)
        literal = plain(args.query, keep_commas=True)
        if args.query is not None and not literal:
            raise Invalid("Blank centre or address")
        if args.postcode is not None and not re.fullmatch("[0-9]{4}", args.postcode):
            raise Invalid("Use four postcode digits")
        if not (literal or args.state or args.postcode):
            raise Invalid("Supply text, --state or --postcode")
        body, _, final = nzfetch.fetch_bytes(URL, allowed_hosts=["headspace.org.au"], timeout=12,
                                             max_bytes=1_000_000)
        if final != URL:
            raise ValueError("Unexpected directory redirect")
        page = body.decode("utf-8")
        if not page.strip():
            raise ValueError("Empty centre page, some cloud connections are refused")
        rows, unknown, skipped = parse(page)
        candidates = [r for r in rows if (not args.state or args.state == r["state"])
                      and (not args.postcode or args.postcode == r["postcode"])]
        selected = []
        if "," in literal:
            selected = [r for r in candidates if any(literal in plain(r[key], keep_commas=True)
                                                     for key in ("centre", "address"))]
        term = plain(args.query)
        if not selected and (term or args.query is None):
            selected = [r for r in candidates if matches(r, term)]
        info = meta()
        info.update(latest_data=None, listed=len(rows), matched=len(selected), paging_complete=True,
                    missing_postcodes=sum(r["postcode"] is None for r in rows), warning=NOTE)
        if skipped:
            info.update(partial=True, skipped_count=len(skipped), skipped=skipped)
            info["warning"] += f" Skipped {len(skipped)} listings: " + ", ".join(skipped) + "."
        if unknown:
            info.update(partial=True, unknown_states=unknown)
            info["warning"] += " Missing listings for " + ", ".join(unknown) + ". Coverage unknown."
        if not selected and (skipped or (unknown and (not args.state or args.state in unknown))):
            return error_envelope(6, "Cannot verify a match. " + info["warning"], info)
        if not selected:
            return error_envelope(2, "No matching listing. Service availability unknown.", info)
        return result_envelope(selected, info)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"{exc}. Some cloud connections fail. Respect rate limits.", meta(),
                              retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Could not verify centre listings: {exc}", meta())


def main(argv):
    result = run(argv)
    meta = result["meta"]
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], URL, file=sys.stderr)
    else:
        print(NOTICE, URL, "retrieved", meta["retrieved_at"])
        print(meta["matched"], "of", meta["listed"], "listings.", meta["warning"])
        for row in result["results"]:
            print(row["centre"], row["address"], row["url"], sep=" | ")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
