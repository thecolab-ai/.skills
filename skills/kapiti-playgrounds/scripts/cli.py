#!/usr/bin/env python3
"""Find playgrounds in the Kāpiti Coast District Council directory."""
import argparse
import json
import sys
import unicodedata
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

SOURCE = "https://www.kapiticoast.govt.nz/explore-kapiti/recreation/parks-and-reserves/parks/"
OWNER = "Kāpiti Coast District Council"
LICENCE = "Council copyright, see https://www.kapiticoast.govt.nz/legal-notices/copyright-and-conditions-of-use/"
CAVEAT = "Update date unknown. Directory tags only. Unlisted amenities and current availability are unknown."


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


class Directory(HTMLParser):
    """Check the council's filter controls independently against the listing cards."""

    def __init__(self):
        super().__init__()
        self.options = {"tag": set(), "category": set()}
        self.rows = []
        self.stack = []
        self.finished = False
        self.card = None
        self.title = False

    def handle_starttag(self, tag, attrs):
        at = dict(attrs)
        classes = (at.get("class") or "").split()
        if tag == "div" and "fsl-root" in classes:
            if self.stack or self.finished:
                raise ValueError("Multiple directory blocks")
            self.stack.append("root")
            return
        if not self.stack:
            return
        if "pagination" in classes or at.get("rel") == "next":
            raise ValueError("Unexpected paging on directory")
        if tag == "div":
            role = next((c for c in classes if c in ("tag", "category", "fsl-item", "loc")), "")
            self.stack.append(role)
            if role == "fsl-item":
                if self.card is not None:
                    raise ValueError("Unclosed playground card")
                tags = json.loads(at["data-tags"])
                if not isinstance(tags, list) or not tags or not all(isinstance(t, str) and t.strip() for t in tags):
                    raise ValueError("Invalid amenity list")
                self.card = dict(location=at["data-category"], amenities=tags, name="", address="")
        elif tag == "option" and at.get("value"):
            self.options[self.stack[-1]].add(at["value"])
        elif tag == "a" and "fsl-title" in classes:
            if self.card is None or self.title or "url" in self.card:
                raise ValueError("Misplaced playground link")
            url = urljoin(SOURCE, at["href"])
            if not url.startswith(SOURCE) or url == SOURCE:
                raise ValueError("Unexpected playground link")
            self.card["url"] = url
            self.title = True

    def handle_data(self, data):
        if self.card is not None:
            if self.title:
                self.card["name"] += data
            elif self.stack[-1] == "loc":
                self.card["address"] += data

    def handle_endtag(self, tag):
        if tag == "a":
            self.title = False
        if tag != "div" or not self.stack:
            return
        role = self.stack.pop()
        if role == "fsl-item":
            for key in ("name", "address", "location", "url"):
                self.card[key] = " ".join(self.card[key].split())
                if not self.card[key]:
                    raise ValueError(f"Missing playground {key}")
            self.rows.append(self.card)
            self.card = None
        elif role == "root":
            self.finished = True


def parse(page):
    directory = Directory()
    directory.feed(page)
    directory.close()
    rows = directory.rows
    if not directory.finished or not rows or "</html>" not in page.lower():
        raise ValueError("Missing or incomplete playground directory")
    if len(rows) != len({r["url"] for r in rows}) or len(rows) != page.count('class="fsl-title"'):
        raise ValueError("Incomplete or duplicated playground links")
    if directory.options["tag"] != {a for r in rows for a in r["amenities"]} or (
            directory.options["category"] != {r["location"] for r in rows}):
        raise ValueError("Directory filters disagree with playground listings")
    return rows


def normal(text):
    return "".join(c for c in unicodedata.normalize("NFD", text.casefold()) if c.isalnum())


def choose(term, options, field):
    matches = [v for v in options if normal(v) == normal(term)]
    if not normal(term) or len(matches) != 1:
        raise InputError(f"Unknown {field}. Choose from {', '.join(sorted(options))}")
    return matches[0]


def search(args, meta):
    if not (1 <= args.limit <= 10) or args.offset < 0:
        raise InputError("Use a limit of 1–10 and a non-negative offset")
    if args.location is None and args.name is None and not args.amenity:
        raise InputError("Specify --location, --name or --amenity")
    page = nzfetch.fetch_text(SOURCE, timeout=12, max_bytes=2_000_000, allowed_hosts={"www.kapiticoast.govt.nz"})
    rows = parse(page)
    places = {row["location"] for row in rows}
    amenities = {tag for row in rows for tag in row["amenities"]}
    location = choose(args.location, places, "location") if args.location is not None else None
    tags = {choose(value, amenities, "amenity") for value in args.amenity}
    if args.name is not None:
        query = normal(args.name)
        rows = [r for r in rows if query and query in normal(r["name"])]
        if not rows:
            raise InputError("Unknown playground name")
    matches = [r for r in rows if (not location or location == r["location"]) and tags.issubset(r["amenities"])]
    if not matches:
        raise InputError("No directory cards match all selected filters. Availability is unknown.")
    if args.offset >= len(matches):
        raise InputError(f"Offset outside {len(matches)} matches")
    result = matches[args.offset:args.offset + args.limit]
    meta.update(total_matches=len(matches), returned=len(result), offset=args.offset,
                paging_complete=args.offset + len(result) == len(matches), update_date_known=False, note=CAVEAT)
    return result_envelope(result, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__)
    find = parser.add_subparsers(required=True).add_parser("find", help="filter playground listings")
    find.add_argument("--location", help="exact suburb, macrons optional")
    find.add_argument("--name", help="part of a playground name")
    find.add_argument("--amenity", action="append", default=[], help="exact tag, repeat to require all")
    find.add_argument("--limit", type=int, default=5, help="1–10 matches")
    find.add_argument("--offset", type=int, default=0, help="skip this many matches")
    find.add_argument("--json", action="store_true")
    meta = provenance(SOURCE, OWNER, licence=LICENCE)
    try:
        result = search(parser.parse_args(argv), meta)
    except (ValueError, KeyError, TypeError, AttributeError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        message = str(exc)
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message = f"network error: {exc}"
        elif code == 6:
            message = f"Cannot read playground directory: {exc}"
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, meta, retry_after=getattr(exc, "retry_after", None))))
        else:
            print(message, file=sys.stderr)
        return code
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    else:
        print(f"Showing {meta['offset']+1}–{meta['offset']+meta['returned']} of {meta['total_matches']} matches")
        for r in result["results"]:
            print(f"{r['name']} ({r['location']}) | {r['address']} | {', '.join(r['amenities'])}\n{r['url']}")
        print(CAVEAT, OWNER, SOURCE, meta["retrieved_at"], sep="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
