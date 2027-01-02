#!/usr/bin/env python3
"""Harbourmaster's directions published by Greater Wellington Regional Council."""
from __future__ import annotations

import html
import re
import sys
from datetime import datetime

import library
import pdf_text
from common import InputError, Parser, SourceChanged, fetch, finish, guarded, nzfetch
from provenance import provenance

from nztime import NZ  # noqa: E402  (common puts lib/ on the path)

OWNER = "Greater Wellington Regional Council"
LICENCE = "Creative Commons Attribution 4.0 (CC BY 4.0) unless indicated otherwise; https://www.gw.govt.nz/your-council/legal/"
URL = "https://www.gw.govt.nz/environment/harbours-and-coasts/harbourmaster-directions/"
IN_FORCE = "The following Directions are in force"
NUMBER = re.compile(r"\bDirection (\d{1,2}[A-Z]?)\s*/\s*(\d{4})\b", re.I)
DAY = r"(?:\d{1,2}(?:st|nd|rd|th)? (?:day of )?(?:January|February|March|April|May|June|July|August|September|October|November|December)(?: \d{4})?)"
TIMING = re.compile(r"\b" + DAY + r"\b|\b(?:takes?|came|comes?) (?:into )?effect\b|\bwill last\b|\buntil\b", re.I)
CAUTION = ("This reports what the council has published. It does not say whether a direction applies to a vessel or a day. "
           "The council can leave a direction on its page after the dates in its text have passed, so read the text. "
           "For navigation use the direction itself and ask the harbourmaster or Wellington Harbour Radio.")


def clean(fragment: str) -> str:
    fragment = re.sub(r"<i\b[^>]*>.*?</i>", "", fragment, flags=re.S)
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragment)).split())


def numbered(title: str) -> str | None:
    found = NUMBER.search(title)
    return f"{found[1].upper()}/{found[2]}" if found else None


def index() -> tuple[list[dict], str, int]:
    """The council's page of directions it says are in force, with the page's own update time."""
    text = fetch(URL, library.HOSTS, 3_000_000).decode("utf-8")
    updated = re.search(r"Updated (\w+ \d{1,2}, \d{4} at \d{1,2}:\d\d [AP]M)", clean(text))
    if IN_FORCE.casefold() not in clean(text).casefold() or not updated:
        raise SourceChanged("the page no longer introduces its directions as in force, or has lost its update time")
    try:
        changed = datetime.strptime(updated[1], "%B %d, %Y at %I:%M %p").replace(tzinfo=NZ).isoformat()
    except ValueError as exc:
        raise SourceChanged("invalid page update time") from exc
    rows, unread = [], 0
    blocks = text.split('<div class="document-link">')[1:]
    if max(text.count("document-link__heading"), text.count("btn-download")) > len(blocks):
        raise SourceChanged("the page no longer groups each direction with its file")
    for block in blocks:
        title = re.search(r'document-link__heading">(.*?)</h3>', block, re.S)
        file = re.search(r'<a href="([^"]+)"[^>]*btn-download"', block)
        page = re.search(r'<a href="(/document/[^"]+)"', block)
        out = re.search(r"Published <span[^>]*>\s*(\d{1,2} \w{3} \d{4})", block)
        try:
            number = numbered(clean(title[1]))
            if not number:
                raise ValueError("unrecognised direction")
            rows.append({"direction": number, "title": clean(title[1]), "on_in_force_page": True,
                         "published": datetime.strptime(out[1], "%d %b %Y").date().isoformat(),
                         "page_url": library.link(html.unescape(page[1])) if page else None,
                         "file_url": library.link(html.unescape(file[1]))})
        except (TypeError, ValueError):
            unread += 1
    if unread and not rows:
        raise SourceChanged("no direction on the page could be read")
    return rows, changed, unread


def others(known: list[dict]) -> tuple[list[dict], int]:
    """Directions still in the council's document library but not on the in-force page."""
    rows, meta = library.read([("q", "harbourmaster")], None, None, 500, lambda r: bool(NUMBER.search(r["title"])))
    if not meta["complete"] and not meta["skipped_count"]:
        raise SourceChanged("the document library now has too many matches to read")
    files, pages = {r["file_url"] for r in known}, {r["page_url"] for r in known}
    return [{"direction": numbered(r["title"]), "title": r["title"], "on_in_force_page": False,
             "published": r["published"], "page_url": r["page_url"], "file_url": r["file_url"]}
            for r in rows if r["file_url"] not in files and r["page_url"] not in pages], meta["skipped_count"]


def text_of(url: str) -> dict:
    try:
        pages = pdf_text.read_pdf(fetch(url, library.HOSTS, 20_000_000))
    except pdf_text.PdfError as exc:
        raise SourceChanged(f"the direction's PDF could not be read: {exc}") from None
    lines, unread, pictures = [], [], []
    for page in pages:
        if page["unreadable"] or any(row["hidden"] for row in page["rows"]):
            unread.append(page["page"])
        # Superscript endings such as the "th" of 14th come out as lines of their own.
        lines += [r["text"].strip() for r in page["rows"] if r["text"].strip() and not re.fullmatch(r"st|nd|rd|th", r["text"].strip())]
        if page["pictures"]:
            pictures.append(page["page"])
    if not lines:
        raise SourceChanged("the direction's PDF has no readable text")
    alone = [line for line in lines if re.fullmatch(r"(?:DATED at \w+ this )?" + DAY + r"\.?", line) and re.search(r"\d{4}", line)]
    body = " ".join(line for line in lines if line not in alone and not re.search(r"\bPage \d+ of \d+\b", line))
    sentences = re.split(r"(?<=[.;:])\s+(?=[A-Z•(\d])", body)
    return {"dated": re.search(DAY, alone[-1])[0] if alone else None,
            "statements_about_timing": [s for s in sentences if TIMING.search(s)],
            "text": "\n".join(lines), "pages": len(pages), "pages_not_fully_read": unread, "pages_with_pictures": pictures}


def build(argv: list[str]) -> tuple[list[dict], dict]:
    parser = Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True)
    every = sub.add_parser("list", help="directions on the council's in-force page")
    every.add_argument("--all", action="store_true", help="also directions found only in the document library")
    one = sub.add_parser("read", help="the full text of one direction")
    one.add_argument("direction", help="its number, for example 6/2026 or 1C/2023")
    for command in (every, one):
        command.add_argument("--json", action="store_true", help="machine-readable output")
    args = parser.parse_args(argv)
    wanted = args.direction.strip().upper() if args.command == "read" else None
    if wanted is not None and not re.fullmatch(r"\d{1,2}[A-Z]?/\d{4}", wanted):
        raise InputError("a direction number looks like 6/2026 or 1C/2023")

    rows, changed, unread = index()
    notes = [f"{unread} entries on the page could not be read."] if unread else []
    listed = [r for r in rows if r["direction"] == wanted] if wanted else rows
    failed = False
    if args.command == "list" and args.all or wanted and not listed:
        try:
            extra, bad = others(rows)
        except (nzfetch.FetchError, SourceChanged) as exc:
            if wanted:
                raise
            extra, bad, failed = [], 0, True
            notes.append(f"The document library could not be read, so older directions may be missing: {exc}")
        if unread and extra:
            for row in extra:
                row["on_in_force_page"] = None
            notes.append("In-force page membership is unknown for library additions because the page was incomplete.")
        if bad:
            notes.append(f"{bad} library entries were unreadable.")
        missing = sum(not r["file_url"] for r in extra)
        if missing:
            notes.append(f"{missing} library directions have no file link.")
        unread += bad + missing
        rows = rows + extra
        listed = [r for r in rows if r["direction"] == wanted] if wanted else rows
        if any(r["on_in_force_page"] is False for r in listed):
            notes.append("on_in_force_page false means the council's library holds the file but its in-force page does not "
                         "list it. The council does not say there whether it was replaced, withdrawn or has run out.")
    if wanted and not listed:
        if unread:
            raise SourceChanged("cannot rule out the requested direction in incomplete listings")
        raise InputError(f"no direction {wanted}; the council has " + ", ".join(r["direction"] or r["title"] for r in rows))
    if wanted:
        if any(not row["file_url"] for row in listed):
            raise SourceChanged("the direction has no file link")
        listed = [row | text_of(row["file_url"]) for row in listed]
        if any(r["pages_not_fully_read"] for r in listed):
            notes.append("Some pages are drawings or could not be fully read. Open the file for them.")
        elif any(r["pages_with_pictures"] for r in listed):
            notes.append("The file has pictures, which may be only a letterhead or may be a chart. They are not in the text.")
    elif not rows:
        notes.append("The council's page lists no directions.")
    meta = provenance(URL, OWNER, licence=LICENCE, latest_data=changed)
    meta |= {"page_updated": changed, "returned": len(listed), "time_zone": "Pacific/Auckland",
             "complete": not unread and not failed and not any(r.get("pages_not_fully_read") for r in listed), "caution": CAUTION}
    if notes:
        meta["note"] = " ".join(notes)
    return listed, meta


def run(argv: list[str]) -> dict:
    return guarded(argv, build, URL, OWNER, LICENCE)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    return finish(run(argv), "--json" in argv)


if __name__ == "__main__":
    raise SystemExit(main())
