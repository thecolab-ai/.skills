#!/usr/bin/env python3
"""Read the political party register maintained by Victoria's Electoral Commission."""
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

HOST = "www.vec.vic.gov.au"
URL = (f"https://{HOST}/candidates-and-parties/registered-political-parties/"
       "currently-registered-parties")
OWNER = "Victorian Electoral Commission"
LICENCE = "© Victorian Electoral Commission. CC BY 4.0 with exceptions. Selected and reformatted."
NOTE = ("Victoria state register only. Dates are as published. Omitted fields are unknown. "
        "Check the linked register for changes since the page modification date.")
FIELDS = {"First registered": "first_registered", "Re-registered": "re_registered",
          "Abbreviated name": "abbreviated_name", "Acronym": "acronym"}
CELL = '<td style="text-align: left; background-color: white !important;">'


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    return " ".join(unescape(text).split())


def tokens(text):
    return re.findall(r"[^\W_]+", text.casefold())


def matches(row, words):
    for field in ("name", "abbreviated_name", "acronym"):
        parts = tokens(row[field] or "")
        if any(parts[i:i + len(words)] == words for i in range(len(parts))):
            return True
    return False


def parse_party(raw, modified):
    # Only the first cell belongs to the party. Never use officer details.
    if not raw.startswith("<tr>") or raw.count("<td") != 2 or raw.count("</td>") != 2:
        raise ValueError("Unexpected register row layout")
    cell = raw[4:].lstrip().split("</td>", 1)[0]
    if not cell.startswith(CELL):
        raise ValueError("Unexpected party column")
    body = re.sub(r"<img\b[^>]+/>", "", cell[len(CELL):])
    lines = []
    for part in re.split(r"</p>|<br />", body):
        line = clean(re.sub(r"<p>|</?strong>", "", part))
        if any(c in line for c in "<>\ufffd"):
            raise ValueError("Unreadable or withdrawn field")
        if line:
            lines.append(line)
    if not lines or not tokens(lines[0]) or ":" in lines[0] or "<strong>" not in body:
        raise ValueError("Missing party name")
    row = dict(name=lines[0], **dict.fromkeys(FIELDS.values()))
    for line in lines[1:]:
        label, sep, value = line.partition(": ")
        if (not sep or label not in FIELDS or row[FIELDS[label]] is not None
                or not tokens(value) or ":" in value):
            raise ValueError("Unexpected, repeated or blank party attribute")
        if label.endswith("registered"):
            try:
                value = datetime.strptime(value, "%d %B %Y").date().isoformat()
            except ValueError:
                raise ValueError("Unreadable registration date") from None
        row[FIELDS[label]] = value
    first = row["first_registered"]
    if not first or not first <= (row["re_registered"] or first) <= modified.isoformat():
        raise ValueError("Missing or inconsistent registration dates")
    return row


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
        hidden = ("hidden" in attrs or attrs.get("aria-hidden") == "true"
                  or bool({"d-none", "hidden", "is-hidden"}.intersection(classes))
                  or re.search(r"display\s*:\s*none\b|visibility\s*:\s*(hidden|collapse)\b", style))
        self.stack.append((tag, bool(hidden)))
        if tag == "table":
            self.visible.append(not any(flag for _, flag in self.stack))

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                return


def parse(page, today):
    page = active_markup(page)
    if ('<h1>Currently registered parties</h1>' not in page or '<h2>Political party register</h2>' not in page
            or "</html>" not in page or re.search(r"""\brel\s*=\s*['"]?next\b|>\s*Load more""", page, re.I)):
        raise ValueError("Missing register or incomplete page")
    stamp, = re.findall(r'<meta name="DCTERMS.modified" scheme="DCTERMS.ISO8601" content="([^"]+)">', page)
    modified = date.fromisoformat(stamp)
    if modified > today:
        raise ValueError("Future page date")
    visibility = TableVisibility()
    visibility.feed(page)
    visibility.close()
    tables = re.findall(r"<table\b.*?</table>", page, re.S)
    if len(visibility.visible) != len(tables) or sum(visibility.visible) != 1:
        raise ValueError("Expected one visible party register")
    table = tables[visibility.visible.index(True)]
    if not table.startswith('<table title="Registered political parties" class="js-responsive-table">'):
        raise ValueError("Unexpected register table")
    headings, = re.findall(r"<thead>(.*?)</thead>", table, re.S)
    if clean(re.sub(r"</?(?:tr|th|strong)>", " ", headings)) != "Political party Registered officer":
        raise ValueError("Unexpected register columns")
    body, = re.findall(r"<tbody>(.*?)</tbody>", table, re.S)
    pattern = re.compile(r"<tr\b.*?</tr>", re.S)
    if pattern.sub("", body).strip() or body.count("<tr") != len(pattern.findall(body)):
        raise ValueError("Incomplete register rows")
    parsed, skipped = [], []
    for pos, part in enumerate(pattern.findall(body), 1):
        try:
            parsed.append((pos, parse_party(part, modified)))
        except ValueError as exc:
            skipped.append(dict(row=pos, reason=str(exc)))
    counts = Counter(row["name"].casefold() for _, row in parsed)
    rows = []
    for pos, row in parsed:
        if counts[row["name"].casefold()] != 1:
            skipped.append(dict(row=pos, reason="Repeated party"))
        else:
            rows.append(row)
    if not rows:
        raise ValueError("No verifiable party records")
    return modified, rows, skipped


def lookup(argv, today=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("query", nargs="?", help="Consecutive words in party name, abbreviation or acronym")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        words = tokens(args.query or "")
        if args.query is not None and not words:
            raise Invalid("Enter a name or abbreviation, or omit it to list parties")
        today = today or datetime.now(ZoneInfo("Australia/Melbourne")).date()
        page = nzfetch.fetch_text(URL, allowed_hosts={HOST}, timeout=15, max_bytes=700_000)
        modified, rows, skipped = parse(page, today)
        selected = [r for r in rows if not words or matches(r, words)]
        stale = (today - modified).days > 90
        note = NOTE + (" Page date over 90 days old. Current registration unknown." if stale else "")
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data=modified.isoformat())
        meta.update(total=len(rows) + len(skipped), returned=len(selected), paging_complete=True, note=note,
                    partial=bool(skipped) or stale, skipped=skipped, skipped_count=len(skipped), stale=stale)
        if not selected:
            return error_envelope(6 if meta["partial"] else 2, "No match in readable VEC entries", meta)
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Australia/Melbourne time zone data", provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc),
                              provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify VEC register: {exc}", provenance(URL, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(LICENCE, URL, "modified", m["latest_data"], "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "parties.", m["note"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped"])
        for row in data["results"]:
            print(row["name"])
            for label, field in FIELDS.items():
                print(" ", label, row[field] or "unknown")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
