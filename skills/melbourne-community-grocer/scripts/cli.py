#!/usr/bin/env python3
"""Read Melbourne Community Grocer market venues and weekly hours."""
import argparse
import html
import json
from pathlib import Path
import re
import sys

from provenance import provenance, error_envelope, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import unicodedata
import nzfetch  # noqa: E402

OWNER = "The Community Grocer"
URL = "https://www.thecommunitygrocer.com.au/markets"
RIGHTS = "Community Pop-Up Markets Ltd. No open licence identified."
DAYS = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()
NOTE = ("Regular hours only. Effective dates and individual openings unknown. "
        "Check the announcement and confirm exceptions with the organiser.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def text(markup):
    value = " ".join(html.unescape(re.sub(r"<[^>]*>", "", markup)).split())
    if not value:
        raise ValueError("Missing notice or market detail")
    return value


def parse(page):
    if ('data-controller="UserItemsListSimple"' not in page or "</html>" not in page
            or "\ufffd" in page or 'rel="next"' in page):
        raise ValueError("Incomplete market schedule")
    announcement = None
    if 'class="sqs-announcement-bar' in page:
        notice, = re.findall(r'<div id="announcement-bar-text-inner-id"[^>]*>(.*?)</div>', page, re.S)
        announcement = text(notice)
    blocks = page.split('<div class="list-item-content">')[1:]
    if not blocks or len(blocks) != page.count('class="list-item-content__title"'):
        raise ValueError("Missing or incomplete market cards")
    rows = []
    clock = r"(?:0?[1-9]|1[012]):[0-5][0-9][AP]M"
    for block in blocks:
        if "</li>" not in block:
            raise ValueError("Unclosed market card")
        card = block.split("</li>", 1)[0]
        heading, = re.findall(r'<h2\s+class="list-item-content__title"[^>]*>(.*?)</h2>', card, re.S)
        suburb = text(heading)
        body, = re.findall(r'<div class="list-item-content__description\s*"[^>]*>(.*?)</div>', card, re.S)
        hours, venue, country = [text(x) for x in re.findall(r"<p\b[^>]*>(.*?)</p>", body, re.S)]
        match = re.fullmatch(r"([A-Z]+)S (" + clock + r")\s*[-–]\s*(" + clock + ")", hours)
        if (not match or match[1].title() not in DAYS or suburb.casefold() not in venue.casefold()
                or not country.startswith("This market takes place on the lands of")):
            raise ValueError(f"Unverified hours or location at {suburb}")
        row = dict(suburb=suburb, weekday=match[1].title(), hours=hours, venue=venue, country=country)
        if row in rows:
            raise ValueError("Duplicate market listing")
        rows.append(row)
    return rows, announcement


def request(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("match", nargs="?", help="Suburb or venue fragment")
    parser.add_argument("--day", choices=DAYS, type=str.title)
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=RIGHTS)
    try:
        args = parser.parse_args(argv)
        term = plain(args.match)
        if args.match is not None and not term:
            raise Invalid("Enter a nonempty suburb or venue fragment")
        page = nzfetch.fetch_text(URL, allowed_hosts=["www.thecommunitygrocer.com.au"],
                                  timeout=15, max_bytes=3_000_000)
        rows, notice = parse(page)
        meta.update(total=len(rows), paging_complete=True, announcement=notice, note=NOTE,
                    timezone="Australia/Melbourne")
        results = [r for r in rows if term in plain(r["venue"])
                   and (not args.day or args.day == r["weekday"])]
        if not results:
            raise Invalid("No matching regular market. Actual opening unknown.")
        meta["returned"] = len(results)
        return result_envelope(results, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta,
                              retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Could not verify schedule: {exc}", meta)


def main(argv):
    data = request(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        m = data["meta"]
        print(OWNER, URL, "retrieved", m["retrieved_at"], RIGHTS)
        print("Announcement:", m["announcement"] or "None found. Exceptions unknown.")
        print(m["returned"], "of", m["total"], m["timezone"], NOTE)
        for row in data["results"]:
            print(row["suburb"], row["hours"], row["venue"], row["country"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
