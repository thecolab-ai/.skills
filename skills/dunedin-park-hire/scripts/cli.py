#!/usr/bin/env python3
"""Read Dunedin City Council parks and sportsgrounds hire schedules."""
import unicodedata
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys

from provenance import provenance, error_envelope, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nztime
import nzfetch

OWNER = "Dunedin City Council"
HOST = "www.dunedin.govt.nz"
BASE = f"https://{HOST}/services/fees-and-charges/parks-and-recreation-"
ZONE = "Pacific/Auckland"
TABLES = {"facilities": ("Facilities", "Reserves"), "sportsgrounds": ("Sportsgrounds",)}
# A lost heading would put every following fee under the preceding venue.
SECTIONS = {
    "Facilities": ("Chingford Stables", "Chingford Stables &", "Commercial Use", "Halls", "Marina",
                   "Octagon Booking", "Stalls"),
    "Reserves": ("Commercial Concessions", "Easements", "Encroachments", "Event Use",
                 "Food Stall/Mobile Trader for profit - Casual", "Food Stall/Mobile Trader for profit - Event",
                 "Standard Lease", "Storage Container"),
    "Sportsgrounds": ("Sportsgrounds – Winter Codes", "Sportsgrounds – Summer Codes",
                      "Sportsgrounds – Summer Code - Cricket", "Sportsgrounds – Field Lighting",
                      "Gymnasium", "Gymnasium - Caledonian", "Caledonian Function"),
}
NOTE = ("NZD including GST. Keep the section, units and any schedule conditions with the charge. "
        "Null price means a condition only. Quote-only rates have no fixed price. No booking, availability or total cost.")
HIDDEN = re.compile(r"<(?:template|script|style|s|strike|del)\b|\bhidden\b|display\s*:\s*none|line-through"
                    r"|visibility\s*:\s*hidden|\ufffd", re.I)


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


def text(raw):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", raw)).split())


def require(test, message):
    if not test:
        raise ValueError(message)


def read_table(table, kind, period):
    prefix = "Parks and Recreation – " + kind
    tag = table.split(">", 1)[0]
    require(f'title="{prefix} {period} Fees and Charges"' in html.unescape(tag), "Unexpected table or year")
    ident, = re.findall(r' id="(table\d+)"', tag)
    layouts = re.findall(r"<thead>(.*?)</thead>\s*<tbody>(.*?)</tbody>", table, re.S)
    require(len(layouts) == table.count("<thead") == table.count("<tbody") == 1, "Broken fee table")
    head, body = layouts[0]
    cols = re.findall(r'<th id="([^"]+)">(.*?)</th>', head, re.S)
    first, second = ident + "r1c1", ident + "r1c2"
    require([(k, text(v)) for k, v in cols] == [(first, ""), (second, period + " (GST Inclusive)")]
            and not HIDDEN.search(tag + head), "Unexpected fee columns")
    rows = re.findall(r"<tr\b.*?</tr>", body, re.S)
    require(rows and len(rows) == body.count("<tr") == body.count("</tr>") and text(rows[0]) == prefix
            and not HIDDEN.search(rows[0]), "Changed fee table structure")
    fees, notes, skipped = [], [], []
    section = None
    headers = []
    seen_notes = set()
    for pos, row in enumerate(rows[1:], 2):
        label = text(row)
        readable = not HIDDEN.search(row) and "\ufffd" not in label
        full = re.fullmatch(r'<tr>\s*<td colspan="2" headers="' + first + " " + second + r'">(.*?)</td>\s*</tr>', row, re.S)
        if full and row.count("<td") == 1 and ("<strong>" in full[1] or not label):
            headers.append(label)
            section = label if readable and label else None
            if not section:
                skipped.append(f"{kind} heading {pos} unavailable")
            continue
        if full and row.count("<td") == 1 and readable and section:
            if ((section == "Commercial Concessions" and label.startswith("Concession Activity Fee:")) or
                    (section.startswith("Sportsgrounds – Winter Codes") and label.startswith("Tournament Bookings to be quoted"))):
                seen_notes.add(section.split(" – ")[0])
                notes.append(dict(table=kind, section=section, condition=label))
                continue
        cells = re.findall(r'<td headers="([^"]+)">(.*?)</td>', row, re.S)
        if section and readable and row.count("<td") == row.count("</td>") == 2 and [k for k, _ in cells] == [first, second]:
            item, price = [text(v) for _, v in cells]
            if re.match(r"Bonds are negotiable from \$[0-9]+,", item) and not price and section == "Event Use":
                seen_notes.add(section)
                notes.append(dict(table=kind, section=section, condition=item))
                continue
            if item and (re.fullmatch(r"\$(?:\d+|\d{1,3}(?:,\d{3})+)\.\d{2}", price)
                         or price in ("Free", "quoted at time of booking")):
                fees.append(dict(table=kind, section=section, item=item, price=price))
                continue
        skipped.append(f"{kind} row {pos}: {label[:110]}")
        if "colspan" in row or "<strong" in row:
            section = None
    expected_notes = {"Reserves": ["Commercial Concessions", "Event Use"], "Sportsgrounds": ["Sportsgrounds"]}
    for subject in expected_notes.get(kind, []):
        if subject not in seen_notes:
            skipped.append(f"Missing schedule condition for {subject}")
    expected = SECTIONS[kind]
    require(len(headers) == len(expected) and all(not h or h.startswith(key) for h, key in zip(headers, expected)),
            f"Missing or changed {kind} section boundaries")
    return fees, notes, skipped


def parse(page, schedule, now):
    require("</html>" in page and not re.search(
            r"""\brel\s*=\s*(?:['"][^'"<>]*\bnext\b|next\b)|class\s*=\s*['"][^'"]*pagination""", page, re.I),
            "Incomplete or paged schedule")
    stamp, = re.findall(r'<div class="article-date">Last updated: ([^<]+)</div>', page)
    modified = datetime.strptime(stamp, "%d %b %Y %I:%M%p").replace(tzinfo=nztime.NZ)
    require(modified <= now, "Future page update")
    year = now.year - (now.month < 7)
    article, = re.findall(r"<article>(.*?)</article>", page, re.S)
    article = re.sub(r"<!--.*?-->", "", article, flags=re.S)
    tables = re.findall(r"<table\b.*?</table>", article, re.S)
    require(len(tables) == article.count("<table") == article.count("</table>"), "Damaged tables")
    # The facilities page also publishes an unrelated infringement table.
    tables = [t for t in tables if "Freedom Camping Infringement" not in text(t.partition("</thead>")[0])]
    require(len(tables) == len(TABLES[schedule]), "Missing or unexpected schedule")
    start, = re.findall(r' (20\d\d)/\d\d Fees and Charges"', tables[0].split(">", 1)[0])
    require(int(start) <= year, "Future fee schedule")
    period = f"{start}/{(int(start)+1) % 100:02d}"
    fees, conditions, skipped = [], [], []
    for table, kind in zip(tables, TABLES[schedule]):
        rows, notes, errors = read_table(table, kind, period)
        fees.extend(rows)
        conditions.extend(notes)
        skipped.extend(errors)
    require(fees, "No readable park fees")
    for note in conditions:
        fees.append(dict(table=note["table"], section=note["section"], item=note["condition"], price=None))
    meta = provenance(BASE + schedule, OWNER, latest_data=modified.isoformat())
    meta.update(fee_period=period, currency="NZD", gst_inclusive=True, timezone=ZONE, note=NOTE + (
                    " Stale fee year. Current charges unknown." if int(start) < year else ""),
                total=len(fees), partial=bool(skipped), skipped_count=len(skipped),
                skipped=skipped, paging_complete=True)
    return fees, meta


def search_text(value):
    # The published schedule uses both "Artificial" and "Artifical".
    return plain(value).replace("artifical", "artificial").replace("pavillion", "pavilion")


def matches_fee(row, term):
    fields = [search_text(row[key]) for key in ("section", "item", "price")]
    # "Single not for profit stall" also contains the words "for profit".
    if "for profit" in term and "not for profit" not in term and any("not for profit" in f for f in fields):
        return False
    if any(term in field for field in fields):
        return True
    # Match a venue and use together, e.g. "gymnasium non-profit".
    # Sports listed together in a heading do not qualify every fee below it.
    if fields[0].startswith("sportsgrounds "):
        fields[0] = fields[0].partition("(")[0]
    words = term.replace("not for profit", "non profit").split()
    combined = " ".join(fields).replace("not for profit", "non profit")
    return len(words) > 1 and set(words) <= set(re.findall(r"\w+", combined))


def lookup(argv, now=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("schedule", choices=TABLES)
    parser.add_argument("--search", help="Section, fee, condition or price text")
    parser.add_argument("--json", action="store_true")
    url = BASE + "facilities"
    try:
        args = parser.parse_args(argv)
        url = BASE + args.schedule
        term = search_text(args.search)
        if args.search is not None and not term:
            raise Invalid("Enter nonblank search text")
        raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, max_bytes=2_000_000, timeout=20)
        require(final.rstrip("/") == url, "Unexpected schedule redirect")
        page = raw.decode("utf-8")
        fees, meta = parse(page, args.schedule, now or datetime.now(nztime.NZ))
        matches = [r for r in fees if matches_fee(r, term)]
        meta["related_conditions"] = [r for r in fees if r["price"] is None and r not in matches
                                      and any(m["section"] == r["section"] for m in matches)]
        meta["returned"] = len(matches)
        if not matches:
            if meta["partial"]:
                return error_envelope(6, "Incomplete schedule. Match unknown", meta)
            return error_envelope(2, "No matching verified fee labels", meta)
        return result_envelope(matches, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              provenance(url, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        code, message = 6, f"Cannot verify park fees. {exc}"
    return error_envelope(code, message, provenance(url, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], *m.get("skipped", []), file=sys.stderr)
    else:
        print(OWNER, m["source_url"])
        print("{fee_period} | updated {latest_data} | retrieved {retrieved_at}".format(**m))
        print("{returned} of {total} verified entries | single page".format(**m), m["note"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        for row in m["related_conditions"]:
            print("Schedule condition", row["table"], row["section"], row["item"], sep=" | ")
        for row in data["results"]:
            print(row["table"], row["section"], row["item"], row["price"] or "condition only", sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
