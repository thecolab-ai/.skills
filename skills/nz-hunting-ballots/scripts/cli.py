#!/usr/bin/env python3
"""Read public DOC hunting ballot notices without entering the booking system."""
import html
import argparse
from collections import Counter
from datetime import datetime
from html import unescape
import json
from pathlib import Path
from urllib.parse import urlsplit
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ

URL = "https://permits-licences.doc.govt.nz/"
ZONE = "Pacific/Auckland"
NOTE = ("Published notices only. Update date unknown. Dates assumed Pacific/Auckland, "
        "dollars assumed NZD. Party limits, eligibility and actual vacancies unknown. "
        "A posted zero may be a placeholder. Application fees are separate from booking costs.")
AREA = re.compile(
    r'<h2 [^>]*>Ballot: ([^<]+)</h2>\s*<p [^>]*>([^<]+)</p>\s*'
    r'<a href="(/ballot-hunting\?ballot=[a-f0-9-]{36})" [^>]*aria-label="Ballot: ([^"]+)"')
KNOWN = {"Blue Mountains", "Catlins roar", "Coastal Otago roar", "Greenstone Caples roar",
         "Molesworth roar", "Murihiku roar", "Wanaka roar"}
OPEN = ("Apply", "Draw date", "Hunt")
COUNTS = ("# of blocks/dates", "# of applications")
LAYOUT = {
    "Upcoming": OPEN,
    "Open for applications": OPEN,
    "Closed": ("Hunt", *COUNTS, "Applicant success rate"),
    "Winners drawn, waiting for party confirmations": ("Draw date", *COUNTS),
    "Ballot bookings confirmed, left-over blocks now available":
        ("Book left-overs until", "Cost", "Method", "Available to"),
}


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, **options)
    requested, received = urlsplit(url), urlsplit(final)
    if (received.scheme != requested.scheme or received.netloc != requested.netloc
            or received.path.rstrip("/") != requested.path.rstrip("/")
            or received.query != requested.query):
        raise ValueError("Redirect changed the requested page or query")
    return body.decode("utf-8", "replace")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(text):
    return " ".join(unescape(text).split())


def fetch(url):
    page = fetch_text(url, allowed_hosts={"permits-licences.doc.govt.nz"},
                      max_bytes=500_000, timeout=16)
    if ("</html>" not in page or not page.strip().endswith("<!-- Page OK -->")
            or re.search(r"""Liquid error|[?&]page=|class=['"]pagination""", page, re.I)
            or re.search(r"""\brel\s*=\s*(?:['"](?:[^'"<>]*\s)?)?next\b""", page, re.I)):
        raise ValueError("Incomplete, paged or broken portal response")
    return page


def areas(page):
    listings, skipped = {}, []
    observed = set()
    cards = AREA.findall(page)
    names = Counter(plain(clean(raw)) for raw, _, _, _ in cards)
    paths = Counter(path for _, _, path, _ in cards)
    for card in re.split(r"(?=<h2\b)", page):
        if "Ballot:" not in card and 'href="/ballot-hunting' not in card:
            continue
        labels = [clean(n) for n in re.findall(r'Ballot: ([^<"]+)(?:</h2>|")', card)]
        observed.update(plain(n) for n in labels)
        match = AREA.match(card)
        if (not match or card.count('href="/ballot-hunting') != 1 or len(labels) != 2
                or not plain(labels[0]) or plain(labels[0]) != plain(labels[1])
                or names[plain(labels[0])] != 1 or paths[match[3]] != 1):
            skipped.append(" / ".join(dict.fromkeys(labels)) or f"area #{len(listings) + len(skipped) + 1}")
            continue
        raw, description, path, _ = match.groups()
        name = clean(raw)
        count = re.search(r"\bone of (\d{1,5}) blocks?\b", clean(description), re.I)
        listings[name] = dict(area=name, url=URL + path.lstrip("/"),
                              listed_blocks=int(count[1]) if count else None)
    if not listings or not all(plain(name) in observed for name in KNOWN):
        raise ValueError("Changed or incomplete ballot index")
    return listings, skipped


def calendar(value):
    day = datetime.strptime(value, "%a %d %b %Y").date()
    if not value.startswith(day.strftime("%a") + " "):
        raise ValueError("Date and weekday disagree")
    return day


def notice(block, today):
    title, = re.findall(r'^([^<]+)</h2>', block)
    status, = re.findall(r"Status:\s*([^<>]+)</div>", block)
    status = clean(status)
    table, = re.findall(r'<table class="table table-borderless doc-block-details">\s*'
                        r'<tbody>(.*?)</tbody>\s*</table>', block, re.S)
    pairs = re.findall(r'<tr>\s*<td class="fw-bold">([^<]+):</td>\s*<td>([^<]+)</td>\s*</tr>', table)
    if (not clean(title) or not pairs or len(pairs) != table.count("<tr")
            or tuple(k for k, _ in pairs) != LAYOUT.get(status)):
        raise ValueError("Unrecognised ballot status or missing details")
    details = {k: clean(v) for k, v in pairs}
    if not all(details.values()):
        raise ValueError("Missing ballot field")
    dates = {}
    for key in ("Apply", "Hunt", "Draw date", "Book left-overs until"):
        if key in details:
            days = [calendar(d) for d in re.split(r" [–—-] ", details[key])]
            if len(days) != (2 if key in ("Apply", "Hunt") else 1) or days != sorted(days):
                raise ValueError("Invalid date range")
            dates[key] = days
    if not dates:
        raise ValueError("Undated ballot")
    if "Apply" in dates and not dates["Apply"][1] <= dates["Draw date"][0] <= dates["Hunt"][0]:
        raise ValueError("Inconsistent ballot dates")
    deadline = dates.get("Apply") or dates.get("Book left-overs until")
    return dict(title=clean(title), posted_status=status, details=details,
                listed_deadline_passed=deadline[-1] < today if deadline else None)


def parse(page, area, today):
    heading, = re.findall(r'<h1 [^>]*>Ballot hunting: ([^<]+)</h1>', page)
    intro, = re.findall(r'<ul class="mb-0">(.*?)</ul>', page, re.S)
    notes = [clean(n) for n in re.findall(r"<li>([^<]+)</li>", intro)]
    if (plain(clean(heading)) != plain(area) or len(notes) != intro.count("<li") or len(notes) < 5
            or not all(notes) or not any("fee" in n for n in notes)
            or not any(re.match(r"\$[0-9]+(?:\.[0-9]{2})? for a party to apply ", n)
                       or n == "There is no fee to book these blocks." for n in notes)):
        raise ValueError("Changed ballot area or fee notes")
    header, *blocks = re.split(r"(?=<h2\b)", page)
    markers = ("Status:", "doc-block-details", 'role="alert"')
    if any(marker in header for marker in markers):
        raise ValueError("Unrecognised ballot layout")
    candidates, skipped = [], []
    for pos, block in enumerate(blocks, 1):
        try:
            heading = re.match(r'<h2 id="hunting-party-heading"[^>]*>', block)
            if not heading or any(block.count(marker) != 1 for marker in markers):
                raise ValueError("Missing or changed notice")
            candidates.append(notice(block[heading.end():], today))
        except ValueError:
            title = re.match(r"<h2[^>]*>([^<]+)</h2>", block)
            skipped.append((clean(title[1]) if title else "") or f"notice #{pos}")
    titles = Counter(row["title"] for row in candidates)
    skipped.extend(row["title"] for row in candidates if titles[row["title"]] > 1)
    rows = [row for row in candidates if titles[row["title"]] == 1]
    if not rows:
        raise ValueError("Missing or changed notices")
    return notes, rows, skipped


def read(argv):
    meta = provenance(URL, "Department of Conservation", licence="Crown copyright, CC BY 4.0 unless stated")
    try:
        parser = Parser(description=__doc__, allow_abbrev=False)
        parser.add_argument("--area", help="unique substring of the listed area name")
        parser.add_argument("--json", action="store_true")
        args = parser.parse_args(argv)
        if args.area is not None and not plain(args.area):
            raise InputError("Supply a nonblank area")
        index, skipped = areas(fetch(URL))
        meta.update(scope=NOTE, index_url=URL, area_count=len(index) + len(skipped), updated_at=None)
        if args.area is None:
            rows = list(index.values())
        else:
            matches = [k for k in index if plain(args.area) in plain(k)]
            if any(plain(args.area) in plain(label) for label in skipped):
                raise ValueError("Cannot verify requested area. Skipped: " + ", ".join(skipped))
            if len(matches) != 1:
                raise InputError("Choose one ballot area from " + ", ".join(index))
            name, = matches
            url = index[name]["url"]
            meta.update(source_url=url, area=name)
            page = fetch(url)
            today = datetime.now(NZ).date()
            notes, rows, missed = parse(page, name, today)
            skipped.extend(missed)
            meta.update(area_notes=notes, local_date=today.isoformat())
        meta.update(total=len(rows), returned=len(rows), paging_complete=True,
                    skipped_count=len(skipped), skipped=skipped)
        return result_envelope(rows, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Invalid DOC ballot report: {exc}", meta)


def main(argv):
    data = read(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"DOC | {meta['source_url']} | retrieved {meta['retrieved_at']}")
        print(f"{meta['total']} entries on one page | {meta['scope']}")
        if meta["skipped"]:
            print(f"Skipped {meta['skipped_count']} unverified entries:", ", ".join(meta["skipped"]))
        if "area" in meta:
            print(meta["area"], "as read on", meta["local_date"])
            print(*meta["area_notes"], sep="\n")
        for row in data["results"]:
            if "area" in row:
                count = row["listed_blocks"]
                print(row["area"], f"{count} listed blocks" if count is not None else "block count unlisted",
                      row["url"], sep=" | ")
            else:
                print(row["title"], "|", row["posted_status"])
                for key, value in row["details"].items():
                    print(f"  {key}: {value}")
                if row["listed_deadline_passed"]:
                    print("  Listed application or leftover deadline has passed.")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
