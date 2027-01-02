#!/usr/bin/env python3
"""Processing times the Electrical Workers Registration Board publishes for registration and licence applications."""
from __future__ import annotations

import re
import sys

import ewrb
from ewrb import Invalid, plain, words
from provenance import result_envelope

URL = ewrb.ROOT + "/resources-2/application-processing-timeframes/"
GROUPS = {
    "nz": ("nz", "new zealand"),
    "overseas": ("overseas",),
    "ttmra": ("ttmra", "trans tasman"),
}
NUMBER = r"\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve"
TIME = re.compile(
    rf"(?P<time>(?:(?:up to|about|around|approximately|at least|within|over)\s+)?(?P<low>{NUMBER})(?:\s*(?:-|–|—|to)\s*(?P<high>{NUMBER}))?"
    r"\s+(?P<unit>(?:working |business |calendar )?(?:day|week|month|year)s?))\b", re.I)
ENTRY = re.compile(rf"(?P<name>.+?)\s*(?::|\s[-–—])\s*(?P<rest>{TIME.pattern}.*)", re.I | re.S)
NOTE = "The Board's published standard times, not a live queue. Nothing here says when one application will be finished."
# Spellings people type for the Board's own words.
SPELLING = {"license": "licence", "licenses": "licence", "licences": "licence", "practicing": "practising",
            "certificates": "certificate", "applications": "application"}


def entry(group: str, category: str, text: str) -> dict:
    found = ENTRY.fullmatch(text)
    if not found or not group:
        raise ValueError(text)
    after = found["rest"][len(found["time"]):].strip(" .")
    return {
        "applicant_group": group,
        "category": category,
        "application": found["name"].strip(" :"),
        "timeframe": found["time"],
        "amount": number(found["low"]),
        "amount_high": number(found["high"]) if found["high"] else None,
        "unit": found["unit"].lower(),
        "full_text": found["rest"].strip() if after else found["time"],
    }


def number(text: str) -> int:
    names = ["", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve"]
    return int(text) if text.isdigit() else names.index(text.lower())


def read(page) -> tuple[list[dict], list[dict], list[str]]:
    """The readable entries, the entries that could not be read, and the Board's general notes."""
    rows, unread, notes = [], [], []
    group = category = ""
    body = ewrb.article(page, "Application processing timeframes")
    for node in body.walk():
        if node.tag not in ("h2", "h3", "h4", "li", "p", "tr") or not page.displayed(node):
            continue
        text = words(page, node)
        if not text or any(up is not node and up.tag in ("li", "tr") for up in node.up()):
            continue
        if node.tag == "h2":
            group, category = text, ""
        elif node.tag in ("h3", "h4"):
            category = text
        elif node.tag == "p" and not group:
            links = " ".join(words(page, link) for link in node.walk() if link.tag == "a")
            if plain(text) != plain(links) and not text.endswith(":") and "article-intro" not in node.classes():
                notes.append(text)
        elif node.tag == "p" and not TIME.search(text):
            notes.append(f"{group}: {text}")
        else:
            try:
                rows.append(entry(group, category, text))
            except ValueError:
                unread.append({"applicant_group": group, "category": category, "text": text})
    if not rows:
        raise ValueError("no processing times were found")
    return rows, unread, notes


def wanted(row: dict, group: str | None, terms: list[str]) -> bool:
    heading = plain(row["applicant_group"]).split()
    if group and not any(name in " ".join(heading) for name in GROUPS[group]):
        return False
    have = [SPELLING.get(w, w) for w in plain(" ".join(str(row.get(k) or "") for k in ("applicant_group", "category", "application", "text"))).split()]
    return all(any(word.startswith(term) for word in have) for term in terms)


def work(argv: list[str]) -> dict:
    parser = ewrb.Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--group", choices=GROUPS, help="who is applying: trained in NZ, trained overseas, or under the Trans-Tasman (TTMRA) scheme")
    parser.add_argument("--application", metavar="WORDS", help='words from the application name or category, such as "practising licence"')
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    args = parser.parse_args(argv)
    if args.application is not None and not plain(args.application):
        raise Invalid("--application was given no words: give some or leave it out")
    terms = [SPELLING.get(w, w) for w in plain(args.application).split()]

    page = ewrb.fetch(URL)
    rows, unread, notes = read(page)
    # Without a section heading the previous group silently inherits its entries.
    for group in GROUPS:
        if not any(wanted(row, group, []) for row in rows + unread):
            raise ValueError(f"no heading with entries for the {group} group")
    found = [row for row in rows if wanted(row, args.group, terms)]
    missed = [row for row in unread if wanted(row, args.group, terms)]
    if not found and missed:
        raise ValueError("the matching entries could not be read: " + "; ".join(row["text"] for row in missed))
    if not found:
        raise Invalid("No published application matches. The page lists: " + "; ".join(f"{r['applicant_group']} / {r['application']}" for r in rows))

    latest = ewrb.changed(page)
    meta = ewrb.meta(URL, latest)
    meta.update(
        latest_data_meaning="when the Board last modified the page" if latest else "the page did not say when it was last modified",
        note=NOTE, board_notes=notes, site_announcement=ewrb.announcement(page),
        total_published=len(rows) + len(unread), returned=len(found),
        partial=bool(unread), skipped_count=len(unread), skipped=unread)
    return result_envelope(found, meta)


def show(data: dict) -> None:
    meta = data["meta"]
    print(f"EWRB published processing times (page last modified {meta.get('latest_data', 'unknown')})")
    for row in data["results"]:
        print(f"- {row['applicant_group']} / {row['category']} / {row['application']}: {row['full_text']}")
    if meta["partial"]:
        print(f"PARTIAL: {meta['skipped_count']} entries on the page could not be read:")
        for row in meta["skipped"]:
            print(f"  {row['applicant_group']} / {row['category']}: {row['text']}")
    for note in meta["board_notes"]:
        print(f"Board note: {note}")
    print(meta["note"])


def run(argv: list[str]) -> dict:
    return ewrb.guard(URL, work, argv)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    return ewrb.emit(run(argv), argv, show)


if __name__ == "__main__":
    raise SystemExit(main())
