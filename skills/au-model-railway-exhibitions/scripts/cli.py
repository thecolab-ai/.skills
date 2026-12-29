#!/usr/bin/env python3
"""Read the Exhibitions & Expos section of the Australian Model Railway Magazine diary."""
import html, re, unicodedata
import argparse
from collections import Counter
from datetime import datetime, timedelta
import json
from pathlib import Path
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from source_markup import visible_html

URL = "https://australianmodelrailwaymagazine.com.au/diary.php"
OWNER = "Australian Model Railway Magazine"
STATES = ("ACT", "NSW", "NT", "QLD", "SA", "TAS", "VIC", "WA")
NOTE = ("Listed dates and general hours in venue local time. Past listings may remain. "
        "Special sessions, changes, cancellations and unlisted events unknown. Personal non-commercial use only.")
DATE = re.compile(r"([A-Z][A-Z .’'\-]+) [–-] ([A-Z]{2,3})\. ([A-Z][a-z]+) "
                  r"([0-9]{1,2})(?:[–-]([0-9]{1,2}))?, ([0-9]{4})\. ")
TIME = r"(?:1[012]|[1-9])(?:[.:][0-5][0-9])?(?:am|pm)"
RANGE = rf"{TIME}(?:-|–| to ){TIME} \([A-Z][a-z]{{2}}(?: & [A-Z][a-z]{{2}})*\)"

NEXT_LINK = re.compile(r"""\srel\s*=\s*(?:["'](?:[^"'<>]*\s)?next(?=["'\s])|next(?=[\s>]))""", re.I)


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(raw):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", raw)).split())


def hours(line, start, end):
    phrases = re.findall(r"\bOpen:?\s*(.*?)(?:\.(?=\s|$)|$)", line)
    if len(phrases) != 1 or not re.fullmatch(rf"{RANGE}(?:, {RANGE})*", phrases[0]):
        return None
    days = re.findall(r"\b[A-Z][a-z]{2}\b", phrases[0])
    if days != [(start + timedelta(days=i)).strftime("%a") for i in range((end - start).days + 1)]:
        return None
    return phrases[0]


def venue(details):
    """Keep only a recognisable venue sentence, excluding contacts and admission text."""
    before_hours = re.split(r"\b(?:Open|Contact|Enquiries|Further|Admission|Adults|Website|Email|Phone|Tel|Mobile|Tickets)\b",
                            details, maxsplit=1, flags=re.I)[0]
    for sentence in re.split(r"(?<!\bSt)\.\s+|\.$", before_hours):
        # A parenthetical entry street may lack a closing bracket in the diary.
        candidate, _, note = sentence.rsplit(" at ", 1)[-1].partition(" (")
        candidate = candidate.strip(" ,")
        if note.lower().startswith("entry via "):
            candidate += ", " + note.partition(")")[0].strip()
        if (len(candidate) <= 160
                and re.search(r"\b(?:Hall|College|School|Centre|Stadium|Showgrounds?|Racecourse|PCYC)\b", candidate)
                and not re.search(r"[@$:\ufffd]|https?\b|www\.|\d[\d ().-]{6,}\d|\b(?:Exhibition|Expo|Show)\b",
                                  candidate, re.I)):
            return candidate
    return None


def listing(block):
    if (block.count("<li>") != 1 or block.count("</ul>") != 1 or
            re.search(r"<(?:s|strike|del)\b|line-through|display\s*:\s*none|\shidden\b", block, re.I)):
        raise ValueError("Missing, repeated or withdrawn listing")
    line = clean(block)
    match = DATE.match(line)
    if not match or match[2] not in STATES or DATE.search(line, match.end()):
        raise ValueError("Unrecognised place, state or dates")
    town, state, month, first, last, year = match.groups()
    start = datetime.strptime(f"{year} {month} {first}", "%Y %B %d").date()
    end = start.replace(day=int(last or first))
    if end < start:
        raise ValueError("Reversed dates")
    return dict(town=town, state=state, start=start.isoformat(), end=end.isoformat(),
                opening_hours=hours(line, start, end), venue=venue(line[match.end():]))


def parse(page, today):
    page = visible_html(page)
    page = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.S | re.I)
    if ("</html>" not in page or NEXT_LINK.search(page)
            or re.search(r'load more|pagination|<a\b[^>]*\bhref\s*=[^>]*(?:[?&]|&amp;)page=\d', page, re.I)):
        raise ValueError("Incomplete or paginated diary")
    credit, = re.findall(r"© Copyright [0-9]{4} SCR Publications\. All rights reserved\.", clean(page))
    sections = re.findall(r"<section\b.*?</section>", page, re.S)
    if len(sections) != page.count("<section") or len(sections) != page.count("</section>"):
        raise ValueError("Incomplete sections")
    labels = [clean(s) for s in sections]
    stamp, = [v for v in labels if v.startswith("Diary Updated ")]
    updated = datetime.strptime(stamp, "Diary Updated %B %Y").date()
    age = (today.year - updated.year) * 12 + today.month - updated.month
    if age < 0:
        raise ValueError("Diary update month in future")
    left, = [i for i, v in enumerate(labels) if v == "Exhibitions & Expos"]
    right, = [i for i, v in enumerate(labels) if v == "Seminars & Conventions"]
    blocks = sections[left+1:right]
    if not blocks or any('class="mbr-section article content9 ' in b for b in blocks):
        raise ValueError("Changed exhibition section")
    items, skipped = [], []
    for pos, block in enumerate(blocks, 1):
        try:
            items.append((pos, listing(block)))
        except ValueError as exc:
            heading = re.match(r"^([A-Z][A-Z .’'–-]*?) [–-] [A-Z]{2,3}\.", clean(block))
            skipped.append(dict(position=pos, town=heading[1] if heading else None, reason=str(exc)))
    counts = Counter(tuple(r.values()) for _, r in items)
    rows = []
    for pos, row in items:
        if counts[tuple(row.values())] != 1:
            skipped.append(dict(position=pos, town=row["town"], reason="Repeated exhibition details"))
        else:
            rows.append(row)
    if blocks and not rows:
        raise ValueError("No verifiable exhibition listings")
    return rows, skipped, updated.strftime("%Y-%m"), credit, len(blocks), age


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--state", choices=STATES, type=str.upper)
    parser.add_argument("--town", help="Part of the listed town")
    parser.add_argument("--venue", help="Part of the printed venue or address")
    parser.add_argument("--month", help="Calendar month YYYY-MM")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = plain(args.town or "")
        if args.town is not None and not term:
            raise Invalid("Supply a town name")
        place = plain(args.venue)
        if args.venue is not None and not place:
            raise Invalid("Supply a venue or address")
        if args.month is not None and not re.fullmatch(r"[1-9][0-9]{3}-(?:0[1-9]|1[012])", args.month):
            raise Invalid("Use YYYY-MM for month")
        body, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={"australianmodelrailwaymagazine.com.au"},
                                             timeout=15, max_bytes=1500000)
        if final.rstrip("/") != URL.rstrip("/"):
            raise ValueError("Unexpected redirect away from the requested source")
        page = body.decode("utf-8", "replace")
        rows, skipped, period, credit, total, age = parse(page, datetime.now(ZoneInfo("Australia/Sydney")).date())
        candidates = [r for r in rows if term in plain(r["town"])
                      and (not args.state or args.state == r["state"])
                      and (not args.month or r["start"][:7] == args.month)]
        matches = [r for r in candidates if place in plain(r["venue"])]
        unknown_venues = [r["town"] for r in candidates if not r["venue"]]
        meta = provenance(URL, OWNER, licence=credit, latest_data=period)
        meta.update(total=total, returned=len(matches), skipped_count=len(skipped), skipped=skipped,
                    unknown_hours=sum(not r["opening_hours"] for r in matches), paging_complete=True,
                    unknown_venues=unknown_venues,
                    partial=bool(skipped or unknown_venues or any(not r["opening_hours"] for r in matches)), note=NOTE)
        if age > 3:
            meta["note"] += " Diary update over three months old. Listings may be stale."
        if not matches:
            if skipped or (place and unknown_venues):
                return error_envelope(6, "No verified match in incomplete diary", meta)
            return error_envelope(2, "No match in the listed exhibitions", meta)
        return result_envelope(matches, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Australia/Sydney time zone", provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify exhibition diary: {exc}", provenance(URL, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
        if m.get("skipped") or m.get("unknown_venues"):
            print("Skipped", m["skipped_count"], m["skipped"], "unknown venues", m["unknown_venues"], file=sys.stderr)
    else:
        print(OWNER, URL, "updated", m["latest_data"], "retrieved", m["retrieved_at"])
        print(m["licence"], m["note"])
        print("{returned} matches from {total} listings | single page".format(**m))
        if m["partial"]:
            print("Partial. Unknown hours", m["unknown_hours"], "unknown venues", m["unknown_venues"],
                  "skipped", m["skipped_count"], m["skipped"])
        for r in data["results"]:
            print(r["state"], r["town"], r["start"], r["end"], r["opening_hours"] or "Hours unknown",
                  r["venue"] or "Venue unknown", sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
