#!/usr/bin/env python3
"""Read the open and upcoming section of Creative New Zealand's funding calendar."""
import unicodedata
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
import nztime

SITE = "https://creativenz.govt.nz"
URL = SITE + "/funding-and-support/all-opportunities/funding-calendar"
OWNER = "Creative New Zealand"
NOTE = ("Published calendar only. Update date unknown. Rounds may change or be added. "
        "Check fund details for stages, earlier cutoffs, times and starred qualifications. "
        "A listed date does not confirm applications are open.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def round_dates(block, year):
    if re.search(r"<(?:del|s|strike)\b|line-through|�", block, re.I):
        raise ValueError("Withdrawn or damaged dates")
    lines = [clean(line) for line in re.findall(r"<li>(.*?)</li>", block, re.S)]
    if len(lines) != 3 or block.count("<li") != 3:
        raise ValueError("Missing or unexpected round fields")
    opening, closing, result = [line.split(": ", 1) for line in lines]
    if (opening[0] not in ("Applications open", "Expressions of interest open")
            or closing[0] != "Applications close" or result[0] not in ("Results due", "Results due by")
            or any(len(field) != 2 for field in (opening, closing, result))):
        raise ValueError("Unexpected date labels")
    start = datetime.strptime(opening[1], "%d %B %Y").date()
    end = datetime.strptime(closing[1], "%d %B %Y").date()
    if start > end or end.year != year:
        raise ValueError("Inconsistent opening or closing date")
    label = result[1].removesuffix("*")
    approximate = re.fullmatch(r"(?:early|mid|late) ([a-z]+ [0-9]{4})", plain(label))
    if approximate:
        month = datetime.strptime(approximate[1], "%B %Y")
        if (month.year, month.month) < (end.year, end.month):
            raise ValueError("Results precede closing month")
    elif datetime.strptime(label, "%d %B %Y").date() < end:
        raise ValueError("Results precede closing date")
    return dict(opening_type=opening[0], opens=start.isoformat(), applications_close=end.isoformat(),
                results_label=result[0], results_due=result[1])


def site_notices(page):
    """Keep the publisher's header alerts separate from the calendar introduction."""
    notices = []
    for banner in re.findall(r'<div class="component header-notification">(.*?)</div>', page, re.S):
        if re.search(r"<(?:del|s|strike)\b|line-through|�", banner, re.I):
            continue
        for paragraph in re.findall(r"<p>(.*?)</p>", banner, re.S):
            # Inline spans can split a word. The close button follows the paragraphs.
            line = clean(re.sub(r"</?span\b[^>]*>", "", paragraph, flags=re.I))
            if line:
                notices.append(line)
    return notices


def parse(page, today):
    page = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.I | re.S)
    if ('<title>Funding calendar | Creative New Zealand</title>' not in page or "</html>" not in page
            or f'<link rel="canonical" href="{URL}"' not in page or re.search(r"""\brel\s*=\s*['"]?next\b""", page, re.I)):
        raise ValueError("Unexpected or incomplete funding calendar")
    stamp_match, = re.finditer(r"See the key dates for (\d{4}) funds and opportunities\.", page)
    stamp = stamp_match[1]
    year = int(stamp)
    if year > today.year + 1:
        raise ValueError("Unexpected calendar year")
    section, = re.findall(r'<h2>Open and upcoming funding rounds.*?</h2>(.*?)<h2>Closed funding rounds', page, re.S)
    intro = page[stamp_match.end():].split("<h2>Open and upcoming", 1)[0]
    calendar_notes = [line for p in re.findall(r"<p>(.*?)</p>", intro, re.S)
                      if (line := clean(p)) and line != "On this page:"]
    damaged = re.compile(r"<(?:del|s|strike)\b|line-through|�", re.I)
    if damaged.search(intro) or re.search(r"service unavailable|unable to load|down for maintenance", intro + section, re.I):
        raise ValueError("Cannot verify calendar notices")
    if not section.strip():
        if re.search(r"[?&]page=|service unavailable|unable to load", page, re.I):
            raise ValueError("Unverified funding calendar")
        return stamp, [], [], calendar_notes, site_notices(page)
    blocks = re.split(r"<h3>(.*?)</h3>", section, flags=re.S)
    if (clean(blocks[0]) or len(blocks) == 1 or section.count("<h3") != len(blocks) // 2
            or section.count("<ul") != section.count("</ul>")):
        raise ValueError("Unexpected fund headings or lists")
    rows, skipped = [], []
    for pos, (heading, body) in enumerate(zip(blocks[1::2], blocks[2::2]), 1):
        name = clean(heading)
        parts = re.split(r"<ul>(.*?)</ul>", body, flags=re.S)
        shared = heading + "".join(parts[::2])
        if body.count("<ul") != len(parts) // 2 or "<li" in shared:
            raise ValueError("Unrecognised round list")
        links = re.findall(r'<a href="(/funding-and-support/all-opportunities/[a-z0-9-]+)">', body)
        if not name or damaged.search(shared) or len(parts) == 1 or len(links) != body.count("<a ") or len(links) > 1:
            name = name or f"Fund {pos}"
            for number in range(1, max(1, len(parts) // 2) + 1):
                skipped.append(f"{name} (listing {number})")
            continue
        notes, rounds = [], []
        for index, before in enumerate(parts[::2]):
            label = None
            invalid_label = False
            for para in re.findall(r"<p>(.*?)</p>", before, re.S):
                line = clean(para)
                match = re.fullmatch(r"\d{4}(?:/\d\d)? round(?: (\S+))?", plain(line))
                if match:
                    if label or index == len(parts) // 2:
                        raise ValueError("Unexpected round label")
                    label = line
                    invalid_label = not (match[1] or "").isdecimal()
                elif line and "<a " not in para:
                    notes.append(line)
            if clean(re.sub(r"<p>.*?</p>", "", before, flags=re.S)):
                raise ValueError("Unrecognised calendar text")
            if index < len(parts) // 2:
                try:
                    if invalid_label or (not label and len(parts) > 3):
                        raise ValueError("Missing or unreadable round label")
                    rounds.append(dict(round=label, **round_dates(parts[2 * index + 1], year)))
                except ValueError:
                    label = label or f"listing {index + 1}"
                    skipped.append(f"{name} ({label})")
        for item in rounds:
            rows.append(dict(fund=name, **item, notes=notes, fund_url=SITE + links[0] if links else None,
                             closing_date_passed=item["applications_close"] < today.isoformat()))
    if len({(r["fund"], plain(r["round"])) for r in rows}) != len(rows):
        raise ValueError("Duplicate funding rounds")
    if not rows:
        raise ValueError("Empty calendar")
    return stamp, rows, skipped, calendar_notes, site_notices(page)


def read_text(url):
    raw, _, final = nzfetch.fetch_bytes(url, expect_json=False,
                                      allowed_hosts={"creativenz.govt.nz"}, timeout=15, max_bytes=2_000_000)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != expected.scheme or actual.hostname != expected.hostname
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")
            or actual.query != expected.query):
        raise ValueError("Redirect changed the requested page or filters")
    return raw.decode("utf-8")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--fund", help="Part of the published fund name")
    parser.add_argument("--json", action="store_true")
    retry = None
    try:
        args = parser.parse_args(argv)
        if args.fund is not None and not plain(args.fund):
            raise Invalid("Enter a fund name or omit --fund")
        page = read_text(URL)
        today = nztime.now().date()
        stamp, rows, skipped, calendar_notes, notices = parse(page, today)
        term = plain(args.fund)
        matches = [r for r in rows if term in plain(r["fund"])]
        if rows and not matches:
            if skipped:
                raise ValueError("Cannot verify a match. Skipped " + ", ".join(skipped))
            raise Invalid("No matching fund in the open and upcoming section")
        meta = provenance(URL, OWNER, licence="Copyright Creative NZ. Reuse terms unknown.", latest_data=stamp)
        warning = NOTE
        if not rows:
            warning = "No rounds listed. Availability unknown. " + warning
        elif not skipped and all(r["closing_date_passed"] for r in rows):
            warning = "All listed closing dates have passed. " + warning
        meta.update(total=len(rows) + len(skipped), returned=len(matches), paging_complete=True, timezone="Pacific/Auckland",
                    skipped=skipped, skipped_count=len(skipped), partial=bool(skipped), calendar_notes=calendar_notes,
                    site_notices=notices, as_of=today.isoformat(), warning=warning)
        return result_envelope(matches, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = str(exc), exc.retry_after
    except ValueError as exc:
        code, message = 6, f"Could not verify arts funding calendar: {exc}"
    return error_envelope(code, message, provenance(URL, OWNER), retry_after=retry)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, URL, "retrieved", meta["retrieved_at"])
        print("{latest_data} calendar | {returned} of {total} rounds | NZ dates as of {as_of}".format(**meta))
        print(meta["warning"])
        if meta["partial"]:
            print("Skipped", meta["skipped_count"], "|", ", ".join(meta["skipped"]))
        for notice in meta["site_notices"]:
            print("Site notice |", notice)
        for note in meta["calendar_notes"]:
            print("Calendar note |", note)
        for row in data["results"]:
            print(row["fund"], row["round"] or "", row["fund_url"] or "")
            print(row["opening_type"], row["opens"], "| Applications close", row["applications_close"],
                  "|", row["results_label"], row["results_due"])
            if row["closing_date_passed"]:
                print("Published closing date has passed.")
            for note in row["notes"]:
                print("Calendar note |", note)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
