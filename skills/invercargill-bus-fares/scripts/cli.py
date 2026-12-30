#!/usr/bin/env python3
"""Read Invercargill BusSmart fares and Hop on Saturdays exceptions."""
import argparse
from collections import Counter
from datetime import datetime, timedelta
import html
import json
from pathlib import Path
import re
import sys
import time
import unicodedata
from urllib.parse import urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
import nztime

HOST = "www.icc.govt.nz"
BASE = f"https://{HOST}/services/buses/"
URL = BASE + "02-bus-fares"
TRIAL = BASE + "hop-on-saturdays"
OWNER = "Invercargill City Council"
FARES = ["Children under 13", "Youth (ages 13–18)", "Adults (ages 19–59)", "Senior (ages 60+)",
         "Community Connect concession holders", "Super Gold holders concession (off-peak)*"]


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def text(s):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", s)).split())


def table(page, heading, columns):
    headings = re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)
    if (page.count("</html>") != 1 or page.count("<table") != 1
            or [plain(text(h)) for h in headings] != [plain(heading)]
            or re.search(r"""rel\s*=\s*['"]?next\b|[?&](?:amp;)?page=\d+|load more|next page"""
                         r"|<title>[^<]*(?:unavailable|maintenance|error)", page, re.I)
            or re.search(r"(?:bus fares|fare table|hop on saturdays) (?:are |is )?(?:temporarily )?unavailable"
                         r"|unable to load (?:bus fares|fare table|hop on saturdays)", text(page), re.I)):
        raise ValueError("Incomplete page")
    before, body, after = re.split(r"</?table>", page)
    head, *rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", body, re.S)
    if (len(rows) + 1 != body.count("<tr") or not rows
            or text(re.sub(r"<tr\b[^>]*>.*?</tr>", "", body, flags=re.S))
            or [plain(text(c)) for c in re.findall(r"<th>(.*?)</th>", head, re.S)] != list(map(plain, columns))):
        raise ValueError("Changed bus table")
    result = []
    for row in rows:
        values = [text(c) for c in re.findall(r"<td>(.*?)</td>", row, re.S)]
        if (row.count("<td") != len(columns) or len(values) != len(columns) or not all(values)
                or " ".join(values) != text(row) or "�" in row):
            # Keep the label for reporting, never a partial set of prices.
            first = re.match(r"\s*<td\b[^>]*>(.*?)</td>", row, re.S)
            values = [text(first[1])] if first else []
        result.append(values)
    return before, result, after


def unique_rows(rows, expected, kind, skipped):
    """Keep only identifiable rows. Two conflicting entries cannot establish a fare."""
    if len(rows) < len(expected):
        raise ValueError(f"Incomplete {kind} table")
    keys = [plain(row[0]) if row else "" for row in rows]
    counts = Counter(keys)
    missing = [str(value) for key, value in expected.items() if key not in counts]
    for pos, (key, row) in enumerate(zip(keys, rows), 1):
        label = row[0] if row and row[0] else "unknown"
        if key not in expected or counts[key] != 1:
            detail = f"{kind} row {pos} ({label})"
            if missing:
                detail += ". Unverified: " + ", ".join(missing)
                missing = []
            skipped.append(detail)
            continue
        yield pos, expected[key], row


def fares(page):
    before, rows, after = table(page, "Bus fares", ["Passenger", "Bee Card fare", "Cash fare"])
    output, skipped = [], []
    expected = {plain(p): p for p in FARES}
    for pos, passenger, row in unique_rows(rows, expected, "fare", skipped):
        if len(row) != 3 or any(not re.fullmatch(r"FREE|\$[0-9]+\.[0-9]{2}", fee) for fee in row[1:]):
            skipped.append(f"fare row {pos} ({passenger})")
            continue
        output.append(dict(passenger=row[0], bee_card=row[1], cash=row[2]))
    if not output:
        raise ValueError("No readable fares")
    scope = text(before.split('class="mc-rich-text__actual prebem-shim">')[-1])
    notes = text(after.split("</article>")[0])
    if (not scope.startswith("These fares apply") or "</article>" not in after
            or "�" in scope + notes or not re.search(r"\b(?:one|\d+) (?:hours?|minutes?)\b", notes, re.I)
            or not all(k in notes for k in
                       ("*Super Gold", "Saturday", "transfer", "Tag on and tag off", "separate fare"))):
        raise ValueError("Missing fare conditions")
    return dict(section="Regular fares", url=URL, scope=scope, conditions=notes,
                rows=output, skipped=skipped)


def travel_faq(after, skipped):
    questions = {
        "Who can travel for free?", "Which bus services are free?",
        "Can I catch the bus more than once on a Saturday?", "Will the usual Saturday timetable apply?",
        "Will Hop on Saturdays continue when Motu Move is introduced?",
    }
    wanted = {plain(q) for q in questions}
    answers = []
    for section in re.findall(r'<section class="mc-accordion__section">(.*?)</section>', after, re.S):
        heading = re.search(r'<span class="mc-accordion__heading-text">(.*?)</span>', section, re.S)
        if heading and plain(text(heading[1])) in wanted:
            answer = " ".join(text(p) for p in re.findall(r"<p\b[^>]*>(.*?)</p>", section, re.S))
            if answer and "�" not in answer:
                answers.append(dict(question=text(heading[1]), answer=answer))
            else:
                skipped.append(f"FAQ ({text(heading[1])})")
    return answers


def trial(page, today):
    before, rows, after = table(page, "Hop on Saturdays", ["Date", "Bus fares"])
    paragraphs = [text(p) for p in re.findall(r"<p>(.*?)</p>", before, re.S)]
    scope, = [p for p in paragraphs if p.startswith("From Saturday,")]
    card, = [p for p in paragraphs if "bus card or payment" in p]
    bounds = re.fullmatch(r"From Saturday, (\d+ \w+ \d{4}), until Saturday, (\d+ \w+ \d{4}), "
                          r"all Invercargill BusSmart services are free on Saturdays, excluding public holidays\.", scope)
    if not bounds or "�" in card:
        raise ValueError("Cannot verify Saturday trial period")
    start, end = [datetime.strptime(s, "%d %B %Y").date() for s in bounds.groups()]
    count = (end - start).days // 7 + 1
    if start.weekday() != 5 or end.weekday() != 5 or not 1 <= count <= len(rows):
        raise ValueError("Missing Saturday or invalid trial dates")
    # Labels omit the year. Resolve them from the stated interval, never by
    # adding a week for every row (a stray row would shift all later dates).
    days = [start + timedelta(days=i) for i in range(0, (end - start).days + 1, 7)]
    expected = {plain(f"Saturday, {day.day} {day:%B}"): day for day in days}
    if len(expected) != count:
        raise ValueError("Ambiguous Saturday years")
    output, skipped = [], []
    for pos, day, row in unique_rows(rows, expected, "Saturday", skipped):
        if len(row) != 2 or not (row[1] == "Free travel" or row[1].endswith("no bus services")):
            skipped.append(f"Saturday row {pos} ({day.isoformat()})")
            continue
        output.append(dict(date=day.isoformat(), notice=row[1], date_passed=day < today))
    if not output:
        raise ValueError("No readable Saturdays")
    return dict(section="Hop on Saturdays", url=TRIAL, scope=scope, conditions=card,
                skipped=skipped, faq=travel_faq(after, skipped),
                start=start.isoformat(), end=end.isoformat(), trial_ended=end < today, rows=output)


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=450_000)
    target = urlsplit(final)
    if (target.scheme != "https" or target.netloc != HOST or target.query
            or target.path.removesuffix("/") != urlsplit(url).path):
        raise ValueError("Redirect changed the fare page")
    return body.decode("utf-8")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        try:
            parser.parse_args(argv)
        except SystemExit as exc:
            if not exc.code:
                return 0
            data = error_envelope(2, "Use --json or omit arguments", provenance(url, OWNER))
        else:
            regular = fares(fetch(url))
            url = TRIAL
            time.sleep(7)
            special = trial(fetch(url), nztime.now().date())
            warning = ("Regular table undated. Saturday notices apply only to listed dates and take priority. "
                       "Live service and eligibility unknown.")
            if special["trial_ended"]:
                warning = "Saturday trial dates are past. " + warning
            skipped = regular["skipped"] + special["skipped"]
            if skipped:
                warning += f" Skipped {len(skipped)}: " + ", ".join(skipped) + "."
                warning += " Fares and service for skipped entries are unknown."
            meta = provenance(URL, OWNER, licence="© Invercargill City Council")
            meta.update(timezone="Pacific/Auckland", currency="NZD", warning=warning, latest_data=None,
                        trial_url=TRIAL, paging_complete=True, total=len(regular["rows"]) + len(special["rows"]))
            data = result_envelope([regular, special], meta)
    except (ValueError, OverflowError, nzfetch.FetchError) as exc:
        code = 6
        message = f"Cannot verify fare or trial tables. {exc}"
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) or exc.status == 405 else 5
            message = f"network error: {exc}. Fares unknown."
            if code == 4 and not exc.limited:
                message += " Council may refuse cloud servers. Try a home connection."
        data = error_envelope(code, message, provenance(url, OWNER), retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(url, data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, "retrieved", meta["retrieved_at"], "|", meta["total"], "rows | NZD | Pacific/Auckland")
        print(meta["warning"])
        for section in data["results"]:
            print(section["section"], section["url"], section["scope"], section["conditions"], sep="\n")
            for row in section["rows"]:
                print(" | ".join(f"{k}={v}" for k, v in row.items()))
            for entry in section.get("faq", []):
                print(entry["question"], entry["answer"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
