#!/usr/bin/env python3
"""TAIC inquiries: search the register, or read one inquiry's page."""
from __future__ import annotations

import argparse
import heapq
import html
import re
import unicodedata
from datetime import datetime
from typing import Any, Iterator
from urllib.parse import urlencode

from provenance import add_spatial_arguments
from runner import InputError, Parser, Source, fold, iso_day, settle
from taic import FEED, MODES, REGISTER, ROOT, WHOLE_WORDS, day, label, limit, plain, register, value

import nztime  # noqa: E402  (lib is on the path once runner is loaded)

STATUSES = {"in-progress": 259, "published": 260}
STAGES = {12: "Inquiry open", 13: "Evidence gathering", 14: "Analysis", 15: "Draft report", 16: "Publication"}
PUBLICATION = 16
NEW_ZEALAND = 11


def inquiry(record: dict) -> dict:
    """One register record. An unreadable required field raises, so the caller can name what it left out."""
    mode, status = (dict((v, k) for k, v in table.items())[value(record, field, "target_id")]
                    for table, field in ((MODES, "field_mode"), (STATUSES, "field_status")))
    published, report = day(value(record, "field_published_date")), value(record, "field_report", "url")
    interim, interim_date = value(record, "field_interim_report", "url"), day(value(record, "field_interim_report_date"))
    named_interim = bool(report) and "interim" in report.rsplit("/", 1)[-1].lower()
    late = status == "in-progress" and bool(report) and not named_interim and value(record, "field_investigation_stage", "target_id") == PUBLICATION
    finished = status == "published" or late
    if named_interim or not finished:  # TAIC files an open inquiry's interim report where the final one goes
        report, interim, interim_date = None, interim or report, interim_date or (None if finished else published)
    summary = plain(value(record, "field_summary") or "")
    if late:
        outcome = "report published, register still says in progress"
    elif not finished:
        outcome = "in progress"
    elif report:
        outcome = "report published"
    elif interim:
        outcome = "finished, only an interim report file is listed"
    else:  # TAIC also marks an inquiry "published" when it dropped it and wrote no report
        outcome = "discontinued, no report published" if "no report was published" in summary else "finished, no report file listed"
    stage, point = value(record, "field_investigation_stage", "target_id"), record.get("field_incident_location")
    alias = value(record, "path", "alias")
    if not re.fullmatch(r"/inquiry/[\w-]+", alias):
        raise ValueError(f"unexpected address {alias}")
    result = {
        "number": value(record, "field_incident_id").strip(), "title": " ".join(html.unescape(value(record, "title")).split()),
        "mode": mode, "incident_date": day(value(record, "field_date")), "inquiry_status": status,
        "stage": STAGES.get(stage, f"unrecognised stage {stage}"),
        "outcome": outcome, "published_date": published if finished else None, "interim_report_date": interim_date,
        "summary": summary, "introduction": plain(value(record, "field_introduction") or "") or None,
        "report_pdf": report, "interim_report_pdf": interim,
        "location": {"latitude": float(point[0]["lat"]), "longitude": float(point[0]["lng"])} if point else None,
        "record_changed": datetime.fromisoformat(value(record, "changed")).astimezone(nztime.NZ).isoformat(timespec="minutes"),
        "url": ROOT + alias}
    location = result["location"]
    if location and not (-90 <= location["latitude"] <= 90 and -180 <= location["longitude"] <= 180):
        result["location"] = None
    if not result["number"] or not result["title"] or not result["incident_date"]:
        raise ValueError("number, title or incident date is missing")
    return result


def match_place(row: dict, words: list[str]) -> str:
    """Where the words were found. The register also searches whole reports, which mention many other places."""
    text = ""
    for part in ("title", "summary", "introduction"):
        text += " " + fold(row[part])
        if all(re.search(rf"\b{re.escape(w)}", text) for w in words):
            return part
    return "report text"


def inside(point: dict, box: tuple[float, float, float, float]) -> bool:
    return box[0] <= point["longitude"] <= box[2] and box[1] <= point["latitude"] <= box[3]


def search(args: argparse.Namespace, src: Source, modes: list[str]) -> tuple[list[dict], dict]:
    words = fold(" ".join(args.words)).split()
    if args.words and not words:
        raise InputError("the search words are empty")
    spans = {}
    for field, low, high in (("incident_date", args.from_, args.to), ("published", args.published_from, args.published_to)):
        low, high = (iso_day(d).isoformat() if d else None for d in (low, high))
        if low and high and low > high:
            raise InputError(f"{low} is after {high}")
        spans[field] = (low, high)
    by_report = args.sort == "latest-report" or any(spans["published"])
    if by_report and args.sort == "incident":
        raise InputError("report dates are searched in report order: leave out --sort incident")
    extra: dict[str, Any] = {f"field_jurisdiction[{NEW_ZEALAND}]": NEW_ZEALAND, "sort_by": "latest" if by_report else "incident"}
    if args.status:
        extra[f"field_status[{STATUSES[args.status]}]"] = STATUSES[args.status]
    query = " ".join(args.words)
    if words:
        extra["search_api_fulltext"] = query
    for name, bound in zip(("min", "max"), spans["incident_date"]):
        if bound:
            extra[f"field_date[{name}]"] = bound

    decomposed = unicodedata.normalize("NFD", query)
    has_macron = "\u0304" in decomposed
    rows, skipped, text_only, unmapped, more = [], [], 0, 0, False

    def records(params: dict) -> Iterator[dict]:
        for record in register(src, "investigation", modes, params):
            try:
                row = inquiry(record)
                if row["mode"] not in modes:
                    raise ValueError(f"it is a {row['mode']} record")
            except (ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
                issue = f"{label(record)}: {exc!r}"
                if not has_macron or not record.get("field_incident_id") or issue not in skipped:
                    skipped.append(issue)
                continue
            yield row

    matches = records(extra)
    # TAIC indexes both spellings. Merge the two paged searches before filtering or limiting.
    if has_macron:
        plain_query = unicodedata.normalize("NFC", decomposed.replace("\u0304", ""))
        alternate = records({**extra, "search_api_fulltext": plain_query})

        def date_key(row: dict) -> str:
            return (row["published_date"] or row["interim_report_date"] or "") if by_report else row["incident_date"]

        matches = heapq.merge(matches, alternate, key=date_key, reverse=True)

    seen = set()
    for row in matches:
        if has_macron:
            if row["number"] in seen:
                continue
            seen.add(row["number"])
        # The register ignores a report-date filter, so dates and status are checked here.
        published = row["published_date"] or row["interim_report_date"]
        low, _ = spans["published"]
        if low and published and published < low:
            break  # report order runs newest first
        if any((lo or hi) and not (when and (lo or when) <= when <= (hi or when))
               for when, (lo, hi) in ((row["incident_date"], spans["incident_date"]), (published, spans["published"]))):
            continue
        if args.status and row["inquiry_status"] != args.status:
            continue
        if args.bbox or args.format == "geojson":
            if not row["location"]:
                unmapped += 1
                continue
            if args.bbox and not inside(row["location"], args.bbox):
                continue
        if words:
            row["matched_in"] = match_place(row, words)
            if row["matched_in"] == "report text" and not args.full_text:
                text_only += 1
                continue
        if len(rows) == args.limit:
            more = True
            break
        rows.append(row)

    warnings = []
    if more:
        warnings.append(f"More records match than the {args.limit} shown. Raise --limit or narrow the dates.")
    if text_only:
        warnings.append(f"{text_only} other record{'s' if text_only > 1 else ''} read had the words only inside the report. Add --full-text to list them.")
    if unmapped:
        warnings.append(f"{unmapped} record{'s' if unmapped > 1 else ''} read had no map point, so could not be placed and {'are' if unmapped > 1 else 'is'} not listed.")
    if words:
        warnings.append(WHOLE_WORDS)
    meta = src.meta(f"{REGISTER}?{urlencode({**{f'field_mode[{MODES[m]}]': MODES[m] for m in modes}, 'type': 'investigation', **extra})}",
                    latest_data=max((r["record_changed"] for r in rows), default=None), feed_url=FEED)
    return rows, {**meta, **settle(rows, skipped), "more_available": more, "report_text_only": text_only, "without_map_point": unmapped,
                  "scope": "Inquiries TAIC chose to open, New Zealand jurisdiction. Not every reported accident or incident.",
                  "warnings": warnings}


def number_of(text: str, modes: list[str]) -> str:
    letters = {"aviation": "AO", "rail": "RO", "maritime": "MO"}
    wanted = [letters[m] for m in modes]
    found = re.fullmatch(r"([A-Z]{2})[\s-]*(\d{4})[\s-]*(\d{3})([A-Z]?)", text.strip().upper())
    if not found or found[1] not in wanted:
        raise InputError(f"{text!r} is not an inquiry number here: use the form {' or '.join(w + '-2024-001' for w in wanted)}")
    return f"{found[1]}-{found[2]}-{found[3]}{found[4]}"


def read_page(page: str, number: str) -> dict:
    """Headings, text and recommendations on an inquiry's own page."""
    head = re.search(r'<header class="screen-head".*?</header>', page, re.S)
    if not head or "</html>" not in page[-200:]:
        raise ValueError("the inquiry page is incomplete or has changed")
    shown = re.search(r'heading--accent">\s*([^<]+?)\s*</span>', head[0])
    if not shown or shown[1] != number:
        raise ValueError(f"the page is for {shown[1] if shown else 'an unnamed inquiry'}, not {number}")
    parts = [{"heading": plain(m[2]), "text": plain(m[1][m[1].find("</h2>") + 5:])}
             for m in ((b, *b.groups()) for b in re.finditer(
                 r'<section id="section-\d+"[^>]*>(.*?<span class="heading heading--english"[^>]*>(.*?)</span>.*?)</section>', page, re.S))]
    listed = re.search(r'<section id="recommendations-list".*?</section>', page, re.S)
    cards = re.findall(r'card__title"><a href="(/recommendation/[\w-]+)"[^>]*>([^<]+)</a>.*?card__text">(.*?)</p>', listed[0], re.S) if listed else []
    if listed and len(cards) != listed[0].count("card-type--recommendation"):
        raise ValueError("a related recommendation could not be read")
    return {"parts": parts, "status": re.search(r'data-status="([^"]*)"', head[0])[1],
            "recommendations": [{"number": n.strip(), "text": plain(t), "url": ROOT + u} for u, n, t in cards]}


def detail(args: argparse.Namespace, src: Source, modes: list[str]) -> tuple[list[dict], dict]:
    number = number_of(args.number, modes)
    found = None
    for record in register(src, "investigation", modes, {"search_api_fulltext": number, "sort_by": "incident"}):
        if label(record) == number:
            found = inquiry(record)
            break
    if not found:
        raise InputError(f"TAIC's register has no inquiry {number}")
    page = read_page(src.text(found["url"]), number)
    if page["status"] != found["inquiry_status"]:
        raise ValueError(f"the register says {found['inquiry_status']} but the page says {page['status']}")
    headings, parts = [p["heading"] for p in page["parts"]], page["parts"]
    if args.section and fold(args.section) != "all":
        parts = [p for p in parts if fold(args.section) in fold(p["heading"])]
        if not parts:
            raise InputError(f"no section {args.section!r}. This page has: {'; '.join(headings) or 'no sections'}")
    elif not args.section:
        parts = parts[:1]
    warnings = []
    if found["outcome"] == "in progress":
        warnings.append("This inquiry is still in progress. The text sets out early information, not TAIC's findings.")
    row = {**found, "headings": headings, "sections": parts, "recommendations": page["recommendations"]}
    return [row], {**src.meta(found["url"], latest_data=found["record_changed"]), "count": 1, "partial": False, "warnings": warnings}


def feature(row: dict) -> dict:
    point = row["location"]
    return {"type": "Feature", "id": row["number"], "geometry": {"type": "Point", "coordinates": [point["longitude"], point["latitude"]]},
            "properties": {k: v for k, v in row.items() if k != "location"}}


def progress(row: dict) -> str:
    if row["outcome"] != "in progress":
        return f"{row['outcome'][0].upper() + row['outcome'][1:]}, dated {row['published_date'] or 'not given'}"
    interim = f"; interim report {row['interim_report_date'] or 'on a date not given'}" if row["interim_report_pdf"] or row["interim_report_date"] else ""
    return f"In progress ({row['stage'].lower()}){interim}"


def show(args: argparse.Namespace, rows: list[dict], meta: dict) -> None:
    if not rows:
        print("No matching inquiries.")
    for row in rows:
        print(f"{row['number']}  {row['title']}\n  Happened {row['incident_date']}. {progress(row)}.")
        if row.get("matched_in"):
            print(f"  Words found in: {row['matched_in']}")
        print(f"  {row['summary'] or row['introduction'] or 'No summary published.'}")
        for part in row.get("sections", []):
            print(f"\n{part['heading']}\n{part['text']}")
        if row.get("headings"):
            print(f"\nSections on the page: {'; '.join(row['headings'])}")
        for rec in row.get("recommendations", []):
            print(f"Recommendation {rec['number']}: {rec['text']}")
        for name, link in (("Report", row["report_pdf"]), ("Interim report", row["interim_report_pdf"]), ("Page", row["url"])):
            if link:
                print(f"  {name}: {link}")


def add_commands(parser: Parser, example: str) -> Any:
    sub = parser.add_subparsers(dest="command", required=True)
    find = sub.add_parser("search", help="list inquiries by words, date, status or place")
    find.add_argument("words", nargs="*", help="words that must all appear in the title or summary")
    find.add_argument("--full-text", action="store_true", help="also list records with the words only inside the report")
    find.add_argument("--status", choices=tuple(STATUSES))
    find.add_argument("--from", dest="from_", metavar="YYYY-MM-DD", help="happened on or after")
    find.add_argument("--to", metavar="YYYY-MM-DD", help="happened on or before")
    find.add_argument("--published-from", metavar="YYYY-MM-DD", help="report or closing notice published on or after")
    find.add_argument("--published-to", metavar="YYYY-MM-DD", help="report or closing notice published on or before")
    find.add_argument("--sort", choices=("incident", "latest-report"), help="newest event first (default) or newest report first")
    find.add_argument("--limit", type=limit, default=10)
    add_spatial_arguments(find)
    one = sub.add_parser("inquiry", help="status, dates, text and recommendations of one inquiry")
    one.add_argument("number", help=f"for example {example}")
    one.add_argument("--section", help="part of a section heading, or all")
    for command in (find, one):
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return find
