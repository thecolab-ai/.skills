#!/usr/bin/env python3
"""Read 2027 accommodation tables for one University of Waikato Hamilton hall."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import provenance, result_envelope, error_envelope

HOST = "www.waikato.ac.nz"
BASE = "https://www.waikato.ac.nz/students/accommodation/hamilton/"
OWNER = "University of Waikato"
HALLS = {
    "student-village": "Student Village",
    "college-hall": "College Hall",
    "bryant-hall": "Bryant Hall",
    "orchard-park": "Orchard Park",
    "bleakley-place-apartments": "Bleakley Place Apartments",
    "silverdale-road-apartments": "Silverdale Road Apartments",
}
MIXED = {"student-village", "college-hall", "bryant-hall"}
NOTICE = ("Published Hamilton 2027 prices in NZD. The 18-week offer is limited to one-trimester students. "
          "Additional charges listed separately. Check the hall page for conditions. "
          "Availability and individual costs unknown.")
CONFLICT = "Published total differs from weekly cost times contract weeks. Confirm both figures with the university."
BAD = re.compile(r"""<(?:strike|s|del|template)\b|\shidden\b|line-through|display\s*:\s*none"""
                 r"""|visibility\s*:\s*(?:hidden|collapse)|aria-hidden\s*=\s*['"]?true|�""", re.I)


class TableVisibility(HTMLParser):
    """Check for hidden containers outside the extracted cost sections."""

    def __init__(self):
        super().__init__()
        self.stack = []

    def handle_starttag(self, tag, attrs):
        if any(name == "rel" and "next" in (value or "").casefold().split() for name, value in attrs):
            raise ValueError("Unexpected additional hall pages")
        if tag in {"area", "base", "br", "col", "embed", "hr", "img", "input",
                   "link", "meta", "param", "source", "track", "wbr"}:
            return
        hidden = bool(self.stack and self.stack[-1][1]) or tag == "noscript" or bool(BAD.search(self.get_starttag_text()))
        if hidden and tag in {"h1", "table"}:
            raise ValueError("Hidden hall or cost table")
        self.stack.append((tag, hidden))

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                return


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def clean(raw):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", raw)).split())


def cells(row):
    fields = re.findall(r"<t[dh]\b[^>]*>.*?</t[dh]>", row, re.S)
    if len(fields) != len(re.findall(r"<t[dh]\b", row)) or not fields:
        raise ValueError("Incomplete cells")
    return [None if BAD.search(x) or "�" in clean(x) else clean(x) for x in fields]


def amount(text):
    if not text or not re.fullmatch(r"\$[1-9]\d{0,2}(?:,\d{3})*", text):
        raise ValueError("Invalid amount")
    return int(text[1:].replace(",", ""))


def costs(section, heading, table, skipped):
    if re.search(r"rowspan|colspan", table):
        raise ValueError("Merged rates")
    header, *body = re.findall(r"<tr\b[^>]*>.*?</tr>", table, re.S)
    labels = cells(header)
    if (len(body)+1 != table.count("<tr") or labels[0] not in ("", "Category")
            or len(labels) < 2 or BAD.search(header.split(">")[0])):
        raise ValueError("Changed contract headers")
    weekly, total = body[-2:]
    if any(BAD.search(r.split(">")[0]) for r in (weekly, total)):
        raise ValueError("Withdrawn rate row")
    prices, totals = cells(weekly), cells(total)
    if (prices[0] != "Weekly Cost" or totals[0] != "Total Cost"
            or len(prices) != len(labels) or len(totals) != len(labels)):
        raise ValueError("Changed cost columns")
    results = []
    for i, label in enumerate(labels[1:], 1):
        try:
            match = re.fullmatch(r"(.+) (18 / 37|50) Week Contract\**", label or "")
            if not match or labels.count(label) != 1:
                raise ValueError("Ambiguous room")
            weeks = list(map(int, match[2].split(" / ")))
            week = amount(prices[i])
            values = [amount(v) for v in (totals[i] or "").split(" / ")]
            if len(values) != len(weeks):
                raise ValueError("Wrong number of totals")
        except ValueError:
            skipped.append(f"{heading} column {i}: {label or 'unknown contract'}")
            continue
        for duration, value in zip(weeks, values):
            results.append(dict(catering=section, room=heading, contract=label, weeks=duration,
                                weekly_nzd=week, total_nzd=value,
                                warning=CONFLICT if week * duration != value else None))
    return results


def additional(table, skipped):
    header, *records = re.findall(r"<tr\b[^>]*>.*?</tr>", table, re.S)
    if cells(header) != ["", "Cost", "Details"] or not records or len(records)+1 != table.count("<tr"):
        raise ValueError("Missing additional cost columns")
    charges = []
    for pos, raw in enumerate(records, 1):
        if not clean(raw):
            continue
        try:
            fields = cells(raw)
            if (not fields[0] or len(fields) not in (2, 3) or BAD.search(raw)
                    or "rowspan" in raw.split("</td>")[0] or "colspan" in raw):
                raise ValueError("Ambiguous fee")
            charges.append(dict(item=fields[0], cost_nzd=amount(fields[1])))
        except ValueError:
            skipped.append(f"additional charge {pos}: " + clean(raw).split("$")[0].strip()[:60])
    return charges


def parse(page, hall):
    if "</html>" not in page:
        raise ValueError("Incomplete hall page")
    stamp, = re.findall(r'"dateModified":"([^"]+)"', page)
    modified = datetime.fromisoformat(stamp)
    if not modified.tzinfo or modified > datetime.now(timezone.utc):
        raise ValueError("Invalid modification time")
    page = re.sub(r"<!--.*?-->|<(script|style|button)\b.*?</\1>", "", page, flags=re.S | re.I)
    visibility = TableVisibility()
    visibility.feed(page)
    visibility.close()
    title, = re.findall(r"<h1\b[^>]*>.*?</h1>", page, re.S)
    if clean(title) != HALLS[hall] or BAD.search(title):
        raise ValueError("Unexpected hall")
    sections = re.findall(r"<section\b[^>]*>.*?</section>", page, re.S)
    blocks = [b for b in sections if "<table" in b]
    if (sum(b.count("<table") for b in blocks) != page.count("<table")
            or page.count("<table") != page.count("</table>")):
        raise ValueError("Unrecognised tables")
    rows, skipped, charges, categories = [], [], None, set()
    for block in blocks:
        outside = re.sub(r"<table>.*?</table>", "", block, flags=re.S)
        if BAD.search(outside) or "�" in clean(outside):
            raise ValueError("Hidden or incomplete cost section")
        parts = re.split(r"(<table>.*?</table>)", block, flags=re.S)
        if len(parts)//2 != block.count("<table"):
            raise ValueError("Changed table layout")
        section = None
        for pos in range(1, len(parts), 2):
            headings = [clean(x) for x in re.findall(r"<h[234]\b[^>]*>(.*?)</h[234]>", parts[pos-1], re.S)]
            if not headings:
                raise ValueError("Missing room label")
            label = headings[-1]
            table = parts[pos]
            if BAD.search(re.sub(r"<tr\b[^>]*>.*?</tr>", "", table, flags=re.S)):
                raise ValueError("Hidden table section")
            if label.casefold() == "additional costs":
                if charges is not None:
                    raise ValueError("Repeated additional costs")
                charges = additional(table, skipped)
                continue
            if pos == 1:
                category = re.fullmatch(r"(Fully Catered|Self-Catered) Costs (?:for )?2027", headings[0])
                if not category or "Only students enrolled for 1 Trimester will be offered an 18 week contract" not in clean(block):
                    raise ValueError("Cannot verify year or short contract restriction")
                section = category[1]
                categories.add(section)
            if not section or not label or (label == headings[0] and pos == 1):
                raise ValueError("Missing category or room")
            try:
                rows.extend(costs(section, label, table, skipped))
            except ValueError:
                skipped.append(label + " table")
    expected = {"Self-Catered", "Fully Catered"} if hall in MIXED else {"Self-Catered"}
    if not rows or charges is None or categories != expected:
        raise ValueError("Missing 2027 rates or separate charges")
    for records, fields in ((rows, ("catering", "room", "contract", "weeks")), (charges, ("item",))):
        keys = [tuple(str(r[k]).casefold() for k in fields) for r in records]
        counts = Counter(keys)
        skipped.extend("duplicate " + " ".join(k) for k in keys if counts[k] > 1)
        records[:] = [r for k, r in zip(keys, records) if counts[k] == 1]
    if not rows:
        raise ValueError("No unique contracts")
    return stamp, rows, charges, skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("hall", choices=HALLS)
    parser.add_argument("--weeks", type=int, choices=[18, 37, 50])
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
    except ValueError as exc:
        return error_envelope(2, str(exc), provenance(BASE, OWNER))
    group = "halls-of-residence" if args.hall in MIXED else "halls-of-residence-self-catered"
    url = f"{BASE}{group}/{args.hall}/"
    try:
        page = nzfetch.fetch_text(url, allowed_hosts=[HOST], timeout=20, max_bytes=1000000)
        stamp, rows, charges, skipped = parse(page, args.hall)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(url, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify hall fees ({exc})", provenance(url, OWNER))
    results = [r for r in rows if not args.weeks or r["weeks"] == args.weeks]
    meta = provenance(url, OWNER, licence="Copyright University of Waikato", latest_data=stamp)
    conflicts = [f"{r['room']} {r['weeks']} weeks" for r in rows if r["warning"]]
    meta.update(hall=HALLS[args.hall], year=2027, additional_charges=charges,
                total=len(rows), returned=len(results), skipped=skipped, skipped_count=len(skipped),
                partial=bool(skipped or conflicts), conflicting_contracts=conflicts, notice=NOTICE, paging_complete=True)
    if not results:
        return error_envelope(6 if skipped else 2, "No verified matching contract", meta)
    return result_envelope(results, meta)


def main(argv):
    d = lookup(argv)
    m = d["meta"]
    if "--json" in argv:
        print(json.dumps(d, ensure_ascii=False))
    elif "error" in d:
        print(d["error"]["message"], m["source_url"], m["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, m["hall"], m["returned"], "of", m["total"], "readable contracts")
        print(NOTICE)
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        if m["conflicting_contracts"]:
            print(CONFLICT, *m["conflicting_contracts"])
        for r in d["results"]:
            print(r["catering"], r["room"], r["contract"], r["weeks"], "weeks",
                  r["weekly_nzd"], "weekly", r["total_nzd"], "total", r["warning"] or "")
        for fee in m["additional_charges"]:
            print("Separate", fee["item"], fee["cost_nzd"])
        print(m["source_url"], "modified", m["latest_data"], "retrieved", m["retrieved_at"])
    return d.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
