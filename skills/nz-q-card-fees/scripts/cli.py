#!/usr/bin/env python3
"""Read Q Mastercard and Q Card standard rates and credit fees."""
import argparse
from collections import Counter
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

OWNER = "Q Cards New Zealand"
URL = "https://www.qcard.co.nz/fees-and-charges/"
NOTICE = ("NZD. Standard schedule only. Excludes offers and default fees. Rates and fees may change. "
          "Effective date and freshness unknown. Refer to the card terms and individual disclosure.")
CARDS = {"mastercard": "Q Mastercard", "card": "Q Card"}
SECTIONS = {
    "mastercard": ("Q Mastercard Annual interest rates", "Q Mastercard Credit fees and charges",
                   "Q Mastercard Default fees"),
    "card": ("Q Card Interest rates", "Q Card Credit fees and charges", "Q Card Default fees and charges"),
}
# Check the number and kind of quoted amounts, including secondary charges.
INTEREST = {"Standard Interest Rate": "%"}
COMMON = {"Establishment Fee": "$", "Advance Fee": "$", "Account Fee": "$$"}
SCHEDULES = {
    "mastercard": ({**INTEREST, "Cash Advance Interest Rate": "%"},
                   {**COMMON, "Cash Advance Fee (Domestic)": "$$", "Cash Advance Fee (International)": "$$",
                    "Fixed Instalment Cancellation Fee": "$", "International Transaction Fee": "%",
                    "Replacement Card Fee (NZ and overseas)": "$$", "Additional Card Fee": "$",
                    "Paper Statement Fee": "$", "Paper Statement Copy Fee": "$$", "Variation Fee": "$"}),
    "card": (INTEREST, {**COMMON, "Cancellation Fee": "$", "Statement Reprint Fee": "$$",
                        "Card Replacement Fee": "$", "Refund Fee": "$", "Fixed Instalment Plan Prepayment Fee": "$",
                        "Restructure Fee": "$"}),
}
# Do not extract just the first digits of a split dollar amount (e.g. "$6 500").
TOKEN = re.compile(r"(?<![\d.,$])(?:\$[0-9]{1,4}(?:\.[0-9]{2})?(?!\s*[.,]?\s*\d)"
                   r"|[0-9]{1,2}\.[0-9]{1,2}%)(?!\d|[.,]\d)")
ROW = re.compile(r'<div class="fees-row"[^>]*>')
HEADING = re.compile(r'<div class="fees-heading">([^<>]*(?:<p>[^<>]*</p>)?\s*)</div>', re.S)


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def text(raw):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", raw)).split())


class FeeRows(HTMLParser):
    """Read each row within its own div, checking enclosing markup."""

    def __init__(self, section):
        super().__init__()
        self.stack = []
        self.rows = []
        self.section = section.replace("\n", " ")
        self.feed(self.section)
        self.close()

    def handle_starttag(self, tag, attrs):
        if tag in ("br", "img", "hr", "input", "link", "meta", "source"):
            return
        attrs = dict(attrs)
        hidden = (tag in ("s", "del", "strike") or "hidden" in attrs or attrs.get("aria-hidden") == "true"
                  or re.search(r"display\s*:\s*none|visibility\s*:\s*hidden|line-through", attrs.get("style") or "", re.I))
        row_start = None
        if tag == "div" and attrs.get("class") == "fees-row":
            row_start = self.getpos()[1]
            hidden = hidden or not self.stack or self.stack[-1][1] != "fees-container"
        self.stack.append((tag, attrs.get("class"), hidden, row_start))

    def handle_endtag(self, tag):
        if not self.stack or self.stack[-1][0] != tag:
            return
        _, _, hidden, start = self.stack.pop()
        if start is not None:
            raw = self.section[start:self.getpos()[1]]
            self.rows.append((raw, hidden or any(parent[2] for parent in self.stack)))


def section_rows(section, expected, kind):
    records = FeeRows(section).rows
    if (section.count('class="fees-container"') != 1 or '<div class="fees-container">' not in section
            or section.count('class="fees-row"') != len(records)):
        raise ValueError(f"Check {kind} table")
    parts = [ROW.sub("", raw, count=1) for raw, _ in records]
    labels = []
    for part in parts:
        match = HEADING.match(part.lstrip())
        labels.append(text(match[1]) if match else "")
    counts = Counter(labels)
    rows, skipped = [], []
    for pos, ((raw, hidden), part, label) in enumerate(zip(records, parts, labels), 1):
        ref = f"{kind} row {pos} ({label or 'unreadable heading'})"
        if hidden or label not in expected or counts[label] > 1 or not raw.startswith('<div class="fees-row">'):
            skipped.append(ref)
            continue
        rest = part.lstrip()[HEADING.match(part.lstrip()).end():]
        match = re.fullmatch(r'\s*<div>\s*<p>((?:[^<]|<br>|<i>|</i>)*)</p>\s*</div>\s*', rest)
        if not match:
            skipped.append(ref)
            continue
        terms = text(match[1])
        values = TOKEN.findall(terms)
        units = "".join("$" if v.startswith("$") else "%" for v in values)
        if (re.search(r"[-+−–—]\s*(?:\$|[0-9.]+%)", terms)
                or units != expected[label] or re.search(r"[$%\ufffd]", TOKEN.sub("", terms))
                or (kind == "interest" and values[0] + " p.a." not in terms)):
            skipped.append(ref)
            continue
        rows.append(dict(kind=kind, label=label, quoted_amounts=values, terms=terms))
    missing = [label for label in expected if label not in counts]
    return rows, skipped, missing


def parse(page, card):
    # Exclude inactive markup before locating sections and rows.
    page = re.sub(r"<!--.*?-->|<(template|script|style)\b[^>]*>.*?</\1>", "", page, flags=re.I | re.S)
    if re.search(r"<!--|</?template\b", page, re.I):
        raise ValueError("Unmatched inactive markup")
    if (page.count("</html>") != 1 or f'<link rel="canonical" href="{URL}"' not in page
            or re.search(r"""\brel\s*=\s*(?:["'][^"'<>]*\bnext\b|next\b)|[?&]page=""", page, re.I)):
        raise ValueError("Incomplete, paginated or unexpected fee schedule")
    blocks = re.split(r'<h2 class="elementor-heading-title elementor-size-default">([^<>]+)</h2>', page)
    headings = blocks[1::2]
    selected = SECTIONS[card]
    if any(headings.count(h) != 1 for h in selected):
        raise ValueError("Missing or repeated card headings")
    start = headings.index(selected[0])
    if tuple(headings[start:start + 3]) != selected:
        raise ValueError("Unexpected credit fee sections")
    rows, skipped, missing = [], [], []
    for idx, kind in enumerate(("interest", "credit-fee")):
        good, bad, absent = section_rows(blocks[2 * (start + idx + 1)], SCHEDULES[card][idx], kind)
        rows.extend(good)
        skipped.extend(bad)
        missing.extend(absent)
    if not rows:
        raise ValueError("No verifiable rates or fees")
    return rows, skipped, missing


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("card", choices=CARDS)
    parser.add_argument("--json", action="store_true")

    def meta():
        return provenance(URL, OWNER, licence="No open licence identified.")

    try:
        args = parser.parse_args(argv)
        raw, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={"www.qcard.co.nz"}, timeout=15,
                                            max_bytes=500_000, expect_json=False)
        if final not in (URL, URL.rstrip("/")):
            raise ValueError("Unexpected redirect from the published schedule")
        page = raw.decode("utf-8")
        rows, skipped, missing = parse(page, args.card)
        info = meta()
        info.update(card=CARDS[args.card], total=len(rows) + len(skipped), returned=len(rows), latest_data=None,
                    partial=bool(skipped or missing), skipped=skipped, skipped_count=len(skipped),
                    missing_labels=missing, paging_complete=True, notice=NOTICE)
        return result_envelope(rows, info)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta(), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify credit fees. {exc}", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print(info["card"], info["returned"], "of", info["total"], "listed rows")
        print(NOTICE)
        if info["partial"]:
            print("Partial. Skipped", info["skipped_count"], *info["skipped"])
            print("Missing labels", *info["missing_labels"])
        for row in data["results"]:
            print(row["label"], row["terms"], sep=" | ")
        print(URL, "retrieved", info["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
