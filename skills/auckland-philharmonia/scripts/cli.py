#!/usr/bin/env python3
"""Read Auckland Philharmonia's main performance calendar."""
import unicodedata
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import time

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402
from nztime import NZ

ROOT = "https://aucklandphil.nz"
URL = ROOT + "/experience-akl-phil/whats-on/"
OWNER = "Auckland Philharmonia"
LICENCE = "© Auckland Philharmonia. All rights reserved."


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def normalise(value):
    return plain(value)


def fields(card, tag, name):
    pattern = rf'<{tag}\b[^>]*class="[^"]*\bconcert-{name}\b[^"]*"[^>]*>(.*?)</{tag}>'
    return [text(match) for match in re.findall(pattern, card, re.S)]


LOGO_DAMAGE = ("<svg#Layer_1> not closed before </div> in <div#code_block-117-15>",)  # in every page footer


def parse(page, number):
    if page.count("</html>") != 1 or "\ufffd" in page:
        raise ValueError("Incomplete page")
    source = page
    page = re.sub(r"<!--.*?-->|<(script|style|svg|template)\b.*?</\1>", "", page, flags=re.S | re.I)
    title, = re.findall("<title>(.*?)</title>", page, re.S)
    suffix = f"Page {number} - " if number > 1 else ""
    if text(title) != f"What's On - {suffix}{OWNER}":
        raise ValueError("Unexpected calendar page")
    _, listing = page.split('class="oxy-dynamic-list concert-list-container"')
    listing, _ = listing.split("Subscribe to our newsletter", 1)
    listing = listing.rsplit("<", 1)[0]
    before, *cards = re.split(r'<div\b[^>]*class="ct-div-block concert-list-item"[^>]*>', listing)
    if text(before.partition(">")[2]) or len(cards) != listing.count("concert-title"):
        raise ValueError("Unexpected calendar contents")
    if not cards:
        # The site prints no notice, only a blank space. That marks the end after a page of concerts, but
        # on the first page it would look the same if the list had failed.
        if number == 1:
            raise ValueError("The calendar lists no concerts and does not say that there are none")
        empty_page.blank(source, region="div.concert-list-container", damage=LOGO_DAMAGE)
    empty_page.loaded(source)
    rows = []
    for card in cards:
        title, = fields(card, "h2", "title")
        series, = fields(card, "div", "label")
        venue, = fields(card, "div", "venue")
        day, time, date = fields(card, "div", "date-text")
        start = datetime.strptime(date + " " + time, "%d %b %Y %H:%M").replace(tzinfo=NZ)
        if start.strftime("%a") != day or not title or not venue or not series:
            raise ValueError("Incomplete performance")
        if re.search(r"\b(cancelled|canceled|postponed|rescheduled)\b", text(card), re.I):
            raise ValueError("Check changed schedules directly")
        link, = re.findall(r'class="ct-link concert-image-link" href="([^"]+)"', card)
        if not re.fullmatch(r"https://aucklandphil\.nz/concert/[a-z0-9-]+/", link):
            raise ValueError("Unexpected performance link")
        rows.append(dict(title=title, series=series, venue=venue, start=start.isoformat(timespec="minutes"),
                         url=link, page=number))
    return rows


SIZE = 20  # concerts on a full page


def calendar():
    rows = []
    promised = 1
    total = 0
    for number in range(1, 12):
        url = URL if number == 1 else f"{URL}page/{number}/"
        if number > 1:
            time.sleep(10)
        page = nzfetch.fetch_text(url, allowed_hosts={"aucklandphil.nz"}, timeout=15, max_bytes=1_000_000, same_page=True)
        batch = parse(page, number)
        if not batch:
            if number <= promised or len(rows) < total:
                raise ValueError("Calendar ended before all advertised performances were read")
            return rows, number - 1, last < SIZE
        # A later page may drop links or counts shown on an earlier one.
        tree = empty_page.Page(page)
        for link in tree.next_links(number, strict=True):
            target = re.fullmatch(r"(?:page \d+ of |page )?(\d+)", link, re.I) or empty_page.PAGED.search(link)
            promised = max(promised, number + 1, int(target[1]) if target and target[1].isdigit() else 0)
        for line in tree.lines(certain=True):
            shown = empty_page.RANGE.search(line)
            if shown:
                total = max(total, int((shown[2] or shown[4]).replace(",", "")))
        last = len(batch)
        rows.extend(batch)
        if (len(rows) != len({r["url"] for r in rows})
                or len(rows) != len({(r["title"], r["start"], r["venue"]) for r in rows})):
            raise ValueError("Repeated performance or page")
    raise ValueError("Pagination limit")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("query", nargs="?", help="part of a title, series or venue")
    parser.add_argument("--month", help="YYYY-MM in Auckland")
    parser.add_argument("--json", action="store_true")

    def meta():
        return provenance(URL, OWNER, licence=LICENCE)

    try:
        args = parser.parse_args(argv)
        query = normalise(args.query or "")
        if args.query is not None and not query:
            raise InputError("Supply a non-empty title, series or venue fragment")
        if args.month is not None and not re.fullmatch(r"[1-9]\d{3}-(?:0[1-9]|1[0-2])", args.month):
            raise InputError("Use --month YYYY-MM")
        rows, pages, complete = calendar()
        selected = [r for r in rows if r["start"].startswith(args.month or "")
                    and any(query in normalise(r[k]) for k in ("title", "series", "venue"))]
        if not selected:
            if not complete:
                raise ValueError("Later performances may be missing")
            raise InputError("No matching performance in the published calendar")
        now = datetime.now(NZ)
        warnings = ["Page update unknown. Check concert links for changes and ticket availability."]
        if not complete:
            warnings.append("The last page was full and a blank page followed, so later performances may be missing.")
        for row in selected:
            if datetime.fromisoformat(row["start"]) < now:
                warnings.append("Past start time for " + row["url"])
        return result_envelope(selected, dict(meta(), total=len(selected), listed=len(rows), pages=pages,
                                              latest_data=None, timezone="Pacific/Auckland",
                                              paging_complete=complete, warnings=warnings))
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta(), retry_after=exc.retry_after)
    except ValueError:
        return error_envelope(6, "Cannot verify concert listings, dates or pagination. Check What's On.", meta())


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
        print("{total} of {listed} performances | Pacific/Auckland | {licence}".format(**info))
        for warning in info["warnings"]:
            print(warning)
        for row in result["results"]:
            print(row["start"], row["title"], row["series"], row["venue"], row["url"], sep=" | ")
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
