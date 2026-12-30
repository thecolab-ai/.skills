#!/usr/bin/env python3
"""Look up NSW State forests by recreation area or highlighted facility."""
import argparse
from html import unescape
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import html
import unicodedata
import nzfetch  # noqa: E402

# HTML rel is a space-separated list of link types.
PAGING_LINK = re.compile(
    r"""\srel\s*=\s*(?:["'](?:[^"'<>]*\s)?next(?=[\s"'])|next(?=[\s>]))"""
    r"""|\shref\s*=\s*["']?[^"'<>\s]*(?:\?page=|&(?:amp;)?page=|/page/)\d""", re.I,
)

URL = "https://www.forestrycorporation.com.au/visit/forests"
OWNER = "Forestry Corporation of NSW"
CREDIT = "© State of New South Wales through Forestry Corporation"
NOTE = ("Undated recreation directory only. Highlighted icons apply to a forest, not necessarily "
        "each area. Unmarked facilities, current access and activity permissions are unknown.")
LABELS = ("Camping and picnics", "Walking track", "4WD tracks", "Designated mountain bike track",
          "Designated horse riding track", "Canoeing/Kayaking", "Waterways", "Fishing",
          "Cabins or huts available", "Fireplace", "Caravan site", "2WD access", "Picnic area",
          "Toilets", "Wheelchair access", "Lookouts", "Hunting")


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


def clean(text):
    return " ".join(unescape(re.sub("<[^>]+>", " ", text)).split())


FACILITY_ALIASES = {
    "camping": "Camping and picnics", "authorised hunting": "Hunting",
    "designated mntn bike track": "Designated mountain bike track",
    "walking tracks": "Walking track", "caravan sites": "Caravan site",
    "picnic areas": "Picnic area", "toilet": "Toilets", "lookout": "Lookouts",
    "4wd track": "4WD tracks", "fireplaces": "Fireplace",
}


def forest(card, index):
    (slug, heading), = re.findall(r'<strong><a href="forests/([^"]+)">(.*?)</a></strong>', card, re.S)
    areas, = re.findall(r'<div>Includes:(.*?)</div>', card, re.S)
    icons = re.findall(r'<i data-toggle="tooltip" data-original-title="([^"]+)" [^>]*class="([^"]+)"', card)
    if (len(icons) != len(LABELS) or {k for k, v in icons} != set(LABELS)
            or len(icons) != card.count("data-original-title=")):
        raise ValueError("Missing or changed facility icons")
    highlighted = []
    for label, style in icons:
        state = set(style.split()) & {"g-color-primary", "g-color-grey"}
        if len(state) != 1:
            raise ValueError("Unknown facility indicator")
        if "g-color-primary" in state:
            highlighted.append(label)
    marker = re.search(r'addMarker\("[^"]*"\s*,\s*"[^"]*"\s*,\s*"[^"]*"\s*,\s*(\d+)\s*\)', card)
    if (not clean(heading) or not re.fullmatch(r"[a-zA-Z0-9_-]+", slug)
            or f"showOnMap({index})" not in card or not marker or marker[1] != str(index)):
        raise ValueError(f"Unexpected forest name, link or map order at entry {index}")
    return dict(forest=clean(heading), includes=clean(areas) or None,
                highlighted=highlighted, url=f"{URL}/{slug}")


def parse(page, *, skipped=None):
    if ('<h2>State forests list</h2>' not in page or '</html>' not in page
            or PAGING_LINK.search(page) or re.search(
                r"pagination|load more|showing [0-9]+ results|service (?:temporarily )?unavailable|under maintenance",
                page, re.I)):
        raise ValueError("Incomplete, filtered or paged directory")
    intro, *cards = page.split('<div class="mb-4">')
    if not cards or "\ufffd" in intro or len(cards) != page.count('addMarker("'):
        raise ValueError("Forest and map counts differ or missing")
    rows = []
    for index, card in enumerate(cards, 1):
        try:
            if "\ufffd" in card or card.count('addMarker("') != 1 or card.count("Includes:") != 1:
                raise ValueError("Incomplete forest card")
            rows.append(forest(card, index))
        except ValueError:
            if skipped is None:
                raise
            heading = re.search(r"<strong>(.*?)</strong>", card, re.S)
            name = clean(heading[1]) if heading else ""
            skipped.append(name or f"Forest #{index}")
    if not rows:
        raise ValueError("No readable forest entries")
    if len({r["url"] for r in rows}) != len(rows):
        raise ValueError("Duplicate forests")
    return rows


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, **options)
    if not final or final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirect changed the requested source page")
    return body.decode("utf-8", "replace")


def lookup(args):
    term = plain(args.place) if args.place else ""
    if args.place is not None and not term:
        raise Invalid("Supply a place name")
    wanted = {plain(FACILITY_ALIASES.get(plain(f), f)) for f in args.facility}
    if wanted - {plain(f) for f in LABELS}:
        raise Invalid("Choose a facility from " + ", ".join(LABELS))
    page = fetch_text(URL, allowed_hosts={"www.forestrycorporation.com.au"}, timeout=20, max_bytes=1500000)
    skipped = []
    rows = parse(page, skipped=skipped)
    full_list = re.search(r'<a href="(https://www\.forestrycorporation\.com\.au/'
                          r'__data/assets/pdf_file/[\w./-]+\.pdf)">Full list of State forests</a>', page)
    full_list_url = full_list[1] if full_list else None
    matches = [r for r in rows if (term in plain(r["forest"]) or term in plain(r["includes"]))
               and wanted <= {plain(f) for f in r["highlighted"]}]
    if not matches and skipped:
        raise ValueError(f"Cannot rule out matches. Skipped {len(skipped)}: " + ", ".join(skipped))
    if not matches:
        raise Invalid("No matching recreation directory entry. Facilities and access unknown."
                      + (f" Full list of State forests (PDF) {full_list_url}" if full_list_url else ""))
    meta = provenance(URL, OWNER, licence=CREDIT)
    meta.update(listed=len(rows) + len(skipped), returned=len(matches), total_matches=len(matches),
                skipped_count=len(skipped), skipped=skipped, full_list_url=full_list_url,
                paging_complete=True, partial_coverage=True, notice=NOTE, updated_at=None)
    return result_envelope(matches, meta)

def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--place", help="substring of forest or recreation area name")
    parser.add_argument("--facility", action="append", default=[], help="require each named icon from " + ", ".join(LABELS))
    parser.add_argument("--json", action="store_true")
    try:
        data = lookup(parser.parse_args(argv))
    except Invalid as exc:
        data = error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        data = error_envelope(code, f"Source unavailable. {exc}", provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        data = error_envelope(6, f"Unusable forest directory. {exc}", provenance(URL, OWNER))
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, meta["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, URL, "retrieved", meta["retrieved_at"], CREDIT)
        print(f"{meta['returned']} of {meta['listed']} forests.", meta["notice"])
        if meta["skipped"]:
            print("Skipped", meta["skipped_count"], ", ".join(meta["skipped"]))
        if meta["full_list_url"]:
            print("Full list of State forests (PDF)", meta["full_list_url"])
        for row in data["results"]:
            print(row["forest"], row["includes"] or "Areas unspecified", row["url"], sep=" | ")
            print("Highlighted", ", ".join(row["highlighted"]) or "none shown")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
