#!/usr/bin/env python3
"""Read LINZ's published notices about Landonline outages and closures."""
from __future__ import annotations

import argparse
from datetime import datetime
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import cli_args  # noqa: E402
import empty_page  # noqa: E402
import nzfetch  # noqa: E402
import nztime  # noqa: E402

HOST = "www.linz.govt.nz"
URL = "https://www.linz.govt.nz/products-services/landonline"
KNOWN_ISSUES = "https://www.linz.govt.nz/guidance/landonline-support/known-issues-and-new-releases"
OWNER = "Toitū Te Whenua Land Information New Zealand"
LICENCE = "CC BY 4.0 unless otherwise specified"
CHANGED = "source schema changed: "
SCOPE = ("Notices LINZ has published on this page. No notice does not prove that Landonline is working. "
         "The page has no publication date.")
OUTAGE = re.compile(r"\b(?:un|not )available\b|\boutages?\b|\bclos(?:ed?|ing|ure)\b|\bmaintenance\b|\binterrupt|\boffline\b|\bshut|"
                    r"\bdisrupt|\bdown(?:time)?\b|\brestor|\bdegraded\b|\bintermittent|\bissues?\b|\bproblems?\b|\bfaults?\b|"
                    r"\berrors?\b|\bunable\b|\bcannot\b|\bcan[’']t\b|\bnot (?:working|operating|accessible)\b|\bslow|\bdelay|\bre-?open", re.I)
# The dates in such a notice no longer say when an outage is.
CALLED_OFF = re.compile(r"\bcancel|\bpostpone|\breschedul|\bcalled off\b|\bno longer (?:going ahead|required|planned)\b"
                        r"|\bnot (?:going|go) ahead\b|\bresolved\b|\b(?:has|have|been) (?:now )?(?:been )?restored\b", re.I)
MONTHS = "january february march april may june july august september october november december".split()
DAYS = "monday tuesday wednesday thursday friday saturday sunday".split()
TIME = r"(\d{1,2}(?:[:.]\d{2})?\s*[ap]\.?m\b\.?|midday|noon)"
DATE = (r"((?:(?:mon|tues?|wed(?:nes)?|thu(?:rs)?|fri|sat(?:ur)?|sun)(?:day)?,?\s+)?\d{1,2}(?:st|nd|rd|th)?\s+(?:"
        + "|".join(f"{m[:3]}(?:{m[3:]})?" for m in MONTHS) + r")\b(?:,?\s+\d{4})?)")
JOIN = r"\s*(?:until|till|to|and|-|–|—)\s*"
WINDOWS = (  # (pattern, positions of start time, start date, end time, end date)
    (re.compile(TIME + r",?\s+(?:on\s+)?" + DATE + ",?" + JOIN + TIME + r",?\s+(?:on\s+)?" + DATE, re.I), (1, 2, 3, 4)),
    (re.compile(TIME + JOIN + TIME + r",?\s+(?:on\s+)?" + DATE, re.I), (1, 3, 2, 3)),
    (re.compile(DATE + r",?\s+(?:from\s+|between\s+)?" + TIME + JOIN + TIME + r"(?!,?\s+(?:on\s+)?\w+,?\s+\d{1,2}\b)", re.I), (2, 1, 3, 1)),
)


class InputError(ValueError):
    pass


class SourceError(Exception):
    def __init__(self, code: int, message: str, retry_after: str | None = None):
        super().__init__(message)
        self.code = code
        self.retry_after = retry_after


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def build_parser() -> Parser:
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def moment(clock: str, when: str, year: str | None) -> datetime | None:
    """One published time and date, or None if it is incomplete or does not agree with itself."""
    parts = re.fullmatch(r"(?:([a-z]+),?\s+)?(\d{1,2})(?:st|nd|rd|th)?\s+([a-z]+)(?:,?\s+(\d{4}))?", when.strip().lower())
    year = parts[4] or year if parts else None
    if not year:
        return None
    if clock.lower() in ("midday", "noon"):
        hour, minute = 12, 0
    else:
        hours, minutes, half = re.fullmatch(r"(\d{1,2})(?:[:.](\d{2}))?\s*([ap])\.?m\.?", clock.strip().lower()).groups()
        if not 1 <= int(hours) <= 12:
            return None
        hour, minute = int(hours) % 12 + (12 if half == "p" else 0), int(minutes or 0)
    month = next(i for i, name in enumerate(MONTHS, 1) if name.startswith(parts[3][:3]))
    try:
        found = datetime(int(year), month, int(parts[2]), hour, minute, tzinfo=nztime.NZ)
    except ValueError:
        return None
    return None if parts[1] and not DAYS[found.weekday()].startswith(parts[1][:3]) else found


def window(wording: str) -> tuple[datetime | None, datetime | None]:
    """The one period a notice names in full. Two periods, or none, give None for both."""
    found, rest = [], wording
    for pattern, (t1, d1, t2, d2) in WINDOWS:
        for match in pattern.finditer(rest):
            ends = moment(match[t2], match[d2], None)
            # "24 December until 5 January 2027": a start without a year is in the end's year or the one before.
            tries = [moment(match[t1], match[d1], str(year)) for year in ((ends.year, ends.year - 1) if ends else ())]
            found.append((next((one for one in tries if one and one < ends), None), ends))
        rest = pattern.sub(" ", rest)
    if len(found) != 1 or None in found[0]:
        return None, None
    return found[0]


def notice(title: str | None, wording: str, place: str, now: datetime) -> dict:
    starts, ends = window(wording)
    phase = None
    if starts and ends and not CALLED_OFF.search(f"{title or ''} {wording}"):
        phase = "upcoming" if now < starts else "finished" if now >= ends else "in progress"
    return {
        "title": title,
        "wording": wording,
        "about_availability": bool(OUTAGE.search(f"{title or ''} {wording}")),
        "starts": starts.isoformat(timespec="minutes") if starts else None,
        "ends": ends.isoformat(timespec="minutes") if ends else None,
        "phase": phase,
        "shown_in": [place],
        "source_url": URL,
    }


def elements(node):
    return [child for child in node.children if not isinstance(child, str)]


def parse(markup: str, now: datetime) -> tuple[list[dict], dict]:
    try:
        # A notice may well say "unavailable". That is the answer here, not a page that failed to load.
        page = empty_page.read(markup)
        if not page.ended or page.damaged_text:
            raise ValueError("incomplete page")
    except ValueError as exc:
        raise SourceError(6, f"{CHANGED}{exc}") from None

    def words(node) -> str:
        return " ".join(page.lines(node, certain=True))

    main = page.find("main div.prose")
    if [words(node) for node in page.find("h1")] != ["Landonline"] or not main:
        raise SourceError(6, CHANGED + "this is not the Landonline page")
    warnings: list[str] = []
    found: list[dict] = []

    messages = page.find("article.landonline-message")
    for index, article in enumerate(messages, 1):
        heading = [words(node) for node in article.walk() if node.tag == "h3"]
        body = [node for node in article.walk() if "landonline-message__body" in node.classes()]
        wording = words(body[0]) if len(body) == 1 else ""
        if wording:
            found.append(notice(heading[0] if heading else None, wording, "Message centre", now))
        else:
            warnings.append(f"Message centre: message {index} ({heading[0] if heading else 'no title'}) could not be read")
    # A Message centre with wording but no message in the known layout is unread, not empty.
    centre = page.find("div.landonline-messages") or [
        node.parent for tag in ("h2", "h3") for node in page.find(tag) if words(node).casefold() == "message centre"]
    unread = False
    if centre and not messages:
        footer = " ".join(words(node) for node in page.find(".view__footer"))
        rest = " ".join(words(box) for box in centre).replace(footer, "") if footer else " ".join(words(box) for box in centre)
        rest = re.sub(r"message centre", "", rest, flags=re.I).strip(" .")
        unread = bool(rest) and not re.fullmatch(r"(?:there are )?(?:currently )?no (?:current |new )?(?:messages|notices)(?: at this time| at present)?", rest, re.I)
    if unread:
        warnings.append("The Message centre holds something this skill cannot read")

    title = None
    for node in elements(main[0]):
        if node.tag not in ("p", "ul", "h2", "h3", "div") or "disclosure-group" in node.classes():
            continue
        wording = words(node)
        inner = elements(node)
        if node.tag in ("h2", "h3") or (len(inner) == 1 and inner[0].tag in ("strong", "b") and words(inner[0]) == wording):
            title = wording or title
        elif OUTAGE.search(wording):
            found.append(notice(title, wording, title or "Main text", now))

    hours: dict[str, list[str]] = {}
    for fold in page.find("main details"):
        if "when is landonline available" not in " ".join(words(node) for node in fold.walk() if node.tag == "summary").casefold():
            continue
        heading = "When is Landonline available?"
        for node in (one for one in fold.walk() if one.tag in ("h4", "p", "li")):
            if node.tag == "h4":
                heading = words(node)
            else:
                lines = page.lines(node, certain=True)
                hours.setdefault(heading, []).extend(lines)
                wording = " ".join(lines)
                if "normal" not in heading.casefold() and OUTAGE.search(wording):
                    found.append(notice(heading, wording, f"When is Landonline available? ({heading})", now))
    normal = next((lines for heading, lines in hours.items() if "normal" in heading.casefold()), None)
    if normal is None:
        if not found:
            raise SourceError(6, CHANGED + "no notices and no opening hours could be read, so nothing can be concluded")
        warnings.append("The normal opening hours could not be read")

    if unread and not found:
        raise SourceError(6, CHANGED + "the Message centre holds something this skill cannot read")

    results: list[dict] = []
    for row in found:
        same = next((one for one in results if empty_page.same(one["wording"]) == empty_page.same(row["wording"])), None)
        if same is None:
            results.append(row)
        else:
            same["shown_in"] += [place for place in row["shown_in"] if place not in same["shown_in"]]
            same["about_availability"] = same["about_availability"] or row["about_availability"]
    return results, {
        "page_date": None, "time_zone": "Pacific/Auckland", "normal_hours": normal,
        "special_hours": [{"heading": heading, "lines": lines} for heading, lines in hours.items() if lines and "normal" not in heading.casefold()],
        "known_issues_url": KNOWN_ISSUES, "scope": SCOPE, "partial": bool(warnings), "warnings": warnings, "total": len(results),
    }


def fetch() -> str:
    try:
        return nzfetch.fetch_text(URL, allowed_hosts={HOST}, timeout=15, max_bytes=2_000_000, same_page=True)
    except nzfetch.Blocked as exc:
        raise SourceError(4, str(exc), exc.retry_after) from exc
    except nzfetch.UnexpectedReply as exc:
        raise SourceError(6, f"{CHANGED}{exc}") from exc
    except nzfetch.FetchError as exc:
        raise SourceError(5, f"network error: {exc}", exc.retry_after) from exc
    except nzfetch.WrongPage as exc:
        if "answered HTTP 202" in str(exc):
            raise SourceError(4, "network error: LINZ blocked this request with an empty reply (HTTP 202). Try again later.") from exc
        raise SourceError(6, f"{CHANGED}{exc}") from exc


def run(argv: list[str]) -> dict:
    meta = provenance(URL, OWNER, licence=LICENCE)
    try:
        cli_args.parse(build_parser(), argv)
        rows, facts = parse(fetch(), nztime.now())
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except SourceError as exc:
        return error_envelope(exc.code, str(exc), meta, retry_after=exc.retry_after)
    return result_envelope(rows, {**provenance(URL, OWNER, licence=LICENCE), **facts})


def print_text(data: dict) -> None:
    meta = data["meta"]
    if not data["results"]:
        print("LINZ lists no outage or closure notice on this page.")
    for row in data["results"]:
        print(row["title"] or "Notice")
        print(f"  {row['wording']}")
        if row["starts"]:
            print(f"  {row['starts']} to {row['ends']} New Zealand time ({row['phase'] or 'the wording says this has changed'})")
        else:
            print("  No full dates in this notice")
        print(f"  Shown in: {', '.join(row['shown_in'])}")
    if meta["normal_hours"]:
        print("Normal hours:", " | ".join(meta["normal_hours"]))
    for block in meta["special_hours"]:
        print(f"{block['heading']}:", " | ".join(block["lines"]))
    for warning in meta["warnings"]:
        print("Warning:", warning)
    print(meta["scope"])
    print(f"Known issues: {meta['known_issues_url']}")
    print(f"Source: {OWNER}, {LICENCE}. {URL} Retrieved {meta['retrieved_at']}")


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    data = run(argv)
    error = data.get("error")
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        print_text(data)
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main())
