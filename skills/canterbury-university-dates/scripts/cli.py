#!/usr/bin/env python3
"""Read the University of Canterbury key dates timeline."""
import html
import unicodedata
import argparse
from collections import Counter
from datetime import datetime, date
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import provenance, result_envelope, error_envelope

HOST = "www.canterbury.ac.nz"
URL = "https://" + HOST + "/study/study-support-info/dates-and-timetables/key-university-dates"
OWNER = "University of Canterbury"
LICENCE = "UC copyright. Prior express written permission required for copying, distribution or commercial use."
NOTE = ("Pacific/Auckland. Visible timeline only. Earlier dates may have been removed. Dates may change "
        "and individual courses can differ. Keep exam exceptions with their periods.")
ITEM = "cmp-timeline-ordered-item"


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def event_text(value):
    wording = plain(value)
    wording = re.sub(r"\b(?:exams?|examinations?)\b", "examination", wording)
    for number, name in (("1", "one"), ("2", "two")):
        wording = re.sub(rf"\bsemester {number}\b", "semester " + name, wording)
    return wording


def calendar_date(value):
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError("Expected YYYY-MM-DD")
    return date.fromisoformat(value).isoformat()


def require(ok):
    if not ok:
        raise ValueError("Unexpected UC timeline")


def bounds(label, year):
    parts = re.split(r"\s*[-\u2010-\u2015\u2212]\s*", label)
    require(1 <= len(parts) <= 2)
    last = parts[-1].split()
    if len(last) == 2:
        last.append(str(year))
    end = datetime.strptime(" ".join(last), "%d %B %Y").date()
    first = parts[0].split()
    if len(first) == 1:
        first.append(last[1])
    if len(first) == 2:
        first.append(str(year))
    start = datetime.strptime(" ".join(first), "%d %B %Y").date()
    require(start.year == year and start <= end and end.year <= year + 1)
    return start.isoformat(), end.isoformat()


class Timeline(HTMLParser):
    """Keep every paragraph of an event together, including exceptions."""

    def __init__(self):
        super().__init__()
        self.stack = []
        self.years, self.finished, self.items = [], [], []
        self.current = None
        self.heading = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        cls = attrs.get("class")
        hidden = (tag in {"template", "script", "style", "noscript", "s", "del", "strike"} or
                  "hidden" in attrs or attrs.get("aria-hidden") == "true" or
                  re.search(r"display\s*:\s*none|line-through|visibility\s*:\s*hidden",
                            attrs.get("style") or "", re.I))
        invisible = hidden or (bool(self.stack) and self.stack[-1][2])
        if tag == "h5":
            self.heading = []
        if cls == ITEM:
            require(tag == "div" and self.current is None and len(self.years) == len(self.finished) + 1)
            self.current = dict(year=self.years[-1], heading=[], body=[], links=[], bad=False,
                                titles=0, descriptions=0)
        if cls == "cmp-timeline__text":
            require(self.current is not None)
            self.current["descriptions"] += 1
        if self.current is not None:
            c = self.current
            if invisible:
                c["bad"] = True
            if tag == "h3":
                c["titles"] += 1
            if tag == "a" and (attrs.get("href") or "").endswith(".ics"):
                c["links"].append(attrs["href"])
            if tag in {"p", "br"}:
                c["body"].append(" ")
        if tag not in "area base br col embed hr img input link meta param source track wbr".split():
            self.stack.append((tag, cls, bool(invisible)))

    def handle_data(self, data):
        if self.heading is not None and not self.stack[-1][2]:
            self.heading.append(data)
        if self.current is None:
            match = re.fullmatch(r"\s*Add all (20\d\d) dates to calendar\s*", data, re.I)
            if match and self.stack and not self.stack[-1][2]:
                self.finished.append(int(match[1]))
            elif len(self.years) > len(self.finished) and re.search("unavailable|unable to load", data, re.I):
                raise ValueError("Timeline unavailable")
        elif any(t == "h3" for t, _, _ in self.stack):
            self.current["heading"].append(data)
        elif any(cls == "cmp-timeline__text" for _, cls, _ in self.stack):
            self.current["body"].append(data)
        elif data.strip():
            self.current["bad"] = True

    def handle_endtag(self, tag):
        if tag == "h5" and self.heading is not None:
            text = "".join(self.heading).strip()
            if re.fullmatch(r"20\d\d", text):
                self.years.append(int(text))
            self.heading = None
        for i in reversed(range(len(self.stack))):
            if self.stack[i][0] == tag:
                if self.stack[i][1] == ITEM:
                    require(self.current is not None)
                    self.items.append(self.current)
                    self.current = None
                del self.stack[i:]
                break


def parse(page, today):
    require(f'<link rel="canonical" href="{URL}"' in page and "</html>" in page
            and not re.search(r"""rel\s*=\s*['"]?next""", page, re.I))
    stamp, = re.findall(r'"dateModified":\s*"([\d-]+)"', page)
    require(date.fromisoformat(stamp) <= today)
    timeline = Timeline()
    timeline.feed(page)
    timeline.close()
    years = timeline.years
    require(years and years == timeline.finished and len(set(years)) == len(years)
            and timeline.current is None)
    rows, skipped = [], []
    for pos, c in enumerate(timeline.items, 1):
        year = c["year"]
        label = " ".join("".join(c["heading"]).split())
        text = " ".join("".join(c["body"]).split())
        try:
            require(not c["bad"] and c["titles"] == c["descriptions"] == 1 and "\ufffd" not in label + text)
            link, = c["links"]
            require(f"/ical-events/{year}/" in link)
            start, end = bounds(label, year)
            event, = re.findall(r"^(.+?)\s+(?:More info\.?\s+)?Add to calendar$", text, re.I)
            require(any(ch.isalpha() for ch in event) and event.casefold().rstrip(".") != "more info")
            rows.append(dict(position=pos, year=year, dates=label, start=start, end=end,
                             event=event, ended=end < today.isoformat()))
        except ValueError:
            skipped.append(f"{year} item {pos} {label}".strip())
    counts = Counter((r["start"], r["end"], r["event"]) for r in rows)
    clean = []
    for r in rows:
        if counts[r["start"], r["end"], r["event"]] > 1:
            skipped.append(f'{r["year"]} duplicate item {r["position"]} {r["dates"]}')
        else:
            clean.append(r)
    require(clean)
    missing = sorted(set(years) - {item["year"] for item in timeline.items})
    return clean, skipped, years, stamp, missing


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--year", type=int, help="published timeline year")
    parser.add_argument("--on", type=calendar_date, metavar="YYYY-MM-DD", help="date within the displayed range (NZ)")
    parser.add_argument("--search", help="part of event wording")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        term = plain(args.search)
        alternate = event_text(term)
        if args.search is not None and not any(ch.isalnum() for ch in term):
            raise Invalid("Supply event text")
        body, _, final = nzfetch.fetch_bytes(URL, expect_json=False, allowed_hosts=[HOST], timeout=20, max_bytes=1500000)
        require(final == URL)
        page = body.decode("utf-8", "replace")
        today = datetime.now(NZ).date()
        rows, skipped, years, stamp, missing = parse(page, today)
        selected = [r for r in rows if (args.year is None or args.year == r["year"])
                    and (not args.on or r["start"] <= args.on <= r["end"])
                    and (term in plain(r["event"]) or alternate in event_text(r["event"]))]
        warnings = []
        if args.on:
            warnings.append("Date matches inclusive ranges. Read event text for exceptions on that day.")
        if missing:
            warnings.append("Partial timeline. No verified entries for " + ", ".join(map(str, missing)) + ".")
        if (today - date.fromisoformat(stamp)).days > 365 or (rows and all(r["ended"] for r in rows)):
            warnings.append("Timeline may be stale. Current dates unknown.")
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data=stamp)
        meta.update(years=years, timezone="Pacific/Auckland", note=NOTE, warnings=warnings,
                    source_count=len(rows) + len(skipped), returned=len(selected), paging_complete=True,
                    partial=bool(skipped or missing), skipped=skipped, skipped_count=len(skipped))
        if args.year is not None and args.year not in years:
            raise Invalid("Choose a timeline year from " + ", ".join(map(str, years)))
        if not selected:
            if skipped or (missing and (args.year is None or args.year in missing)):
                return error_envelope(6, "No verified match on partial timeline", meta)
            raise Invalid("No matching event on this timeline")
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), meta, retry_after=exc.retry_after)
    except (ValueError, IndexError):
        return error_envelope(6, "Unable to verify UC timeline, years or page date", meta)


def main(argv):
    doc = lookup(argv)
    m = doc["meta"]
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif "error" in doc:
        print(doc["error"]["message"], URL, m["retrieved_at"], *m.get("skipped", []), file=sys.stderr)
    else:
        print(OWNER, URL, "modified", m["latest_data"], "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["source_count"], NOTE, *m["warnings"])
        if m["skipped"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        for r in doc["results"]:
            print(r["start"], "to", r["end"], "(ended)" if r["ended"] else "", r["event"])
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
