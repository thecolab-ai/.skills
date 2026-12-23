#!/usr/bin/env python3
"""Read Cycling New Zealand's 2027 MTB or RTX affiliated club directory."""
import argparse
import html
import json
import re
import sys
import unicodedata
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

HOST = "www.cyclingnewzealand.nz"
BASE = "https://www.cyclingnewzealand.nz/"
# Region headings vary by discipline. Check the full order to avoid assigning
# clubs to the previous region if a heading changes or goes missing.
REGIONS = {
    "mtb": ("NATIONWIDE", "NORTHLAND", "AUCKLAND", "WAIKATO", "BAY OF PLENTY",
            "HAWKE'S BAY/GISBORNE", "TARANAKI", "MANAWATU-WHANGANUI", "WELLINGTON",
            "NELSON/TASMAN", "MARLBOROUGH", "WEST COAST", "CANTERBURY", "OTAGO"),
    "rtx": ("NATIONWIDE", "NORTHLAND", "AUCKLAND", "WAIKATO - BAY OF PLENTY", "EAST COAST N.I.",
            "WEST COAST N.I.", "WELLINGTON", "TASMAN", "CANTERBURY", "MID-SOUTH CANTERBURY",
            "OTAGO", "SOUTHLAND"),
}
WARNING = "2027 directory only. Completeness, current membership and external links unverified."


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fold(text):
    return "".join(c for c in unicodedata.normalize("NFD", text.casefold()) if not unicodedata.combining(c))


def club_link(attrs):
    if not attrs.strip():
        return None
    match = re.search(r'\bhref="([^"]+)"', attrs)
    if not match:
        raise ValueError("Unrecognised club link")
    url = urlsplit(html.unescape(match[1]).strip())
    if url.scheme not in ("http", "https") or not url.hostname or url.username is not None:
        raise ValueError("Unexpected club URL")
    # Keep only the public page selector, stripping tracking parameters.
    query = [(k, v) for k, v in parse_qsl(url.query) if k == "sk"]
    return url._replace(query=urlencode(query)).geturl()


def parse(page, code):
    heading = f"<strong>2027 Affiliated {code.upper()} Clubs</strong>"
    if (page.count(heading) != 1 or "</html>" not in page or "STAY IN THE LOOP" not in page
            or "\ufffd" in page or re.search(r'rel="next"|>Load more<', page, re.I)):
        raise ValueError("Changed, incomplete or paginated club directory")
    parts = re.split(r'<h3 class="heading"><strong>([^<]+)</strong></h3>', page)
    regions = tuple(html.unescape(s).strip() for s in parts[1::2])
    if regions != REGIONS[code]:
        raise ValueError("Unrecognised or missing regional sections")
    clubs = []
    for region, section in zip(regions, parts[2::2]):
        cards = section.split('<div class="grid-gallery__item-container ')[1:]
        for card in cards:
            names = re.findall(r'<span class="grid-gallery__item-title"[^>]*>([^<]+)</span>', card)
            links = re.findall(r'<a ([^>]*)class="grid-gallery__item-link">', card)
            if len(names) != 1 or len(links) != 1 or not (name := html.unescape(names[0]).strip()):
                raise ValueError("Incomplete club card")
            clubs.append(dict(name=name, region=region, club_url=club_link(links[0])))
    if (not clubs or len(clubs) != page.count('class="grid-gallery__item-title"')
            or len(clubs) != page.count('class="grid-gallery__item-link"')
            or len(clubs) != len({(c["region"], c["name"]) for c in clubs})):
        raise ValueError("Empty, duplicate or incomplete club listings")
    return clubs


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("code", choices=REGIONS, metavar="code", help="mtb or rtx")
    parser.add_argument("--region", help="substring of source region")
    parser.add_argument("--name", help="substring of club name")
    parser.add_argument("--json", action="store_true")
    url = BASE
    try:
        args = parser.parse_args(argv)
        filters = {key: fold(value.strip()) for key, value in vars(args).items()
                   if key in ("region", "name") and value is not None}
        if any(not value for value in filters.values()):
            raise Invalid("Supply non-empty filters")
        url = BASE + f"2027-{args.code}-clubs/"
        page = nzfetch.fetch_text(url, allowed_hosts=[HOST], timeout=10, max_bytes=2_000_000)
        clubs = parse(page, args.code)
        rows = [r for r in clubs if all(term in fold(r[key]) for key, term in filters.items())]
        if not rows:
            raise Invalid("No matching club listed. Membership and coverage unknown.")
        meta = provenance(url, "Cycling New Zealand", latest_data="2027")
        note = WARNING
        if datetime.now(NZ).year > 2027:
            note = "Historical edition. " + note
        meta.update(code=args.code.upper(), listed=len(clubs), matches=len(rows), warning=note,
                    paging_complete=True, partial=True, update_date=None)
        result = result_envelope(rows, meta)
    except (ValueError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        msg = ("network error: " if code in (4, 5) else "") + str(exc)
        result = error_envelope(code, msg, provenance(url, "Cycling New Zealand"),
                                retry_after=getattr(exc, "retry_after", None))

    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], url, file=sys.stderr)
    else:
        print(f"Cycling New Zealand | {url} | retrieved {meta['retrieved_at']}")
        print(f"{len(rows)} matches out of {len(clubs)} listed | {note}")
        for row in rows:
            print(f"{row['region']}  {row['name']}  {row['club_url'] or 'link unknown'}")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
