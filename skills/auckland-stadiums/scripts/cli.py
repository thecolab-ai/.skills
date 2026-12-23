#!/usr/bin/env python3
"""Read Auckland Stadiums event listings by title or venue."""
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

ROOT = "https://www.aucklandstadiums.co.nz"
URL = ROOT + "/whats-on"
OWNER = "Auckland Stadiums"
LICENCE = "© Tātaki Auckland Unlimited. No commercial exploitation. See operator terms in SKILL.md."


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


def dates(label):
    first, separator, last = label.partition(" - ")
    end = datetime.strptime(last if separator else first, "%d %B %Y").date()
    if separator:
        # The site elides repeated month and year on the left.
        first = " ".join(first.split() + last.split()[len(first.split()):])
    start = datetime.strptime(first, "%d %B %Y").date()
    if start > end:
        raise ValueError("Reversed dates")
    return start.isoformat(), end.isoformat()


def parse(page):
    if page.count("</html>") != 1 or "\ufffd" in page:
        raise ValueError("Incomplete page")
    page = re.sub(r"<(script|style|svg)\b.*?</\1>", "", page, flags=re.S | re.I)
    if re.search(r"""pagination|pager\b|load[- ]more|rel=['"]next|[?&]page=|next page""", page, re.I):
        raise ValueError("Unexpected pagination")
    block, = re.findall(r'<section class="tile-block">(.*?)</section>', page, re.S)
    heading, = re.findall(r"<h2[^>]*>(.*?)</h2>", block, re.S)
    cards = re.findall(r'<article class="([^"]*)">(.*?)</article>', block, re.S)
    if text(heading) != "What's On" or len(cards) != block.count("<article"):
        raise ValueError("Unrecognised section")
    rows = []
    for kind, card in cards:
        link, = re.findall(r'href="([^"]*)"', card)
        if kind == "new-tile false" and link.startswith("/visitor-info/") and "event-date" not in card:
            continue  # Membership promotion
        if kind != "new-tile new-tile-event" or not re.fullmatch(r"/event/[a-z0-9-]+", link):
            raise ValueError("Unknown listing")
        label, = re.findall(r'<p class="event-date">(.*?)</p>', card, re.S)
        title, = re.findall(r'<h5>(.*?)</h5>', card, re.S)
        venue, = re.findall(r'<p class="location">(.*?)</p>', card, re.S)
        label, title, venue = map(text, (label, title, venue))
        if not title or not venue or text(card) != " ".join((label, title, venue)):
            raise ValueError("Missing or unexpected event details")
        start, end = dates(label)
        rows.append(dict(title=title, venue=venue, dates=label, start=start, end=end, url=ROOT + link))
    count = len(rows)
    if not count or count != len({row["url"] for row in rows}) or count != page.count('href="/event/'):
        raise ValueError("Missing or duplicate events")
    return rows


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("query", nargs="?", help="part of a title or venue")
    parser.add_argument("--json", action="store_true")

    def meta():
        return provenance(URL, OWNER, licence=LICENCE)

    try:
        args = parser.parse_args(argv)
        query = normalise(args.query or "")
        if args.query is not None and not query:
            raise InputError("Supply a non-empty title or venue fragment")
        page = nzfetch.fetch_text(URL, allowed_hosts={"www.aucklandstadiums.co.nz"},
                                  timeout=15, max_bytes=1_000_000)
        rows = parse(page)
        selected = [r for r in rows if any(query in normalise(r[k]) for k in ("title", "venue"))]
        if not selected:
            raise InputError("No matching title or venue in the published listings")
        today = datetime.now(NZ).date().isoformat()
        warnings = ["Page update unknown. Ranges may cover a season or recurring event. "
                    "Check event links for actual sessions and changes."]
        for row in selected:
            if row["end"] < today:
                warnings.append("Past listing. Current status unknown for " + row["url"])
        return result_envelope(selected, dict(meta(), total=len(selected), listed=len(rows),
                                              latest_data=None, timezone="Pacific/Auckland",
                                              paging_complete=True, warnings=warnings))
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta(), retry_after=exc.retry_after)
    except ValueError:
        return error_envelope(6, "Cannot verify event cards, dates or pagination. Check What's On.", meta())


def main(argv):
    result = lookup(argv)
    error = result.get("error")
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        info = result["meta"]
        print("{publisher} | {source_url} | retrieved {retrieved_at}".format(**info))
        print("{total} of {listed} listings | Pacific/Auckland | {licence}".format(**info))
        for warning in info["warnings"]:
            print(warning)
        for row in result["results"]:
            print(row["dates"], row["title"], row["venue"], row["url"], sep=" | ")
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
