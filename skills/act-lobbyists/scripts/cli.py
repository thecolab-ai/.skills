#!/usr/bin/env python3
"""Look up entries in the ACT Assembly's consolidated lobbyist table."""
import unicodedata
import argparse
from collections import Counter
import html
from html.parser import HTMLParser
import json
from urllib.parse import urlsplit
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

OWNER = "ACT Legislative Assembly"
LICENCE = "CC BY-NC-ND 4.0 for Assembly content"
HOST = "www.parliament.act.gov.au"
BASE = f"https://{HOST}/functions/tru/act-register-of-lobbyists/act-register-of-lobbyists"
URL = BASE + "-full-list"
HEADINGS = ["Category", "Trading Name of Lobbyist (if applicable)", "Registered Lobbyist Name",
            "ACN/ABN of Lobbyist (if applicable)"]
CATEGORIES = {"Company": "4", "Partnership": "3", "Natural Person": ""}
NOTE = ("Undated consolidated list. Currency unknown. Only identifiers printed here can match. "
        "Check the linked profiles for details.")


HIDDEN = re.compile(
    r"""<(?:template|del|strike|s)\b|<[^>]*\s(?:hidden\b|aria-hidden\s*=\s*["']?true\b)"""
    r"""|<[^>]*\bstyle\s*=[^>]*(?:display\s*:\s*none|visibility\s*:\s*hidden|line-through)""", re.I,
)
PAGING = re.compile(
    r"""\brel\s*=\s*(?:["'](?:[^"']*\s)?next(?:\s|["'])|next(?=[\s>]))"""
    r"""|<a\b[^>]*\bhref\s*=\s*["']?[^"'<>\s]*(?:\?|&(?:amp;)?)page=\d+"""
    r"""|>\s*Load more""", re.I,
)


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=18, max_bytes=1_000_000,
                                        expect_json=False)
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != HOST or actual.port not in (None, 443)
            or actual.path.removesuffix("/") != requested.path.removesuffix("/")
            or actual.query):
        raise ValueError("Redirect changed the requested page or query")
    return body.decode("utf-8")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(cell):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", cell)).split())


def identifiers(text):
    if not text:
        return []
    compact = text.replace(" ", "")
    if re.fullmatch(r"[0-9]{9}(?:[0-9]{2})?", compact):
        return [compact]
    pairs = re.findall(r"([0-9]+)\((ABN|ACN)\)", compact)
    if (not pairs or "".join(n + "(" + k + ")" for n, k in pairs) != compact
            or any(len(n) != {"ABN": 11, "ACN": 9}[k] for n, k in pairs)):
        raise ValueError("Unexpected ACN/ABN cell. Check the register")
    return [n for n, _ in pairs]


class ProfileLinks(HTMLParser):
    """Read actual link attributes, ignoring lookalikes such as data-href."""

    def __init__(self):
        super().__init__()
        self.urls = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.urls.extend(value for key, value in attrs if key == "href" and value)


def registration(entry, cells, links):
    if HIDDEN.search(entry) or "\ufffd" in entry:
        raise ValueError("Hidden, withdrawn or damaged registration")
    if len(cells) != 4 or entry.count("<td") != 4 or entry.count("</td>") != 4:
        raise ValueError("Incomplete registration row")
    category, trading, name, numbers = map(clean, cells)
    if (not name or category not in CATEGORIES or len(links) != 1
            or len(re.findall(r"<a\b", entry, re.I)) != 1 or not re.search(r"</a\s*>", cells[2], re.I)
            or not re.fullmatch(re.escape(BASE + CATEGORIES[category]) + r"/[A-Za-z0-9._%-]+", links[0])
            or links[0].endswith(("/.", "/.."))):
        raise ValueError("Unexpected name, category or profile link")
    return dict(category=category, registered_name=name, trading_name=trading or None,
                identifiers_as_shown=numbers or None, identifiers=identifiers(numbers), profile=links[0])


def parse(page):
    page = visible_html(page, retain_hidden=r'<tr\b')
    if page.count("</html>") != 1:
        raise ValueError("Incomplete register page")
    page = re.sub(r"<(script|style)\b.*?</\1>|<!--.*?-->", "", page, flags=re.I | re.S)
    if ("<h1>ACT Register of Lobbyists</h1>" not in page or page.count("<table") != 1
            or page.count("</table>") != 1 or PAGING.search(page)
            or re.search("next page|load more", page, re.I)):
        raise ValueError("Missing or paginated consolidated register")
    table = "<table" + page.split("<table", 1)[1].split("</table>", 1)[0]
    bodies = re.findall(r"<tbody\b[^>]*>(.*?)</tbody>", table, re.S)
    if len(bodies) != 1:
        raise ValueError("Missing or repeated register body")
    body = bodies[0]
    chunks = re.split(r"(<tr\b.*?</tr>)", body, flags=re.S)
    entries = chunks[1::2]
    shell = table.replace(body, "", 1)
    if "<thead" in table:
        header = re.search(r"<thead\b[^>]*>\s*(<tr\b.*?</tr>)\s*</thead>\s*<tbody\b", table, re.S)
        if not header or table.count("<thead") != 1 or table.count("</thead>") != 1:
            raise ValueError("Unexpected register header")
        entries.insert(0, header[1])
    if len(entries) == 1 and re.search(r"unavailable|unable to load|maintenance|access denied|<td\b", page, re.I):
        raise ValueError("Unverified register")
    if (not entries or any(gap.strip() for gap in chunks[::2])
            or len(entries) != table.count("<tr") or len(entries) != table.count("</tr>")
            or "Lobbyists registered" not in shell or HIDDEN.search(shell + entries[0])
            or "\ufffd" in shell + entries[0]
            or [clean(h) for h in re.findall(r"<th\b[^>]*>(.*?)</th>", entries[0], re.S)] != HEADINGS):
        raise ValueError("Register columns changed or rows missing")
    valid, skipped = [], []
    profiles = Counter()
    for position, entry in enumerate(entries[1:], 1):
        cells = re.findall(r"<td\b[^>]*>(.*?)</td>", entry, re.S)
        # A damaged identifier cannot resolve a conflicting profile assignment.
        links = ProfileLinks()
        if len(cells) >= 3:
            links.feed(cells[2])
            profiles.update(links.urls)
        try:
            valid.append((position, registration(entry, cells, links.urls)))
        except ValueError as exc:
            label = (clean(cells[2]) or clean(cells[1])) if len(cells) == 4 else clean(entry)
            skipped.append(f"row {position} {label or 'unnamed'}: {exc}")
    rows = []
    for position, record in valid:
        if profiles[record["profile"]] > 1:
            skipped.append(f"row {position} {record['registered_name']}: repeated profile")
        else:
            rows.append(record)
    return rows, skipped


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--name", help="part of the registered or trading name")
    group.add_argument("--number", help="ACN (9 digits) or ABN (11 digits)")
    parser.add_argument("--json", action="store_true")
    meta = None
    try:
        args = parser.parse_args(argv)
        term = plain(args.name or "")
        number = re.sub(r"""[-\s“”‘’"'‐-―−]""", "", args.number or "")
        if args.name is not None and not term:
            raise InputError("Supply a name fragment")
        if args.number is not None and not re.fullmatch(r"[0-9]{9}(?:[0-9]{2})?", number):
            raise InputError("Supply 9 ACN or 11 ABN digits")
        rows, skipped = parse(fetch_text(URL))
        meta = provenance(URL, OWNER, licence=LICENCE)
        if number:
            matches = [r for r in rows if number in r["identifiers"]]
        else:
            matches = [r for r in rows if term in plain(r["registered_name"])
                       or term in plain(r["trading_name"] or "")]
        missing = {kind: sum(not any(len(n) == size for n in r["identifiers"]) for r in rows)
                   for kind, size in (("9_digits", 9), ("11_digits", 11))}
        meta.update(total=len(rows) + len(skipped), returned=len(matches), paging_complete=True,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                    rows_missing_number=missing, register_date=None, note=NOTE)
        if not matches and skipped:
            raise ValueError("Cannot verify a match in the partial register. Registration unknown.")
        if not rows:
            meta["note"] = "No lobbyists listed. Registration unknown. " + NOTE
        elif not matches:
            raise InputError(f"No matching entry among {len(rows)} rows. Registration unknown. {NOTE}")
    except (ValueError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), meta or provenance(URL, OWNER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))
    return result_envelope(matches, meta)


def main(argv):
    data = run(argv)
    meta = data["meta"]
    if "--json" not in argv and meta.get("partial"):
        print("Partial register. Skipped", meta["skipped_count"], " | ".join(meta["skipped"]),
              file=sys.stderr if "error" in data else sys.stdout)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"{OWNER} | {LICENCE} | {URL}")
        print(f"{meta['returned']} of {meta['total']} | retrieved {meta['retrieved_at']} | {meta['note']}")
        missing = meta["rows_missing_number"]
        print(f"Verified rows without 9 digits: {missing['9_digits']} | without 11 digits: {missing['11_digits']}")
        for r in data["results"]:
            print(f"{r['category']} | {r['registered_name']} | trading name: {r['trading_name'] or 'unknown'}")
            print(f"ACN/ABN: {r['identifiers_as_shown'] or 'unknown'} | {r['profile']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
