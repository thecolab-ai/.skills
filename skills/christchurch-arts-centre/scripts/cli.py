#!/usr/bin/env python3
"""Read the public Christchurch Arts Centre What's on calendar."""
import argparse
from collections import Counter
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import unicodedata
from nztime import NZ
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "www.artscentre.org.nz"
URL = "https://www.artscentre.org.nz/whats-on"
OWNER = "Te Matatiki Toi Ora The Arts Centre"
ZONE = "Pacific/Auckland"
NOTE = ("Event dates only. Ranges can include days without sessions. Recurrences are not expanded. "
        "No calendar update date, session times or ticket availability. No price means unknown.")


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


def require(test, message):
    if not test:
        raise ValueError(message)


def text(value):
    require(isinstance(value, str) and value.strip() and "\ufffd" not in value, "bad text")
    return " ".join(value.split())


def day(raw):
    require(isinstance(raw, str) and re.fullmatch(r"[0-9]{8}", raw), "expected YYYYMMDD")
    return datetime.strptime(raw, "%Y%m%d").date().isoformat()


def schedule(item):
    kind, dates, pattern = item["dateType"], item["dates"], item["recurringDates"]
    require(isinstance(dates, list) and isinstance(pattern, list), "changed date arrays")
    start, end = item.get("startDate"), item.get("endDate")
    if start or end:
        start, end = day(start), day(end)
        require(start <= end, "reversed date range")
    if kind == "Individual dates":
        require(dates and not pattern and not start, "missing or conflicting individual dates")
        dates = sorted(day(raw) for raw in dates)
        require(len(dates) == len(set(dates)), "duplicate dates")
    elif kind == "Between dates":
        require(start and not dates and not pattern, "missing or conflicting date range")
    elif kind == "Recurring":
        require(pattern and not dates, "missing or conflicting recurrence")
        pattern = [text(p) for p in pattern]
    else:
        raise ValueError("unrecognised date type")
    return dict(dates=dates, start=start, end=end, recurrence=pattern)


def event(item, today):
    link = text(item["link"])
    require(re.fullmatch(r"/whats-on/[a-z0-9-]+", link), "unverified event URL")
    admission = text(item["priceType"])
    require(admission in ("Free", "Buy tickets", "No price"), "unrecognised admission label")
    require(isinstance(item["categories"], list), "changed categories")
    row = dict(id=item["ID"], title=text(item["title"]), url="https://" + HOST + link,
               venue=text(item["location"]) if item["location"] else None,
               categories=[text(c["title"]) for c in item["categories"]],
               admission_label=admission, date_description=text(item["dateDescription"])
               if item["dateDescription"] else None, date_type=text(item["dateType"]),
               dates=[], start=None, end=None, recurrence=[], date_state="unknown", warnings=[])
    if not row["venue"]:
        row["warnings"].append("venue unknown")
    try:
        row.update(schedule(item))
    except (ValueError, KeyError, TypeError) as exc:
        row["warnings"].append(f"dates unknown ({exc})")
        return row
    if len(row["dates"]) == 1 and row["date_description"]:
        desc = row["date_description"]
        if re.fullmatch(r"[A-Za-z]+ \d{1,2} [A-Za-z]+(?: \d{4})?", desc):
            date = datetime.strptime(row["dates"][0], "%Y-%m-%d")
            label = f"{date:%A} {date.day} {date:%B}"
            if desc not in (label, f"{label} {date.year}"):
                row["warnings"].append("date wording does not match calendar day")
                row["dates"] = []
                return row
    last = max(row["dates"], default=row["end"])
    if not last:
        row["warnings"].append("recurring with no date bounds")
    elif last < today.isoformat():
        row["date_state"] = "past"
        row["warnings"].append("all published dates past")
    else:
        row["date_state"] = "dated"
    return row


def directory(page, today):
    page = re.sub(r"<!--.*?-->|<(?:script|style)\b[^>]*>.*?</(?:script|style)>", "", page, flags=re.I | re.S)
    require("</html>" in page and "<title>What's on » The Arts Centre</title>" in html.unescape(page)
            and not re.search(r"""\brel\s*=\s*['"]?next\b""", page, re.I), "wrong or incomplete calendar")
    tag, = re.findall(r"<events\b([^>]*)>", page, re.S)
    attributes = re.sub(r'\s:(?:events|featured|categories)="[^"]*"', "", tag)
    require(not re.search(r"\b(?:page|next|total|offset|limit|hidden)\b|display\s*:\s*none", attributes, re.I),
            "hidden or paginated calendar")
    payload, = re.findall(r'\s:events="([^"]+)"', tag)
    entries = json.loads(html.unescape(payload))
    require(isinstance(entries, list) and entries, "empty or changed calendar")
    featured = re.findall(r'\s:featured="([^"]*)"', tag)
    if featured:
        feature = json.loads(html.unescape(featured[0]))
        if feature:
            require(isinstance(feature, dict) and any(isinstance(i, dict) and feature.get("ID") == i.get("ID")
                    for i in entries), "unaccounted featured event")
    ids = Counter(r["ID"] for r in entries if isinstance(r, dict) and type(r.get("ID")) is int)
    rows, skipped = [], []
    for pos, entry in enumerate(entries, 1):
        ref = entry.get("ID") if isinstance(entry, dict) else None
        try:
            require(type(ref) is int and ref > 0 and ids[ref] == 1, "bad or duplicate ID")
            rows.append(event(entry, today))
        except (ValueError, TypeError, KeyError) as exc:
            skipped.append(f"entry {pos} ID {ref if type(ref) is int else 'unknown'} {exc}")
    require(rows, f"no readable events. {skipped}")
    return rows, skipped


def overlaps(row, month):
    if row["dates"]:
        return any(date.startswith(month) for date in row["dates"])
    return bool(row["start"] and row["start"][:7] <= month <= row["end"][:7])


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--month", help="YYYY-MM for individual dates or overlapping ranges")
    parser.add_argument("--search", help="Text in event title, category or venue")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = plain(args.search)
        if args.search is not None and not term:
            raise Invalid("Supply nonblank search text")
        if args.month is not None and not re.fullmatch(r"20[0-9]{2}-(?:0[1-9]|1[0-2])", args.month):
            raise Invalid("Use YYYY-MM in 2000 to 2099")
        today = datetime.now(NZ).date()
        page = nzfetch.fetch_text(URL, allowed_hosts={HOST}, timeout=18, max_bytes=2_000_000)
        rows, skipped = directory(page, today)
        selected = [r for r in rows if any(term in plain(field)
                    for field in [r["title"], r["venue"] or "", *r["categories"]])]
        unknown = [r["title"] for r in selected if args.month and r["date_state"] == "unknown"]
        hits = [r for r in selected if not args.month or overlaps(r, args.month)]
        if not hits:
            if skipped or unknown:
                raise ValueError(f"No verified match. Skipped {skipped}. Unresolved dates {unknown}")
            raise Invalid("No matching calendar entries")
        meta = provenance(URL, OWNER)
        meta.update(timezone=ZONE, as_of=today.isoformat(), note=NOTE, total=len(rows)+len(skipped),
                    returned=len(hits), paging_complete=True, skipped=skipped, skipped_count=len(skipped),
                    month_unknown=unknown, partial=bool(skipped or unknown or any(r["warnings"] for r in hits)))
        return result_envelope(hits, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc),
                              provenance(URL, OWNER), retry_after=exc.retry_after)
    except (ValueError, RecursionError) as exc:
        code, message = 6, f"Could not verify calendar. {exc}"
    return error_envelope(code, message, provenance(URL, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, m["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, URL, "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "entries. Paging complete.", ZONE, m["as_of"], NOTE)
        if m["partial"]:
            print("Partial calendar.", *m["skipped"])
        if m["month_unknown"]:
            print("Cannot place in month", ", ".join(m["month_unknown"]))
        for row in data["results"]:
            print(row["title"], row["venue"] or "venue unknown", row["admission_label"], row["url"], sep=" | ")
            print(row["date_state"], row["date_type"], row["date_description"] or "", *row["dates"],
                  *row["recurrence"], *row["warnings"])
            if row["start"]:
                print(row["start"], "to", row["end"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
