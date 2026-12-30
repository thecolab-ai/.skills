#!/usr/bin/env python3
"""Find published NSW SES unit addresses in one or all zone directories."""
import html
import unicodedata
import argparse
from html import unescape
import json
from pathlib import Path
import re
import sys
from urllib.parse import urljoin, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

NEXT_PAGE = re.compile(r"""\brel\s*=\s*(?:["'](?:[^"'<>]*\s)?next(?=\s|["'])|next(?=\s|>))""", re.I)

ROOT = "https://www.ses.nsw.gov.au/zones-and-units"
OWNER = "NSW State Emergency Service"
CREDIT = "© State of New South Wales (NSW State Emergency Service) 2023"
NOTICE = ("Undated directory. Currency and coverage unknown. Addresses may be postal only. "
          "No information on access, service boundaries, dispatch or evacuation centres.")
ZONES = ("metro", "north-eastern", "north-western", "northern", "south-eastern", "southern", "western")
CARD = re.compile(
    r'<div class="nsw-card__title">(?P<unit>[^<]+)</div>\s*'
    r'<div class="nsw-m-top-sm"><p class="address" translate="no">'
    r'<span class="address-line1">(?P<line1>[^<]+)</span><br>\s*'
    r'(?:<span class="address-line2">(?P<line2>[^<]+)</span><br>\s*)?'
    r'<span class="locality">(?P<locality>[^<]+)</span>\s*'
    r'<span class="administrative-area">(?P<state>NSW)</span>\s*'
    r'<span class="postal-code">(?P<postcode>[0-9]{4})</span><br>\s*'
    r'<span class="country">Australia</span></p>'
)


def has_pagination(page, url):
    if NEXT_PAGE.search(page) or re.search(r"""\bclass\s*=\s*['"](?:[^'"<>]*\s)?pager""", page, re.I):
        return True
    # Numbered links may omit rel=next. Ignore links to other directories.
    for href in re.findall(r"""<a\b[^>]*?\shref\s*=\s*['"]([^'"<>]+)['"]""", page, re.I):
        href = unescape(href).partition("#")[0]
        if re.search(r"[?&]page=\d+", href, re.I):
            path = href.partition("?")[0]
            if urljoin(url, path).rstrip("/") == url:
                return True
    return False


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


def source(zone):
    return f"{ROOT}/zone/{zone}-zone"


def zone_name(value):
    return plain(value).removesuffix(" zone").replace(" ", "-")


def listing_type(name):
    if re.search(r"\bheadquarters?\b", name, re.I):
        return "headquarters"
    if re.search(r"\boffice\b", name, re.I):
        return "office"
    return "unit" if name.casefold().endswith(" unit") else "other"


def facebook_url(card):
    links = re.findall(r'<a href="([^"]+)">\s*Facebook page\s*</a>', card, re.I)
    if len(links) == 1:
        target = unescape(links[0])
        if re.fullmatch(r"https://www\.facebook\.com/[^\s\\<>]+", target) and urlsplit(target).path != "/":
            return target
    return None


def parse(page, zone, skipped):
    url = source(zone)
    if ("</html>" not in page or "\ufffd" in page or has_pagination(page, url)
            or re.findall(r'<link rel="canonical" href="([^"]+)"', page) != [url]):
        raise ValueError("Incomplete, wrong or paged zone directory")
    intro, rest = page.split(">Local SES Units</h2>")
    headings = re.findall(r'<h2 class="field-content no-top-highlights">([^<]+)</h2>', intro)
    if headings and [zone_name(h) for h in headings] != [zone]:
        raise ValueError("Wrong SES zone heading")
    grid, nav = rest.split(">Explore our zones</h2>")
    if sorted(re.findall('href="/zones-and-units/zone/([^"]+)-zone"', nav)) != sorted(ZONES):
        raise ValueError("SES zone list changed")
    header, *cards = re.split(r'<div\b[^>]*\sclass="[^"]*\bviews-col\s+col-\d+\b[^"]*"[^>]*>', grid)
    if ("nsw-card__title" in header or 'class="address"' in header
            or re.search(r"unavailable|under maintenance|unable to load", grid, re.I)):
        raise ValueError("Unexpected SES directory layout or outage")
    rows = []
    seen = set()
    for number, card in enumerate(cards, 1):
        match = CARD.search(card)
        if (not match or card.count('class="nsw-card__title"') != 1
                or card.count('class="address"') != 1):
            title = re.search(r'nsw-card__title">([^<]+)', card)
            label = unescape(title[1]).strip() if title else ""
            skipped.append(f"{zone} card {number} {label}".rstrip())
            continue
        fields = {k: unescape(v).strip() if v else None for k, v in match.groupdict().items()}
        name = fields["unit"]
        if "" in fields.values() or name in seen:
            skipped.append(f"{zone} card {number} {name}".rstrip())
            continue
        seen.add(name)
        facebook = facebook_url(card)
        if not facebook and "facebook page" in card.casefold():
            skipped.append(f"{zone} {name} Facebook link")
        rows.append(dict(zone=zone, source_url=url, listing_type=listing_type(name),
                         facebook_url=facebook, **fields))
    if not rows:
        raise ValueError("Missing or unreadable unit cards")
    return rows


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={"www.ses.nsw.gov.au"}, timeout=16, max_bytes=500000,
        expect_json=False)
    if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirect changed the requested source or filters")
    return body.decode("utf-8", "replace")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--zone", type=zone_name, choices=ZONES)
    parser.add_argument("--name", help="unit name or fragment")
    parser.add_argument("--locality", help="exact address locality")
    parser.add_argument("--postcode", help="four digits")
    parser.add_argument("--json", action="store_true")
    url = ROOT
    try:
        args = parser.parse_args(argv)
        if not any((args.name, args.locality, args.postcode, args.zone)):
            raise Invalid("Choose a zone or filter by unit name, locality or postcode")
        if any(s is not None and not plain(s) for s in (args.name, args.locality)):
            raise Invalid("Enter nonempty unit or locality text")
        if args.postcode is not None and not re.fullmatch("[0-9]{4}", args.postcode):
            raise Invalid("Enter a four-digit postcode")
        counts = {}
        results = []
        skipped = []
        for zone in (args.zone,) if args.zone else ZONES:
            url = source(zone)
            page = fetch(url)
            rows = parse(page, zone, skipped)
            counts[zone] = len(rows)
            results.extend(r for r in rows
                           if (not args.name or plain(args.name) in plain(r["unit"]))
                           and (not args.locality or plain(args.locality) == plain(r["locality"]))
                           and (not args.postcode or args.postcode == r["postcode"]))
        url = url if args.zone else ROOT
        warning = NOTICE
        if skipped:
            warning += f" Skipped {len(skipped)} invalid or duplicate items: " + ", ".join(skipped)
            if not results:
                raise ValueError("Cannot verify a match. " + warning)
        if not results:
            raise Invalid("No matching published unit address in selected zone pages")
        meta = provenance(url, OWNER, licence=CREDIT)
        meta.update(latest_data=None, partial=True, warning=warning, zone_counts=counts,
                    skipped_count=len(skipped), skipped=skipped,
                    total=sum(counts.values()), returned=len(results), paging_complete=True)
        return result_envelope(results, meta)
    except (ValueError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        prefix = {4: "network error: ", 5: "network error: ", 6: "Cannot verify SES directory: "}.get(code, "")
        return error_envelope(code, prefix + str(exc), provenance(url, OWNER, licence=CREDIT),
                              retry_after=getattr(exc, "retry_after", None))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], m["source_url"], file=sys.stderr)
    else:
        print(m["returned"], "of", m["total"], "listings across", len(m["zone_counts"]), "zone page(s)")
        print(CREDIT, m["source_url"], m["warning"], "Retrieved " + m["retrieved_at"], sep="\n")
        for r in data["results"]:
            print(r["unit"], r["listing_type"], r["zone"], r["source_url"], sep=" | ")
            print(", ".join(filter(None, (r["line1"], r["line2"], r["locality"], r["state"], r["postcode"]))))
            if r["facebook_url"]:
                print("Facebook", r["facebook_url"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
