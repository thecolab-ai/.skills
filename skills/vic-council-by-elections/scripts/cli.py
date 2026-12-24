#!/usr/bin/env python3
"""Read the Victorian council by-election and countback results timeline."""
import argparse
from collections import Counter
from datetime import date, datetime
from html import unescape
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://www.vec.vic.gov.au"
PATH = "/results/council-election-results/council-by-elections-and-countbacks-timeline"
URL = ROOT + PATH
OWNER = "Victorian Electoral Commission"
LICENCE = "© Victorian Electoral Commission. CC BY 4.0 with exceptions. Selected and reformatted."
NOTE = ("Historical council vacancy timeline only. Dates are as listed by VEC. "
        "Linked pages may be shared or archived. Winners and upcoming events unknown.")
SECTION = re.compile(r'<a href="#(accordion-[0-9a-f-]+)" class="js-ec-link accordion-item">(\d{4})</a>'
                     r'\s*<div id="\1" class="cm-rich-text js-ec expandcollapse-content"[^>]*>')
TABLE = re.compile(r'<table(?: class="js-responsive-table")?>\s*<thead>\s*<tr>\s*<th>Date\s*</th>\s*'
                   r'<th>\s*Type\s*</th>\s*<th>Council\s*</th>\s*</tr>\s*</thead>\s*<tbody>(.*?)</tbody>\s*</table>', re.S)
CELL = re.compile(r'<td(?: style="text-align: left;")?>(.*?)</td>', re.S)
ANCHOR = re.compile(r'<a href="([^"]+)">([^<>]*)</a>')


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    return " ".join(unescape(text).split())


def active_markup(page):
    page = re.sub(r"<!--.*?-->|<(script|style|noscript)\b[^>]*>.*?</\1\s*>", "", page, flags=re.S | re.I)
    # Template contents may themselves include other inert templates.
    depth = start = 0
    pieces = []
    for tag in re.finditer(r"<(/?)template\b[^>]*>", page, re.I):
        if not depth:
            pieces.append(page[start:tag.start()])
        depth += -1 if tag[1] else 1
        if depth < 0:
            raise ValueError("Unexpected closing template")
        start = tag.end()
    if depth or re.search(r"<(?:script|style|noscript)\b", page, re.I):
        raise ValueError("Unclosed inactive markup")
    return "".join(pieces) + page[start:]


class TableVisibility(HTMLParser):
    """Check declared visibility on the table and its enclosing elements."""

    VOID = set("area base br col embed hr img input link meta param source track wbr".split())

    def __init__(self):
        super().__init__()
        self.stack = []
        self.visible = []

    def handle_starttag(self, tag, attrs):
        if tag in self.VOID:
            return
        attrs = dict(attrs)
        style = (attrs.get("style") or "").casefold()
        classes = (attrs.get("class") or "").casefold().split()
        # VEC year panels are collapsible. Check explicit withdrawal outside the panel toggle.
        hidden = (tag in {"s", "del", "strike"} or "line-through" in style or "hidden" in attrs
                  or bool({"d-none", "hidden", "is-hidden"}.intersection(classes))
                  or re.search(r"display\s*:\s*none\b|visibility\s*:\s*(hidden|collapse)\b", style))
        if "expandcollapse-content" in classes:
            hidden = "line-through" in style
        self.stack.append((tag, bool(hidden)))
        if tag == "table":
            self.visible.append(not any(flag for _, flag in self.stack))

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                return


def event(row, year, today):
    if not row.startswith("<tr>") or CELL.sub("", row[4:-5]).strip():
        raise ValueError("Unexpected row layout")
    fields = CELL.findall(row)
    if len(fields) != 3:
        raise ValueError("Missing or extra cell")
    label, kind, council = fields
    label = clean(label)
    if re.fullmatch(r"\d{1,2} [A-Za-z]+", label):
        label += " " + year
    try:
        day = datetime.strptime(label, "%d %B %Y").date()
    except ValueError:
        raise ValueError("Unreadable date") from None
    if day > today:
        raise ValueError("Future event on historical timeline")
    if str(day.year) != year or clean(kind) not in ("Countback", "By-election"):
        raise ValueError("Inconsistent year or event type")
    links = [(path, clean(name)) for path, name in ANCHOR.findall(council) if clean(name)]
    if len(links) != 1 or clean(ANCHOR.sub("", council)):
        raise ValueError("Missing or ambiguous council link")
    path, name = links[0]
    if (not path.startswith((PATH + "/", "/voting/current-elections/"))
            or not re.fullmatch(r"/[a-z0-9/-]+(?:\?target=[a-z0-9_-]+)?", path, re.I)
            or "\ufffd" in name):
        raise ValueError("Unrecognised link or council label")
    return dict(date=day.isoformat(), event=clean(kind), council_and_ward=name, published_link=ROOT + path)


def parse(page, today):
    page = active_markup(page)
    if ("<h1>Council by-election and countback results</h1>" not in page or "</html>" not in page
            or re.search(r"""\brel\s*=\s*['"]?next\b""", page, re.I)):
        raise ValueError("Wrong or incomplete timeline page")
    stamp, = re.findall(r'<meta name="DCTERMS.modified" scheme="DCTERMS.ISO8601" content="([^"]+)">', page)
    modified = date.fromisoformat(stamp)
    if modified > today:
        raise ValueError("Future page date")
    visibility = TableVisibility()
    visibility.feed(page)
    visibility.close()
    sections = list(SECTION.finditer(page))
    years = [m[2] for m in sections]
    if not years or years != sorted(set(years), reverse=True) or len(years) != page.count("<table"):
        raise ValueError("Missing, repeated or unexpected year tables")
    if len(visibility.visible) != len(years):
        raise ValueError("Missing, repeated or unexpected year tables")
    skipped, parsed = [], []
    for i, section in enumerate(sections):
        year = section[2]
        if not visibility.visible[i]:
            skipped.append(dict(year=year, row=None, reason="Withdrawn or hidden year table"))
            continue
        stop = sections[i + 1].start() if i + 1 < len(years) else len(page)
        block = page[section.end():stop]
        tables = TABLE.findall(block.replace("&nbsp;", " "))
        if len(tables) != 1 or block.count("<table") != 1:
            skipped.append(dict(year=year, row=None, reason="Unexpected year table or columns"))
            continue
        body = tables[0]
        parts = re.findall(r"<tr\b.*?</tr>", body, re.S)
        if not parts or len(parts) != body.count("<tr") or re.sub(r"<tr\b.*?</tr>", "", body, flags=re.S).strip():
            skipped.append(dict(year=year, row=None, reason="Incomplete year table"))
            continue
        for pos, part in enumerate(parts, 1):
            try:
                parsed.append((pos, event(part, year, today)))
            except ValueError as exc:
                skipped.append(dict(year=year, row=pos, reason=str(exc)))
    counts = Counter((r["date"], r["event"], r["council_and_ward"].casefold()) for _, r in parsed)
    rows = []
    for pos, r in parsed:
        if counts[r["date"], r["event"], r["council_and_ward"].casefold()] != 1:
            skipped.append(dict(year=r["date"][:4], row=pos, reason="Repeated event"))
        else:
            rows.append(r)
    if not rows:
        raise ValueError("No verifiable council timeline records")
    return modified, years, rows, skipped


def lookup(argv, today=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("place", nargs="?", help="Council or ward text")
    parser.add_argument("--year", help="Year as shown on the timeline")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = " ".join((args.place or "").casefold().split())
        if args.place is not None and not term:
            raise Invalid("Enter a council or ward, or omit the search text")
        if args.year is not None and not re.fullmatch("[0-9]{4}", args.year):
            raise Invalid("Supply the four-digit timeline year")
        today = today or datetime.now(ZoneInfo("Australia/Melbourne")).date()
        page = nzfetch.fetch_text(URL, allowed_hosts={"www.vec.vic.gov.au"}, timeout=16, max_bytes=900_000)
        modified, years, rows, skipped = parse(page, today)
        selected = [r for r in rows if term in r["council_and_ward"].casefold()
                    and (not args.year or r["date"][:4] == args.year)]
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data=modified.isoformat())
        note = NOTE + (" Page date over six months old." if (today - modified).days > 184 else "")
        total = None if any(s["row"] is None for s in skipped) else len(rows) + len(skipped)
        meta.update(total=total, returned=len(selected), paging_complete=True, note=note, years=years,
                    partial=bool(skipped), skipped=skipped, skipped_count=len(skipped))
        if args.year and args.year not in years:
            return error_envelope(2, "Year outside the published timeline", meta)
        if not selected:
            return error_envelope(6 if skipped else 2, "No matching readable events", meta)
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Australia/Melbourne time zone data", provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc),
                              provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify council events: {exc}", provenance(URL, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(LICENCE, URL, "modified", m["latest_data"], "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"] or "unknown", "events.", m["note"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped"])
        for r in data["results"]:
            print(r["date"], r["event"], "|", r["council_and_ward"], r["published_link"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
