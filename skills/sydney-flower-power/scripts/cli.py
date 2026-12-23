#!/usr/bin/env python3
"""Read regular NSW Flower Power garden centre and landscape hours."""
import argparse
import html
import json
import re
import sys
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://www.flowerpower.com.au"
URL = ROOT + "/storelocator/"
STORES = {"Ashtonfield", "Enfield", "Glenhaven", "Mascot", "Milperra", "Mount Annan",
          "Penrith", "Prospect", "Taren Point", "Terrey Hills", "Warriewood"}
TIME = r"(?:1[0-2]|[1-9])(?::[0-5]\d)?[ap]m"
HOURS = TIME + r" [–-] " + TIME
NOTE = ("Regular hours in Australia/Sydney. No schedule update date. Holiday exceptions, "
        "current opening and hours of any other businesses are unknown.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def require(value, message):
    if not value:
        raise ValueError(message)


def plain(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def field(pattern, body):
    values = re.findall(pattern, body, re.S)
    require(len(values) == 1, "Changed store card")
    return plain(values[0])


def card(name, body):
    path = field(r'href="(/storelocator/[a-z-]+)">View Store</a>', body)
    require(path == "/storelocator/" + name.lower().replace(" ", "-") + "-garden-centre-stores",
            "Wrong branch link")
    street = field(r'<div class="store-address">(.*?)<br\s*/?>', body)
    locality = field(r'<div class="store-address">.*?<br\s*/?>(.*?)</div>', body)
    location = re.fullmatch(r"([^,]+), New South Wales (2\d{3})", locality)
    require(street and location, "Missing NSW address")
    schedule = field(r'<div class="store-schedule">(.*?)<div class="store-phone">', body)
    times = re.fullmatch(r"(Open 7 days) Garden Centre: (" + HOURS + r")(?: Landscape: (" + HOURS + r"))?", schedule)
    require(times, "Unexpected schedule or special notice at " + name)
    require(times[3] or name == "Ashtonfield", "Missing landscape hours at " + name)
    return dict(name=name, address=street + ", " + locality, suburb=location[1],
                postcode=location[2], days=times[1], garden_centre=times[2],
                landscape=times[3], url=ROOT + path)


def lookup(args):
    page = nzfetch.fetch_text(URL, allowed_hosts={"www.flowerpower.com.au"}, timeout=12, max_bytes=1_000_000)
    require("</html>" in page and "\ufffd" not in page and not re.search(r"""rel=['"]next['"]""", page),
            "Unexpected or incomplete store directory")
    page = re.sub(r"<(script|style)\b[^>]*>.*?</\1>", "", page, flags=re.I | re.S)
    require(page.count('<h2 class="store-list-heading">Store Locations</h2>') == 1, "Missing store list")
    parts = page.split('<div class="store-name">')[1:]
    require(len(parts) == page.count(">View Store</a>") == page.count('class="store-schedule"') == len(STORES),
            "Changed number of store cards")
    rows = []
    for part in parts:
        name, _, body = part.partition("</div>")
        rows.append(card(plain(name), body))
    require({r["name"] for r in rows} == STORES, "Unexpected or duplicate store")
    if args.query:
        rows = [r for r in rows if args.query in (r["name"].casefold(), r["suburb"].casefold(), r["postcode"])]
    if not rows:
        raise InputError("No matching branch, suburb or postcode. Omit the query to list all.")
    return rows, dict(total=len(rows), directory_total=len(parts), latest_data=None,
                      paging_complete=True, timezone="Australia/Sydney", note=NOTE)


def render(doc):
    meta = doc["meta"]
    print(f"Flower Power • {URL} • retrieved {meta['retrieved_at']}")
    print(f"{meta['total']} of {meta['directory_total']} • {NOTE}")
    for row in doc["results"]:
        print(row["name"], row["address"], row["url"], sep=" • ")
        print(f"  {row['days']} • Garden Centre {row['garden_centre']} • Landscape {row['landscape'] or 'unknown'}")


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("query", nargs="?", default=None, help="Branch, suburb or postcode")
    parser.add_argument("--json", action="store_true")
    retry = None

    def metadata():
        return provenance(URL, "Flower Power", licence="© Flower Power PTY LTD. Personal non-commercial use only.")

    try:
        args = parser.parse_args(argv)
        if args.query is not None and not args.query.strip():
            raise InputError("Enter a non-empty branch name or address")
        args.query = (args.query or "").strip().casefold()
        rows, info = lookup(args)
        code = 0
        doc = result_envelope(rows, dict(metadata(), **info))
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        retry = exc.retry_after
        if isinstance(exc, nzfetch.Blocked):
            code, message = 4, f"network error: blocked, try a home connection: {exc}"
        elif isinstance(exc, (nzfetch.UnexpectedReply, nzfetch.ResponseTooLarge)):
            code, message = 6, f"Invalid reply: {exc}"
        else:
            code, message = 5, f"network error: {exc}"
    except ValueError as exc:
        code, message = 6, f"Unexpected Flower Power page: {exc}"
    if code:
        doc = error_envelope(code, message, metadata(), retry_after=retry)
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif code:
        print(f"Error: {message} ({URL})", file=sys.stderr)
    else:
        render(doc)
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
