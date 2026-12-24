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


def parse(page):
    if ('<h2>State forests list</h2>' not in page or '</html>' not in page or '\ufffd' in page
            or re.search(r'pagination|rel="next"|load more', page, re.I)):
        raise ValueError("Incomplete or paged directory")
    cards = page.split('<div class="mb-4">')[1:]
    if not cards or len(cards) != page.count('addMarker("') or len(cards) != page.count('Includes:'):
        raise ValueError("Forest and map counts differ or missing")
    rows = []
    for index, card in enumerate(cards, 1):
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
        if (not clean(heading) or not re.fullmatch(r"[a-zA-Z0-9_-]+", slug)
                or f"showOnMap({index})" not in card):
            raise ValueError(f"Unexpected forest name, link or map order at entry {index}")
        rows.append(dict(forest=clean(heading), includes=clean(areas) or None,
                         highlighted=highlighted, url=f"{URL}/{slug}"))
    if len({r["url"] for r in rows}) != len(rows):
        raise ValueError("Duplicate forests")
    return rows


def lookup(args):
    term = plain(args.place) if args.place else ""
    if args.place is not None and not term:
        raise Invalid("Supply a place name")
    wanted = {plain(f) for f in args.facility}
    if wanted - {plain(f) for f in LABELS}:
        raise Invalid("Choose a facility from " + ", ".join(LABELS))
    page = nzfetch.fetch_text(URL, allowed_hosts={"www.forestrycorporation.com.au"}, timeout=20, max_bytes=1500000)
    rows = parse(page)
    matches = [r for r in rows if (term in plain(r["forest"]) or term in plain(r["includes"]))
               and wanted <= {plain(f) for f in r["highlighted"]}]
    if not matches:
        raise Invalid("No matching directory entry. Facilities and access unknown.")
    meta = provenance(URL, OWNER, licence=CREDIT)
    meta.update(listed=len(rows), returned=len(matches), total_matches=len(matches),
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
        print(f"{meta['returned']} of {meta['listed']} forests.", NOTE)
        for row in data["results"]:
            print(row["forest"], row["includes"] or "Areas unspecified", row["url"], sep=" | ")
            print("Highlighted", ", ".join(row["highlighted"]) or "none shown")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
