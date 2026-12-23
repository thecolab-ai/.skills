#!/usr/bin/env python3
"""Read the Fair Work Ombudsman's annual public holiday guide."""
import argparse
from datetime import date, datetime, timedelta, timezone
from html import unescape
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://www.fairwork.gov.au/employment-conditions/public-holidays"
OWNER = "Fair Work Ombudsman"
LICENCE = "CC BY-NC 4.0 https://creativecommons.org/licenses/by-nc/4.0/legalcode"
NOTICE = "© Fair Work Ombudsman www.fairwork.gov.au. Extracted, reformatted and filtered."
COVERAGE = ("Partial guide including capital cities and some regional holidays. "
            "Unlisted dates and local applicability are unknown. Dates and times are local.")
STATES = {
    "ACT": "Australian Capital Territory", "NSW": "New South Wales",
    "NT": "Northern Territory", "QLD": "Queensland", "SA": "South Australia",
    "TAS": "Tasmania", "VIC": "Victoria", "WA": "Western Australia",
}


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(html):
    return " ".join(unescape(re.sub(r"<[^>]*>", "", html)).split())


def holiday(text, year, state, note):
    when, _, name = text.partition(": ")
    if not name or ("*" in name and not note):
        raise ValueError(f"{state} holiday or footnote missing")
    if state == "VIC" and "date TBC" in when:
        day = None
    else:
        parsed = datetime.strptime(f"{when} {year}", "%A %d %B %Y").date()
        if parsed.strftime("%A") != when.split()[0]:
            raise ValueError(f"{state} weekday disagrees with date")
        day = parsed.isoformat()
    return {"state": state, "date": day, "when": when, "holiday": name,
            "footnote": note if "*" in name else None}


def parse_guide(html, year):
    title = f'<h1 class="page-title">{year} public holidays</h1>'
    stamp = re.search(r"Content last updated:\s*(\d{4}-\d\d-\d\d)", html)
    if html.count(title) != 1 or not stamp or "</html>" not in html or "\ufffd" in html:
        raise ValueError("Incomplete or unexpected annual guide")
    updated = date.fromisoformat(stamp[1])
    if updated.year < year - 1 or updated > datetime.now(timezone.utc).date() + timedelta(days=1):
        raise ValueError("Stale or future guide update date")
    sections = re.split(r"<h2\b[^>]*>(.*?)</h2>", html.split(title)[1], flags=re.S)
    rows = []
    seen = set()
    for heading, body in zip(sections[1::2], sections[2::2]):
        state = next((key for key, name in STATES.items() if name == plain(heading)), None)
        if not state:
            continue
        block = re.match(r"\s*<ul>(.*?)</ul>", body, re.S)
        if not block or state in seen or "<ul" in body[block.end():]:
            raise ValueError(f"Unexpected {state} list structure")
        seen.add(state)
        note = " ".join(plain(p) for p in re.findall(r"<p>(.*?)</p>", body, re.S)
                        if plain(p).startswith("*"))
        item = re.compile(r"<li\b[^>]*>(.*?)</li>", re.S)
        if item.sub("", block[1]).strip() or block[1].count("<li") != block[1].count("</li>"):
            raise ValueError(f"Malformed {state} list")
        entries = [holiday(plain(value), year, state, note) for value in item.findall(block[1])]
        dates = [entry["date"] for entry in entries if entry["date"]]
        if (len(dates) < 10 or dates[0] != f"{year}-01-01" or dates[-1] < f"{year}-12-25"
                or dates != sorted(set(dates))):
            raise ValueError(f"Incomplete or inconsistent {state} list")
        rows.extend(entries)
    if seen != STATES.keys():
        raise ValueError("Missing state or territory")
    return rows, stamp[1]


def lookup(args, url):
    html = nzfetch.fetch_text(url, timeout=10, allowed_hosts={"www.fairwork.gov.au"})
    rows, updated = parse_guide(html, args.year)
    selected = [r for r in rows if not args.state or args.state == r["state"]]
    results = [r for r in selected if not args.date or r["date"] == args.date]
    meta = provenance(url, OWNER, licence=LICENCE, latest_data=updated)
    meta.update(title=f"{args.year} public holidays", attribution=NOTICE, coverage=COVERAGE,
                guide_total=len(rows), returned=len(results), paging_complete=True,
                unconfirmed=[r for r in selected if r["date"] is None])
    if not results:
        meta["warning"] = "No matching date listed. Local holiday status unknown."
    return result_envelope(results, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("year", type=int, choices=(2026, 2027))
    parser.add_argument("--state", type=str.upper, choices=STATES)
    parser.add_argument("--date", help="local calendar date YYYY-MM-DD in the selected year")
    parser.add_argument("--json", action="store_true")
    url = ROOT
    try:
        args = parser.parse_args(argv)
        if args.date is not None:
            try:
                day = date.fromisoformat(args.date)
            except ValueError:
                raise InputError("Expected a valid YYYY-MM-DD")
            if day.isoformat() != args.date or day.year != args.year:
                raise InputError("Expected YYYY-MM-DD in the requested year")
        url = f"{ROOT}/{args.year}-public-holidays"
        payload = lookup(args, url)
    except InputError as exc:
        payload = error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        payload = error_envelope(code, f"network error: {exc}", provenance(url, OWNER),
                                 retry_after=getattr(exc, "retry_after", None))
    except ValueError as exc:
        payload = error_envelope(6, str(exc), provenance(url, OWNER))
    meta = payload["meta"]
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], url, meta["retrieved_at"], file=sys.stderr)
    else:
        print(meta["title"], url, NOTICE, LICENCE, sep="\n")
        print(f"Updated {meta['latest_data']} · Retrieved {meta['retrieved_at']}")
        print(f"{meta['returned']} of {meta['guide_total']} entries · Single page · {COVERAGE}")
        if "warning" in meta:
            print(meta["warning"])
        for row in payload["results"] + (meta["unconfirmed"] if args.date else []):
            print(row["state"], row["date"] or row["when"], row["holiday"], row["footnote"] or "")
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
