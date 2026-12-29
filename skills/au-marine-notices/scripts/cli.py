#!/usr/bin/env python3
"""Search the Australian Maritime Safety Authority marine notice index."""
import html
import unicodedata
import argparse
from datetime import datetime
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

HOST = "www.amsa.gov.au"
URL = "https://www.amsa.gov.au/about/regulations-and-standards/index-marine-notices"
OWNER = "Australian Maritime Safety Authority"
LICENCE = "© Australian Maritime Safety Authority 2020. CC BY 4.0 for covered material"
SECTIONS = ("current", "recently-cancelled")
NUMBER = re.compile(r"[0-9]{4}/[0-9]{2}")
NOTE = ("Index classification as published. Changes since the index date unknown. "
        "AMSA states marine notices have no legal standing. Not for navigation.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(cell):
    return " ".join("".join(cell.itertext()).split())


def notice_number(text):
    match = re.fullmatch(r"([0-9]{4})\s*/\s*([0-9]{1,2})", text.strip())
    if match:
        return match[1] + "/" + match[2].zfill(2)
    return None


def link(cell, kind):
    if len(cell) != 1:
        return None
    anchor, = cell
    path = anchor.get("href", "")
    if (anchor.tag != "a" or len(list(cell.iter("a"))) != 1
            or not re.fullmatch(r"/[A-Za-z0-9][A-Za-z0-9_./%~-]*", path) or ".." in path
            or (path.lower().endswith(".pdf") != (kind == "PDF"))
            or (anchor.text or "").strip() != kind):
        return None
    return "https://" + HOST + path


def xml_entity(match):
    """Keep unknown references invalid and encode known HTML entities for XML."""
    chars = html.entities.html5.get(match[1])
    return "".join(f"&#{ord(c)};" for c in chars) if chars else match[0]


def damaged_number(fragment):
    """Read an intact first cell even if a later cell is malformed."""
    match = re.match(r"<tr\b[^>]*>\s*(<td\b[^>]*>.*?</td>)", fragment, re.S)
    if match:
        try:
            number = clean(ET.fromstring(match[1]))
        except ET.ParseError:
            return None
        if NUMBER.fullmatch(number):
            return number
    return None


def parse_table(source, section, year):
    # Check the table structure separately so a broken cell cannot discard
    # other notices. Require the entire body to consist of bounded rows.
    source = re.sub(r"<!--.*?-->", "", source, flags=re.S)
    source = re.sub(r"&([A-Za-z][A-Za-z0-9]+;)", xml_entity, source.replace("&nbsp;", " "))
    prefix, body = re.split(r"<tbody\b[^>]*>", source)
    body, suffix = body.split("</tbody>")
    table = ET.fromstring(prefix + "<tbody/>" + suffix)
    parts = re.split(r"(<tr\b[^>]*?/>|<tr\b[^>]*>.*?</tr>)", body, flags=re.S)
    current = section == "current"
    headers = ["Marine notice number", "Title"] + (["Category", "Format"] if current else [])
    if ([e.tag for e in table] != ["thead", "tbody"] or len(table[0]) != 1
            or len(parts) < 3 or any(html.unescape(gap).strip() for gap in parts[::2])
            or len(re.findall(r"<tr\b", body)) != len(parts) // 2
            or [clean(c) for c in table[0][0]] != headers):
        raise ValueError(f"Missing or changed {section} table")
    for index, fragment in enumerate(parts[1::2], 1):
        try:
            tr = ET.fromstring(fragment)
        except ET.ParseError:
            yield dict(listing=section, row=index, number=damaged_number(fragment),
                       reason="unreadable row markup"), None
            continue
        number = clean(tr[0]) if len(tr) else ""
        ref = dict(listing=section, row=index, number=number if NUMBER.fullmatch(number) else None)
        if not ref["number"] and len(tr) > 1:
            ref["title"] = clean(tr[1]) or None
        if (tr.tag != "tr" or len(tr) != (5 if current else 2)
                or any(c.tag != "td" or "rowspan" in c.attrib or "colspan" in c.attrib for c in tr)):
            yield dict(ref, reason="unexpected cells"), None
        elif not ref["number"] or not clean(tr[1]):
            yield ref, None
        elif int(number[:4]) > year:
            yield dict(ref, reason="year after index date"), None
        else:
            yield ref, dict(number=number, title=clean(tr[1]), listing=section,
                            category=(clean(tr[2]) or None) if current else None,
                            pdf_url=link(tr[3], "PDF") if current else None,
                            html_url=link(tr[4], "HTML") if current else None)


def parse(page, today):
    page = visible_html(page)
    if "</html>" not in page or "\ufffd" in page or re.search(r"""\brel\s*=\s*['"]?next\b|pager__item""", page, re.I):
        raise ValueError("Incomplete marine notice index")
    stamp, = re.findall(r'<div class="[^"]*lastupdated[^"]*">Last updated: ([^<]+)</div>', page)
    updated = datetime.strptime(stamp, "%d %B %Y").date()
    if updated > today:
        raise ValueError("Future index date")
    (current, cancelled), = re.findall(
        r'<h2>Current marine notices</h2></div>\s*(<table\b.*?</table>)\s*'
        r'<h2>Recently cancelled marine notices</h2>\s*(<table\b.*?</table>)\s*</div>', page, re.S)
    # Resolve numbers across both lists before filtering. Even a damaged
    # cancelled entry can contradict a current listing of the same number.
    groups = {}
    skipped = []
    for table, section in zip((current, cancelled), SECTIONS):
        for ref, row in parse_table(table, section, updated.year):
            if ref["number"] is None:
                skipped.append(ref)
            else:
                groups.setdefault(ref["number"], []).append((ref, row))
    rows = []
    for entries in groups.values():
        ref, first = entries[0]
        if any(other != first for _, other in entries[1:]):
            skipped.extend(dict(item, reason="conflicting entries") for item, _ in entries)
        elif first is None:
            skipped.extend(item for item, _ in entries)
        else:
            rows.append(first)
            skipped.extend(dict(item, reason="duplicate") for item, _ in entries[1:])
    return updated.isoformat(), rows, skipped


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=1_000_000,
                                         expect_json=False)
    if not isinstance(final, str) or final.split("#", 1)[0].removesuffix("/") != url:
        raise ValueError("Redirect changed the requested page")
    return body.decode("utf-8", "replace")


def lookup(args):
    term = plain(args.search)
    if args.search is not None and not term:
        raise InputError("Supply a title or category")
    number = notice_number(args.number or "")
    search_number = notice_number(term)
    if args.number is not None and not number:
        raise InputError("Supply a notice number in YYYY/NN format")
    page = fetch_text(URL)
    updated, rows, skipped = parse(page, datetime.now(ZoneInfo("Australia/Sydney")).date())
    matches = [r for r in rows if (not number or r["number"] == number)
               and (not args.listing or r["listing"] == args.listing)
               and (r["number"] == search_number or term in plain(r["title"]) or term in plain(r["category"]))]
    incomplete = []
    for row in rows:
        if row["listing"] == "current":
            missing = [key for key in ("category", "pdf_url", "html_url") if row[key] is None]
            if missing:
                incomplete.append(dict(number=row["number"], unknown_fields=missing))
    counts = {section: sum(r["listing"] == section for r in rows + skipped) for section in SECTIONS}
    meta = provenance(URL, OWNER, licence=LICENCE, latest_data=updated)
    meta.update(total_notices=len(rows) + len(skipped), listing_counts=counts, returned=len(matches),
                paging_complete=True, partial=bool(incomplete or skipped), skipped=skipped,
                skipped_count=len(skipped), incomplete=incomplete,
                incomplete_count=len(incomplete), warning=NOTE)
    if not matches:
        if skipped or (term and any("category" in item["unknown_fields"] for item in incomplete)):
            return error_envelope(6, "No verified match in partial index. Notice currency unknown.", meta)
        message = "No matching entry in available fields. Notice currency unknown."
        if incomplete:
            message += " Index partial. Search cannot check missing fields."
        return error_envelope(2, message, meta)
    return result_envelope(matches, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--listing", choices=SECTIONS)
    parser.add_argument("--search", help="notice number or title or category substring")
    parser.add_argument("--number", help="notice number YYYY/NN or YYYY/N")
    parser.add_argument("--json", action="store_true")
    try:
        data = lookup(parser.parse_args(argv))
    except (ValueError, KeyError, ET.ParseError, nzfetch.FetchError) as exc:
        code = 6
        if isinstance(exc, InputError):
            code = 2
        elif isinstance(exc, ZoneInfoNotFoundError):
            code = 3
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        prefix = {4: "network error: ", 5: "network error: ", 6: "Cannot verify marine notice index: "}
        data = error_envelope(code, prefix.get(code, "") + str(exc), provenance(URL, OWNER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))

    if "--json" not in argv and data["meta"].get("partial"):
        meta = data["meta"]
        print(f"Partial index, {meta['incomplete_count']} incomplete, {meta['skipped_count']} skipped",
              file=sys.stderr)
        for item in meta["skipped"]:
            print(item["listing"], "row", item["row"], item["number"] or item.get("title") or "number unknown",
                  item.get("reason", "unreadable number or title"), file=sys.stderr)
        for item in meta["incomplete"]:
            print(item["number"], "unknown", ", ".join(item["unknown_fields"]), file=sys.stderr)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{OWNER} | {URL} | updated {meta['latest_data']} | retrieved {meta['retrieved_at']}")
        print(f"{meta['returned']} of {meta['total_notices']} notices on one page. {meta['warning']}")
        print(LICENCE)
        for row in data["results"]:
            print(row["listing"], row["number"], row["title"], sep=" | ")
            if row["listing"] == "current":
                print(" | ".join(row[key] or "unknown" for key in ("category", "html_url", "pdf_url")))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
