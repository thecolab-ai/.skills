#!/usr/bin/env python3
"""Read Australian Administrative Review Tribunal finalisation times."""
import argparse
import html
import json
import re
import sys
import unicodedata
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

URL = "https://www.art.gov.au/about-us/accountability-and-reporting/processing-times"
PUBLISHER = "Administrative Review Tribunal"
LICENCE = "Copyright ART, restricted use. See https://www.art.gov.au/copyright"
CATEGORIES = {
    "Bridging": "bridging", "Family": "family", "Nomination/Sponsor approval": "nomination",
    "Partner": "partner", "Permanent business": "permanent-business", "Skill linked": "skill-linked",
    "Student cancellation": "student-cancellation", "Student refusal": "student-refusal",
    "Temporary work": "temporary-work", "Visitor": "visitor", "Other": "other",
    "All migration case categories": "migration", "Protection (refugee)": "protection",
}
NOTE = ("From lodgement to finalisation for completed reviews. Excludes no-jurisdiction, "
        "character and citizenship cases. Historical figures cannot predict individual outcomes.")
DURATION = re.compile(r"([1-9]\d*) (days?|months?|years?)(?: and ([1-9]\d*) months?)?")
DATE = r"(\d{1,2} [A-Z][a-z]+ \d{4})"
PERIOD = rf"finalised between {DATE} and {DATE}"
SUMMARY = re.compile(
    rf"Of all (migration|protection \(refugee\)) reviews {PERIOD}, half were finalised within "
    r"([^.]*?) from [^.]*\(lodgement\)\. Most \(95%\) were finalised within ([^.]*?) from lodgement\."
)


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def category_key(value):
    aliases = {"refugee": "protection", "sponsor approval": "nomination"}
    for label, key in CATEGORIES.items():
        aliases[plain(label)] = aliases[plain(key)] = key
    return aliases.get(plain(value), value)


def clean(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def valid_percentiles(pair):
    durations = []
    for value in pair:
        match = DURATION.fullmatch(value)
        if not match:
            return False
        count, unit, extra = match.groups()
        if extra and not unit.startswith("year"):
            return False
        if unit.startswith("day"):
            durations.append(("days", int(count)))
        else:
            months = int(count) * (12 if unit.startswith("year") else 1) + int(extra or 0)
            durations.append(("months", months))
    # Compare calendar months directly. Across units reject only definite inversions.
    (unit50, half), (unit95, most) = durations
    if unit50 == unit95:
        return half <= most
    return half <= 31 * most if unit50 == "days" else 28 * half <= most


def parse(page, today, skipped=None):
    page = visible_html(page)
    if skipped is None:
        skipped = []
    # The site repeats the section for different screens. Never mix reporting windows.
    # The site search overlay has its own next page outside the two report copies.
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    sections = re.findall(r"<main\b[^>]*>(.*?)</main>", page, re.S | re.I)
    report = "\n".join(sections) if sections else page
    links = "\n".join(re.findall(r"<link\b[^>]*>", page, re.I))
    if (re.search(r"""\brel\s*=\s*(?:["'](?:[^"']*\s)?)?next\b""", report + links, re.I)
            or re.search(r"""<a\b[^>]*\bhref\s*=\s*["']?[^"'>]*[?&]page=\d+""", report, re.I)):
        raise ValueError("Paginated ART processing times")
    if page.count("<main") != len(sections):
        raise ValueError("Incomplete ART report")
    tables = re.findall(r"<table\b[^>]*>(.*?)</table>", report, re.S)
    prose = [clean(p) for p in re.findall(r"<p\b[^>]*>(.*?)</p>", report, re.S)]
    summaries = [m.groups() for p in prose if (m := SUMMARY.fullmatch(p))]
    periods = re.findall(PERIOD, " ".join(prose))
    if (not tables or len(tables) != report.count("<table") or len(set(map(clean, tables))) != 1
            or len(periods) != 3 * len(tables) or len(set(periods)) != 1
            or len(summaries) != 2 * len(tables) or len(set(summaries)) != 2):
        raise ValueError("Incomplete or inconsistent ART migration and protection sections")
    start, end = [datetime.strptime(s, "%d %B %Y").date() for s in periods[0]]
    if (end > today or start.day != 1 or (end + timedelta(days=1)).day != 1
            or (end.year - start.year) * 12 + end.month - start.month != 5):
        raise ValueError(f"Future or unexpected six-month ART period ending {end}")
    aggregate = {kind: (half, most) for kind, _, _, half, most in summaries}
    if set(aggregate) != {"migration", "protection (refugee)"}:
        raise ValueError("Missing review type summary")
    table = tables[0]
    rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    if len(rows) < len(CATEGORIES) or table.count("<tr") != len(rows):
        raise ValueError("Changed ART migration row count")
    header = [clean(x) for x in re.findall(r"<th\b[^>]*>(.*?)</th>", rows[0], re.S)]
    if header != ["Case category", "50% of cases finalised within", "95% of cases finalised within"]:
        raise ValueError("Changed ART case category or percentile headings")
    entries = [[clean(x) for x in re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)]
               for row in rows[1:]]
    counts = Counter(cells[0] for cells in entries if cells)
    values = {}
    for pos, cells in enumerate(entries, 1):
        category = cells[0] if cells else ""
        if (len(cells) != 3 or category not in CATEGORIES or category == "Protection (refugee)"
                or counts[category] != 1 or not valid_percentiles(cells[1:])):
            label = category if len(cells) >= 3 else clean(rows[pos])
            skipped.append(f"migration row {pos} ({label or 'unknown category'})")
            continue
        values[category] = tuple(cells[1:])
    total = "All migration case categories"
    if values.get(total) != aggregate["migration"]:
        raise ValueError("Missing or inconsistent ART migration total")
    protection = aggregate["protection (refugee)"]
    if valid_percentiles(protection):
        values["Protection (refugee)"] = protection
    else:
        skipped.append("Protection (refugee)")
    return [dict(category=c, key=k, p50=values[c][0], p95=values[c][1])
            for c, k in CATEGORIES.items() if c in values], start, end


def run(argv):
    parser = Parser(description=__doc__)
    command = parser.add_subparsers(required=True).add_parser("times")
    command.add_argument("--category", type=category_key, choices=list(CATEGORIES.values()))
    command.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        body, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={"www.art.gov.au"}, timeout=12,
                                             max_bytes=2_000_000, expect_json=False)
        if final != URL:
            raise ValueError("Unexpected ART redirect")
        page = body.decode("utf-8", "replace")
        today = datetime.now(timezone.utc).date()
        skipped = []
        rows, start, end = parse(page, today, skipped)
        results = [r for r in rows if not args.category or r["key"] == args.category]
        if not results:
            raise ValueError(f"Cannot verify {args.category}. Skipped {len(skipped)} — {', '.join(skipped)}")
    except (ValueError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        message = str(exc)
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message += " The Tribunal site may require an Australian connection."
        return error_envelope(code, message, provenance(URL, PUBLISHER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))
    meta = provenance(URL, PUBLISHER, licence=LICENCE, latest_data=end.isoformat())
    warnings = []
    if skipped:
        warnings.append(f"Skipped {len(skipped)} — unreadable or ambiguous data in {', '.join(skipped)}")
    if (today - end).days > 31:
        warnings.append("The reporting period ended over a month ago. A newer release may be available.")
    meta.update(total=len(rows) + len(skipped), skipped=skipped, skipped_count=len(skipped),
                returned=len(results), paging_complete=True, note=NOTE,
                period_start=start.isoformat(), period_end=end.isoformat(), warnings=warnings)
    return result_envelope(results, meta)


def main(argv):
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{PUBLISHER} | {LICENCE} | {URL}")
        print(f"Finalised {meta['period_start']} to {meta['period_end']}, retrieved {meta['retrieved_at']}")
        print(f"{meta['returned']} of {meta['total']} rows on one page. {NOTE}")
        for warning in meta["warnings"]:
            print(warning)
        for row in data["results"]:
            print(f"{row['category']} | 50% within {row['p50']} | 95% within {row['p95']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
