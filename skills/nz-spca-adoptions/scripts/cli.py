#!/usr/bin/env python3
"""Read one page of SPCA New Zealand adoption profiles or list centre filters."""
import argparse
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOME = "https://www.spca.nz"
SOURCE = HOME + "/adopt"
RIGHTS = "© RNZSPCA or its licensors. Personal, informational and non-commercial use only."
NOTE = ("Profiles can represent groups. Some kittens are unlisted. "
        "Listing dates and current availability are unknown.")
PAGE_SIZE = 40


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def arguments(argv):
    p = Parser(description=__doc__, allow_abbrev=False)
    p.add_argument("--centres", action="store_true", help="show current centre names and filter codes")
    p.add_argument("--centre", default="all", help="code from --centres")
    p.add_argument("--species", default="all", choices=("all", "cats", "dogs", "small-animals", "farm-animals"))
    p.add_argument("--page", type=int, default=1, help="result page, starting at 1")
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    if not re.fullmatch(r"[a-z0-9-]{1,80}", args.centre):
        p.error("Expected a centre code from --centres")
    if not 1 <= args.page <= 1000:
        p.error("Page must be between 1 and 1000")
    if args.centres and (args.page != 1 or args.centre != "all" or args.species != "all"):
        p.error("Use --centres without filters or page")
    return args


def extract(pattern, body, label):
    match = re.search(pattern, body, re.S)
    if not match:
        raise ValueError(f"Missing or changed {label}")
    return match.group(1)


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def options(body, name, wanted):
    select = extract(r'<select [^>]*name="' + name + r'">(.*?)</select>', body, name)
    pairs = re.findall(r'<option [^>]*value="([a-z0-9-]+)"( selected)?>(.*?)</option>', select, re.S)
    lookup = {code: text(title) for code, _, title in pairs}
    if (len(pairs) != select.count("<option ") or len(pairs) != len(lookup)
            or "all" not in lookup or len(lookup) < 2 or not all(lookup.values())):
        raise ValueError(f"Invalid {name} list")
    if wanted not in lookup:
        raise InvalidInput(f"Unknown {name} filter, check --centres and --help")
    if [code for code, selected, _ in pairs if selected] != [wanted]:
        raise ValueError(f"SPCA did not select the requested {name} filter")
    return lookup


def parse_card(card):
    path = extract(r'<a class="card-link card-link--adopt" href="(/adopt/animal/\d+/[^"?]+)(?:\?[^"]*)?">',
                   card, "profile URL")
    row = {"id": path.split("/")[3], "url": HOME + path}
    for key, label in (("name", "card-title js-animal-title"),
                       ("sex_and_breed", "card-subtitle card-subtitle--gender-breed"),
                       ("age", "card-subtitle--age"), ("location", "card-subtitle--centre")):
        row[key] = text(extract(r'<h[34] class="' + label + r'">(.*?)</h[34]>', card, label)) or None
    if not row["name"] or not row["location"]:
        raise ValueError("Unnamed profile or missing location")
    return row


def parse_page(body, args, meta):
    if "</html>" not in body:
        raise ValueError("Incomplete adoption page")
    centres = options(body, "centres", args.centre)
    if args.centres:
        rows = [{"code": key, "name": name} for key, name in centres.items() if key != "all"]
        meta.update(total=len(rows), returned=len(rows), complete=True)
        return result_envelope(rows, meta)
    species = options(body, "species", args.species)
    pager = extract(r'<section class="[^"]*js-adopt-pagination[^"]*">(.*?)</section>', body, "paging controls")
    if pager.strip():
        active = extract(r'<li class="pagination-item item active">\s*<a [^>]+data-href="(\d+)"', pager, "active page")
        if int(active) != args.page:
            raise ValueError("SPCA returned a different page")
        next_item = extract(r'<li class="pagination-item item next(.*?)</li>', pager, "next page control")
        finished = next_item.startswith(' disabled"')
        target = extract(r'data-href="(\d+)"', next_item, "next page number")
        if int(target) != (args.page if finished else args.page + 1):
            raise ValueError("Inconsistent next page")
    elif args.page == 1 and 'js-adopt-pagination hidden"' in body:
        finished = True
    else:
        raise ValueError("Unrecognised pagination or unavailable page")
    if "can't find any animals with your search criteria" in text(body):
        raise InvalidInput("SPCA has no listed profiles for these filters")
    listing = extract(r'<ul class="card-items grid-row js-animal-list1">(.*?)</ul>', body, "profile list")
    cards = re.findall(r'<li class="card-item card-item--adopt [^"]*">(.*?)</li>', listing, re.S)
    rows = [parse_card(card) for card in cards]
    if (not rows or len(rows) != listing.count("<li ") or len(rows) != body.count('href="/adopt/animal/')
            or len(rows) > PAGE_SIZE or (not finished and len(rows) != PAGE_SIZE)
            or len({r["id"] for r in rows}) != len(rows)):
        raise ValueError("Missing, duplicate or incomplete SPCA listings")
    meta.update(centre=centres[args.centre], species=species[args.species], page=args.page, note=NOTE,
                returned=len(rows), total=(args.page - 1) * PAGE_SIZE + len(rows) if finished else None,
                complete=finished, next_page=None if finished else args.page + 1)
    return result_envelope(rows, meta)


def run(argv):
    meta = provenance(SOURCE, "RNZSPCA", licence=RIGHTS)
    meta["listing_date"] = None
    try:
        args = arguments(argv)
        params = {"centres": args.centre, "species": args.species, "pageNum": args.page}
        query = urlencode({key: value for key, value in params.items() if value not in ("all", 1)})
        if query:
            meta["source_url"] += "?" + query
        body = nzfetch.fetch_text(meta["source_url"], timeout=12, allowed_hosts={"www.spca.nz"}, max_bytes=1_000_000)
        return parse_page(body, args, meta)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.Blocked as exc:
        return error_envelope(4, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (nzfetch.UnexpectedReply, ValueError) as exc:
        return error_envelope(6, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(5, f"network error: {exc}", meta, retry_after=exc.retry_after)


def main(argv):
    payload = run(argv)
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], file=sys.stderr)
    else:
        m = payload["meta"]
        print(f"{RIGHTS}\n{m['source_url']} • retrieved {m['retrieved_at']} • update date unknown")
        if "page" in m:
            print(f"Page {m['page']} • {m['returned']} profiles • {NOTE}")
        for row in payload["results"]:
            if "code" in row:
                print(f"{row['code']} • {row['name']}")
            else:
                print(f"{row['name']} • {row['sex_and_breed'] or 'unknown'} • {row['age'] or 'age unknown'}"
                      f" • {row['location']}\n{row['url']}")
        print(f"Last page • total {m['total']}" if m["complete"] else f"Total unknown • next --page {m['next_page']}")
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
