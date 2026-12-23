#!/usr/bin/env python3
"""Read Auckland Art Gallery Toi o Tāmaki's event and exhibition cards."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ

ROOT = "https://www.aucklandartgallery.com"
OWNER = "Tātaki Auckland Unlimited"
LICENCE = "© Tātaki Auckland Unlimited. No commercial exploitation. https://www.aucklandartgallery.com/terms-of-use"
FILTERS = {"events": "Upcoming", "exhibitions": "Current"}
PAGE_SIZE = 12
MAX_PAGES = 10


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def normalise(value):
    return "".join(c for c in unicodedata.normalize("NFD", value.casefold().strip())
                   if not unicodedata.combining(c))


def parse_card(link, body, kind, number):
    if not re.fullmatch(fr"/visit/{kind}/[a-z0-9-]+", link):
        raise ValueError("Unexpected detail URL")
    title, = re.findall(r"<h5\b[^>]*>(.*?)</h5>", body, re.S)
    categories = [text(s) for s in re.findall(r'<div class="inline rounded-full border[^"]*">(.*?)</div>', body, re.S)]
    dates, admission, action = [text(s) for s in re.findall(r"<p\b[^>]*>(.*?)</p>", body, re.S)]
    if not text(title) or not categories or not all(categories) or not admission or action != "Learn more":
        raise ValueError("Incomplete listing card")
    start, _, end = dates.partition(" - ")
    first = datetime.strptime(start, "%d %b %Y").date()
    last = datetime.strptime(end or start, "%d %b %Y").date()
    if last < first:
        raise ValueError("Reversed dates")
    return dict(title=text(title), categories=categories, dates=dates, start=first.isoformat(),
                end=last.isoformat(), admission=admission, url=ROOT + link, page=number)


def parse_page(page, kind, number):
    if page.count("</html>") != 1:
        raise ValueError("Incomplete gallery page")
    page = re.sub(r"<(script|style)\b.*?</\1>", "", page, flags=re.S | re.I)
    active = re.findall(r'<button [^>]*class="[^"]*\bunderline\b[^"]*">(Upcoming|Current|Past)</button>', page)
    if active != [FILTERS[kind]]:
        raise ValueError("Unexpected active filter")
    count, = re.findall(fr">All {kind} \((\d+)\)</h5>", page)
    total = int(count)
    if not 0 < total <= MAX_PAGES * PAGE_SIZE:
        raise ValueError("Missing or excessive listings")
    current = re.findall(r'aria-label="Page (\d+)" aria-current="page"', page)
    if (total > PAGE_SIZE or current) and current != [str(number)]:
        raise ValueError("Unexpected page number")
    cards = re.findall(r'<a class="group block" href="([^"]+)"[^>]*>(.*?)</a>', page, re.S)
    if len(cards) != min(PAGE_SIZE, total - (number - 1) * PAGE_SIZE):
        raise ValueError("Incomplete listing page")
    return total, [parse_card(link, body, kind, number) for link, body in cards]


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("kind", choices=FILTERS)
    parser.add_argument("query", nargs="?", help="part of a title or category")
    parser.add_argument("--free", action="store_true", help="only cards with the exact label Free")
    parser.add_argument("--json", action="store_true")
    url = ROOT + "/visit/events"

    def meta():
        return provenance(url, OWNER, licence=LICENCE)

    try:
        args = parser.parse_args(argv)
        query = normalise(args.query or "")
        if args.query is not None and not query:
            raise InputError("Supply a non-empty title or category fragment")
        base = ROOT + "/visit/" + args.kind
        rows, sources = [], []
        total = None
        while total is None or len(rows) < total:
            number = len(sources) + 1
            url = base if number == 1 else f"{base}?page={number}"
            page = nzfetch.fetch_text(url, allowed_hosts={"www.aucklandartgallery.com"},
                                      timeout=15, max_bytes=1_500_000)
            sources.append(dict(url=url, retrieved_at=meta()["retrieved_at"]))
            count, batch = parse_page(page, args.kind, number)
            if total is not None and count != total:
                raise ValueError("Page totals changed")
            total = count
            rows.extend(batch)
        if len(set(r["url"] for r in rows)) != total:
            raise ValueError("Duplicate listings")
        url = base
        selected = [r for r in rows if (not args.free or r["admission"] == "Free")
                    and any(query in normalise(field) for field in [r["title"], *r["categories"]])]
        if not selected:
            raise InputError("No matching cards in the gallery listing. Check query or --free.")
        today = datetime.now(NZ).date().isoformat()
        warnings = ["Page update unknown. A date span does not confirm daily sessions, opening or availability."]
        for row in selected:
            if row["end"] < today or (args.kind == "exhibitions" and row["start"] > today):
                warnings.append("Dates conflict with the gallery filter. Current status unknown: " + row["url"])
        return result_envelope(selected, dict(meta(), total=len(selected), listed=total, source_pages=sources,
                                             section=FILTERS[args.kind] + " " + args.kind, paging_complete=True,
                                             latest_data=None, timezone="Pacific/Auckland", currency="NZD",
                                             warnings=warnings))
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta(), retry_after=exc.retry_after)
    except ValueError:
        return error_envelope(6, "Unable to verify gallery dates, cards or pagination. Check the listing.", meta())


def main(argv):
    result = lookup(argv)
    error = result.get("error")
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        info = result["meta"]
        print("© {publisher} | {source_url} | retrieved {retrieved_at}".format(**info))
        print("{section} | {total} of {listed} | Pacific/Auckland | NZD".format(**info))
        for warning in info["warnings"]:
            print(warning)
        for row in result["results"]:
            print(row["title"], ", ".join(row["categories"]), row["dates"], row["admission"], sep=" | ")
            print(row["url"])
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
