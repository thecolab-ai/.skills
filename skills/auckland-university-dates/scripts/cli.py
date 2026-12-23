#!/usr/bin/env python3
"""Read the University of Auckland academic calendar, optionally by term code."""
import argparse
from collections import Counter
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import provenance, result_envelope, error_envelope

HOST = "www.auckland.ac.nz"
URL = "https://" + HOST + "/en/students/academic-information/important-dates.html"
OWNER = "University of Auckland"
CREDIT = "© University of Auckland. Private research and study or not-for-profit education only unless permitted."
ZONE = "Pacific/Auckland"
NOTICE = ("Only terms on the current page. Page update date unknown. TBC dates are unconfirmed. "
          "Exam periods do not identify individual exam slots. Entries outside term dates are shown as published.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch():
    body, _, final = nzfetch.fetch_bytes(URL, allowed_hosts=[HOST], timeout=20, max_bytes=1500000)
    if final != URL:
        raise ValueError("Unexpected calendar redirect")
    return body.decode("utf-8-sig")


def dates(value, year):
    if value == "TBC":
        return None, None
    parts = re.split(r"\s+[-–]\s+", value)
    if len(parts) == 2 and not re.search(r"[0-9]{4}$", parts[0]):
        parts[0] += " " + year
    if len(parts) > 2:
        raise ValueError("Multiple intervals")
    parsed = []
    for part in parts:
        d = datetime.strptime(part, "%A %d %B %Y").date()
        if part.split()[0] != d.strftime("%A") or str(d.year) != year:
            raise ValueError("Inconsistent weekday or year")
        parsed.append(d.isoformat())
    if parsed[0] > parsed[-1]:
        raise ValueError("Reversed range")
    return parsed[0], parsed[-1]


def clean(value):
    text = re.sub(r'</?a\b[^>]*>', '', value)
    if "<" in text or "\ufffd" in text or not html.unescape(text).strip():
        raise ValueError("Unreadable cell")
    return " ".join(html.unescape(text).split())


def term_rows(block, name, year, code, today):
    if block.count("<table") != 1 or block.count("</table>") != 1:
        raise ValueError("Missing or repeated table")
    table, = re.findall(r"<table\b[^>]*>.*?</table>", block, re.S)
    trs = re.findall(r"<tr\b[^>]*>.*?</tr>", table, re.S)
    if not trs or len(trs) != table.count("<tr") or len(trs) != table.count("</tr>"):
        raise ValueError("Incomplete date rows")
    hidden = r"<(?:s|strike|del)\b|\bhidden\b|line-through|display\s*:\s*none"
    if re.search(hidden, re.sub(r"<tr\b[^>]*>.*?</tr>", "", block, flags=re.S), re.I):
        raise ValueError("Hidden term")
    rows, skipped = [], []
    for pos, tr in enumerate(trs, 1):
        label = f"{code} row {pos}"
        try:
            if not re.fullmatch(r"<tr>\s*<td>.*?</td>\s*<td>.*?</td>\s*</tr>", tr, re.S):
                raise ValueError("Unexpected row markup")
            event, raw = re.findall("<td>(.*?)</td>", tr, re.S)
            event = clean(event)
            label += " " + event
            if re.search(hidden, tr, re.I):
                raise ValueError("Hidden event")
            raw = clean(raw)
            first, last = dates(raw, year)
            rows.append(dict(position=pos, event=event, published_date=raw, first_date=first,
                             last_date=last, past=last < today if last else None))
        except ValueError:
            skipped.append(label)
    counts = Counter(r["event"].casefold() for r in rows)
    verified = []
    for row in rows:
        if counts[row["event"].casefold()] != 1:
            skipped.append(f"{code} row {row['position']} repeated {row['event']}")
        else:
            verified.append(row)
    events = {r["event"].casefold(): r for r in verified}
    for key in (name.casefold() + " begins", name.casefold() + " ends", "exams", "lectures end", "study break"):
        if not any(key in event for event in events) and not any(key in item.casefold() for item in skipped):
            skipped.append(f"{code} unverified {key}")
    start = events.get(name.casefold() + " begins", {}).get("first_date")
    end = events.get(name.casefold() + " ends", {}).get("last_date")
    if start and end and start > end:
        raise ValueError("Reversed term boundaries")
    for row in verified:
        first, last = row["first_date"], row["last_date"]
        row["outside_term"] = (first < start or last > end) if start and end and first else None
    return verified, skipped, len(trs)


def parse(page, term, today):
    if ("</html>" not in page or re.search(r"""rel=['"]next['"]|>Load more""", page, re.I)
            or '<h2 id="Past-academic-dates">' not in page):
        raise ValueError("Calendar incomplete")
    main = page.split('<h2 id="Past-academic-dates">')[0]
    links = re.findall(r'<a href="#([^"]+)">([^<]+ \(Term code: [0-9]{4}\))</a>', main)
    sections = re.split(r'<h2 id="([^"]+)">([^<]+ \(Term code: [0-9]{4}\))</h2>', main)
    if (not links or list(zip(sections[1::3], sections[2::3])) != links
            or main.count("Term code:") != len(links) * 2 or main.count("<table") > len(links)):
        raise ValueError("Calendar terms do not match page index")
    results, codes, skipped = [], [], []
    total = 0
    for anchor, heading, body in zip(sections[1::3], sections[2::3], sections[3::3]):
        match = re.fullmatch(r"([A-Za-z ]+) (20[0-9]{2}) \(Term code: ([0-9]{4})\)", heading)
        if not match:
            raise ValueError("Unknown term heading")
        name, year, code = match.groups()
        if code in codes or anchor != name.lower().replace(" ", "") + year:
            raise ValueError("Ambiguous term heading")
        codes.append(code)
        if term and term != code:
            continue
        try:
            rows, omissions, count = term_rows(body, name, year, code, today)
        except ValueError as exc:
            skipped.append(f"{heading} ({exc})")
            continue
        total += count
        skipped.extend(omissions)
        if rows:
            results.append(dict(term=name, year=int(year), code=code, url=URL + "#" + anchor, events=rows))
    if term and term not in codes:
        raise Invalid("No matching term. Published codes " + ", ".join(codes))
    if not results:
        raise ValueError(f"No verified events. Skipped {skipped}")
    return results, codes, skipped, total


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--term", help="Four-digit term code. Omit for all published terms")
    parser.add_argument("--json", action="store_true")

    def meta():
        return provenance(URL, OWNER, licence=CREDIT)

    try:
        args = parser.parse_args(argv)
        if args.term is not None and not re.fullmatch("[0-9]{4}", args.term):
            raise Invalid("Use a four-digit term code")
        page = fetch()
        today = datetime.now(ZoneInfo(ZONE)).date().isoformat()
        rows, codes, skipped, count = parse(page, args.term, today)
        info = dict(meta(), timezone=ZONE, checked_on=today, page_updated=None, notice=NOTICE,
                    listed_codes=codes, terms_returned=len(rows), rows_in_readable_tables=count,
                    events_returned=sum(len(t["events"]) for t in rows), paging_complete=True,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)
        return result_envelope(rows, info)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), meta(), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Could not verify academic dates. {exc}", meta())


def main(argv):
    doc = lookup(argv)
    m = doc["meta"]
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif "error" in doc:
        print(doc["error"]["message"], URL, m["retrieved_at"], file=sys.stderr)
    else:
        print(CREDIT, URL, "retrieved", m["retrieved_at"])
        print(NOTICE, ZONE, m["checked_on"])
        print(m["terms_returned"], "of", len(m["listed_codes"]), "terms.",
              m["events_returned"], "events from", m["rows_in_readable_tables"], "readable rows.")
        if m["partial"]:
            print("Partial. Skipped or unverified", m["skipped_count"], *m["skipped"])
        for t in doc["results"]:
            print(t["term"], t["year"], t["code"], t["url"])
            for row in t["events"]:
                print(row["event"], row["published_date"], "(past)" if row["past"] else "",
                      "(outside term)" if row["outside_term"] else "")
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
