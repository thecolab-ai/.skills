#!/usr/bin/env python3
"""Read Hanmer Connection's published coach timetable in both directions."""
import argparse
import unicodedata
from collections import Counter
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page
import nzfetch

HOME = "https://www.hanmerconnection.co.nz/"
URL = HOME + "daily-service"
OWNER = "Hanmer Connection"
DIRECTIONS = ("Christchurch to Hanmer Springs", "Hanmer Springs to Christchurch")
NOTE = ("Published daily timetable, New Zealand local time (Pacific/Auckland). "
        "No effective date. Freshness, holiday variations and operation on any given day unknown.")
STRUCK = re.compile(r"<(?:s|strike|del)\b|line-through|display:\s*none|\shidden\b", re.I)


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


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def page(url):
    raw = nzfetch.fetch_text(url, allowed_hosts=[urlsplit(url).hostname], timeout=15, max_bytes=300_000, same_page=True)
    text = re.sub(r"<!--.*?-->|<(script|svg|style)\b.*?</\1>", "", raw, flags=re.S | re.I)
    if "</html>" not in text or re.search("pagination|load more", text, re.I):
        raise ValueError("Incomplete or paged document")
    empty_page.no_next_page(text)
    return text


def stops(block, direction, skipped):
    answer, = re.findall(r'(<div class="faq__answer typography"[^>]*>.*?</div>)', block, re.S)
    opening, body = answer.split(">", 1)
    if STRUCK.search(opening) or clean(re.sub(r"<p\b.*?</p>", "", body, flags=re.S)):
        raise ValueError("Unrecognised schedule layout")
    items = []
    for paragraph in re.findall(r"<p\b[^>]*>.*?</p>", body, re.S):
        lines = re.split(r"<br\s*/?>", paragraph, flags=re.I)
        # Split only complete stop entries. Preserve any withdrawal on the parent.
        if len(lines) > 1 and not STRUCK.search(paragraph) and all(" - " in clean(x) for x in lines):
            items.extend(lines)
        else:
            items.append(paragraph)
    rows = []
    for pos, item in enumerate(items, 1):
        label, _, clock = clean(item).rpartition(" - ")
        if not label and clock.endswith(" -"):
            label, clock = clock[:-2], ""
        if (not label or " - " in label or re.search(r"\d[.:]\d{2}", label)
                or STRUCK.search(item) or "\ufffd" in label
                or not re.fullmatch(r"(?:0?[1-9]|1[0-2])[.:][0-5]\d(?:am|pm)", clock, re.I)):
            skipped.append(f"{direction} #{pos}: {label or 'unreadable stop or time'}")
            continue
        rows.append(dict(direction=direction, position=pos, stop=label, time=clock))
    counts = Counter(r["stop"].casefold() for r in rows)
    out = []
    for row in rows:
        if counts[row["stop"].casefold()] != 1:
            skipped.append(f"{direction} #{row['position']}: repeated {row['stop']}")
        else:
            out.append(row)
    return out, len(items)


def timetable(text, meta):
    if "<h1>Daily Scenic Service</h1>" not in text or "<h2>Departures &amp; Arrivals</h2>" not in text:
        raise ValueError("Unrecognised daily service")
    sections = text.split('<div class="faq__item">')[1:]
    paragraphs = [clean(p) for p in re.findall(r"<p\b[^>]*>.*?</p>", text, re.S) if not STRUCK.search(p)]
    rule, = [p for p in paragraphs if "does not stop" in p and "booking" in p]
    airport = [p for p in paragraphs if "Christchurch Airport" in p and "charge per person" in p]
    skipped, issues, rows = [], [], []
    if len(airport) != 1 or not re.search(r"extra \$\d+(?:\.\d{2})? charge per person", airport[0]):
        issues.append("Airport charge or conditions unknown")
        airport = []
    total = 0
    for direction in DIRECTIONS:
        matches = [s for s in sections if f"<h5>{direction}</h5>" in s]
        if len(matches) != 1:
            issues.append(f"{direction}: missing or repeated direction")
            continue
        try:
            records, count = stops(matches[0], direction, skipped)
        except ValueError:
            issues.append(f"{direction}: cannot verify stop list")
            continue
        total += count
        rows.extend(records)
        if not records:
            issues.append(f"{direction}: no readable stops")
    if text.count('class="faq__answer typography"') != len(sections):
        issues.append("Unverified timetable blocks")
    if len(sections) != len(DIRECTIONS):
        issues.append("Changed number of schedule sections")
    if not rows:
        raise ValueError("No verifiable schedules")
    for anchor in ("Bus Interchange", "Hanmer Springs", "Christchurch Airport", "Rolleston Ave"):
        if not any(r["stop"].startswith(anchor) for r in rows):
            issues.append(f"No verified stop for {anchor}")
    for stop, count in Counter(r["stop"] for r in rows).items():
        if count == 1:
            issues.append(f"Only one direction verified for {stop}")
    meta.update(total=total, skipped=skipped, skipped_count=len(skipped), warnings=issues,
                booking_condition=rule, airport_condition=airport[0] if airport else None,
                currency="NZD", timezone="Pacific/Auckland", note=NOTE, latest_data=None,
                paging_complete=True, service="Daily Scenic Service")
    return rows


def fare(meta):
    meta.update(fare_source_url=HOME, advertised_adult_return=None)
    try:
        home = page(HOME)
        label, = [clean(h) for h in re.findall(r"<h2\b[^>]*>.*?</h2>", home, re.S)
                  if "Daily Scenic Service" in clean(h) and not STRUCK.search(h)]
        if not re.fullmatch(r"Daily Scenic Service \$[0-9]+(?:\.[0-9]{2})? Adult Return", label):
            raise ValueError("Unexpected fare label")
        meta.update(advertised_adult_return=label, fare_retrieved_at=provenance(HOME, OWNER)["retrieved_at"])
    except (ValueError, nzfetch.FetchError) as exc:
        meta["warnings"].append(f"Advertised adult return unknown ({exc})")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--stop", help="Case-insensitive part of the published stop, e.g. Airport")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        query = plain(args.stop)
        if args.stop is not None and not query:
            raise Invalid("Supply a stop name or omit --stop")
        text = page(URL)
        meta = provenance(URL, OWNER)
        rows = timetable(text, meta)
        results = [r for r in rows if query in plain(r["stop"])]
        meta.update(returned=len(results), partial=bool(meta["warnings"] or meta["skipped"]))
        if not results:
            if meta["partial"]:
                return error_envelope(6, "No match in incomplete schedule", meta)
            return error_envelope(2, "No matching stop in this schedule", meta)
        fare(meta)
        meta["partial"] = bool(meta["warnings"] or meta["skipped"])
        return result_envelope(results, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc),
                              provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify Hanmer Connection timetable: {exc}", provenance(URL, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, URL, "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "stop times.", NOTE)
        if m["partial"]:
            print("Partial", *m["warnings"], *m["skipped"], sep=" | ")
        for row in data["results"]:
            print(row["direction"], row["stop"], row["time"], sep=" | ")
        print(m["booking_condition"])
        print("NZD", m["airport_condition"] or "Airport charge unknown")
        print(HOME, "NZD", m["advertised_adult_return"] or "Adult return unknown",
              m.get("fare_retrieved_at", ""))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
