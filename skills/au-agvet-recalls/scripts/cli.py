#!/usr/bin/env python3
"""Read the APVMA agvet chemical recall index for personal non-commercial use."""
import unicodedata
import html
import argparse
from collections import Counter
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

HOST = "www.apvma.gov.au"
PATH = "/regulation/recalls/agvet-chemical-recalls"
ORIGIN = "https://" + HOST
SOURCE_URL = ORIGIN + PATH
PUBLISHER = "Australian Pesticides and Veterinary Medicines Authority"
LICENCE = "© APVMA. Personal non-commercial use only. No redistribution."
HEADERS = ["Date published", "Product name", "APVMA registration or permit number",
           "APVMA label number", "Batch number(s)"]
NOTICE = ("Snapshot only. The same URL can serve older versions. Check the review date. "
          "Archives and notice details excluded. Check linked notices for scope, "
          "including entries with N/A or all batches. A match or absence cannot establish safety or current status.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class IncompleteLookup(ValueError):
    def __init__(self, message, meta):
        super().__init__(message)
        self.meta = meta


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def local_date():
    return datetime.now(ZoneInfo("Australia/Sydney")).date()


def text(cell):
    return " ".join("".join(cell.itertext()).split())


def product_matches(query, printed):
    needle = plain(query)
    if needle in plain(printed):
        return True
    # Keep explicit marker searches literal. APVMA sometimes runs 'spp' into a genus.
    for mark in ("®", "*"):
        if mark not in query:
            printed = printed.replace(mark, "")

    def spaced(value):
        return re.sub(r"(?<=[a-z])spp\b", " spp", value)

    return spaced(needle) in spaced(plain(printed))


def presentation_changed(root):
    # The published tables use plain elements except for Drupal link metadata.
    for node in root.iter():
        for key in node.attrib:
            if node.tag != "a" or (key not in ("href", "title") and not key.startswith("data-entity-")):
                return True
    return False


def record(row, year, reviewed):
    if (row.tag != "tr" or len(row) != 5 or any(c.tag != "td" for c in row)
            or presentation_changed(row)
            or any(t.tag not in ("tr", "td", "span", "a", "em", "p") for t in row.iter())):
        raise ValueError("Changed recall table row")
    printed, product, number, label, batches = map(text, row)
    if any(not field or "\ufffd" in field for field in (printed, product, number, label, batches)):
        raise ValueError("Missing or damaged recall field")
    link, = row[1].iter("a")
    path = link.get("href", "").removeprefix(ORIGIN)
    segment = r"[A-Za-z0-9_-][A-Za-z0-9._-]*"
    if not re.fullmatch(rf"(?:{PATH}/{segment}(?:/{segment})*|/node/[0-9]+)", path) or not text(link):
        raise ValueError("Unexpected notice link")
    if any(a is not link and a.get("href", "").removeprefix(ORIGIN) != path + "#Appendix" for a in row.iter("a")):
        raise ValueError("Unexpected additional link")
    try:
        day = datetime.strptime(printed, "%d %B %Y").date()
    except ValueError:
        # Keep the publisher's malformed date, without guessing a year from the link.
        if (year, printed) != (2026, "11 November 206"):
            raise
        day = None
    if day and (day > reviewed or day.year != year):
        raise ValueError("Publication date conflicts with table year or review date")
    appendix = next(row[4].iter("a"), None)
    return dict(year_heading=year, published=day.isoformat() if day else None,
                date_as_printed=printed, product=product, registration_or_permit=number,
                label_number=label, batch_text=batches, notice_url=ORIGIN + path,
                appendix_url=ORIGIN + path + "#Appendix" if appendix is not None else None)


def parse(page, today, skipped=None):
    page = visible_html(page, retain_hidden=r'<(?:tr|td|a|span)\b')
    if "bm-verify=" in page[:3000]:
        raise nzfetch.Blocked("APVMA returned a browser challenge. Try a home connection.")
    # Check shared markup here and individual fields after decoding numeric entities.
    shared = re.sub(r"<tbody>.*?</tbody>", "", page, flags=re.S)
    if ("</html>" not in page or "\ufffd" in shared or re.search(r"""rel=['"]next|pager__item""", page)
            or page.count("<h2>List of agvet chemical recalls</h2>") != 1):
        raise ValueError("Incomplete, paged or changed recall index")
    matches = re.findall(r'Content last reviewed:</strong></span>\s*'
                         r'<time datetime="([0-9-]+)T[^"]+">([^<]+)</time>', page)
    if len(matches) != 1:
        raise ValueError("Expected one content review date")
    stamp, displayed = matches[0]
    reviewed = datetime.strptime(displayed, "%d %B %Y").date()
    if stamp != reviewed.isoformat() or reviewed > today:
        raise ValueError(f"Future or inconsistent APVMA review date ({stamp})")
    block, stop, _ = page.split("<h2>List of agvet chemical recalls</h2>")[1].partition("<h3>Past recalls</h3>")
    if not stop or "asterisk (*) indicates a compulsory notice" not in block:
        raise ValueError("Missing recall index boundary or marker explanation")
    tables = re.findall(r"<h3>([0-9]{4})</h3>\s*(<table>.*?</table>)", block, re.S)
    if not tables or len(tables) != page.count("<table") or len(tables) != block.count("<h3"):
        raise ValueError("Missing year or unexpected recall table")
    years = [int(y) for y, _ in tables]
    if (years != list(range(years[0], years[-1] - 1, -1)) or years[0] > reviewed.year
            or years[0] < 2026 or (reviewed.year == 2026 and 2025 not in years)):
        raise ValueError("Missing or repeated table year")
    if skipped is None:
        skipped = []
    parsed = []
    for year, markup in tables:
        markup = markup.replace("&nbsp;", " ").replace("<br>", " ").replace("</p>", " </p>")
        # A bare HTML hidden attribute needs a value for the XML parser.
        markup = re.sub(r'(<[a-z]+\b[^<>]*?)\s+hidden(?=\s|>)', r'\1 hidden="hidden"', markup, flags=re.I)
        # Verify the shared table separately so one broken cell cannot invalidate other rows.
        body, = re.findall(r"<tbody>(.*?)</tbody>", markup, re.S)
        entries = re.findall(r"<tr\b[^>]*>.*?</tr>", body, re.S)
        if (re.sub(r"<tr\b[^>]*>.*?</tr>", "", body, flags=re.S).strip()
                or body.count("<tr") != len(entries)):
            raise ValueError(f"Unrecognised recall rows for {year}")
        table = ET.fromstring(markup.replace("<tbody>" + body + "</tbody>", "<tbody></tbody>"))
        if ([node.tag for node in table] != ["thead", "tbody"] or len(table[0]) != 1
                or table.attrib or presentation_changed(table[0]) or table[1].attrib
                or len(table[0][0]) != 5 or [text(c) for c in table.findall("thead/tr/th")] != HEADERS):
            raise ValueError("Changed recall headings")
        if not entries and ((table[0].tail or "").strip()
                            or re.search(r"unavailable|maintenance|unable to load|access denied", shared, re.I)):
            raise ValueError(f"Unexpected content in empty recall table for {year}")
        for pos, entry in enumerate(entries, 1):
            ident = dict(year_heading=int(year), position=pos, product=None)
            try:
                # Read a complete product cell even if a later column is damaged.
                # Never backtrack past the product into the registration column.
                cells = re.findall(r"<td\b[^>]*>.*?</td>", entry, re.S)
                if entry.startswith("<tr>") and len(cells) == 5:
                    cell = ET.fromstring(cells[1])
                    if not presentation_changed(cell) and "\ufffd" not in text(cell):
                        ident["product"] = text(cell) or None
                row = ET.fromstring(entry)
                parsed.append((ident, record(row, int(year), reviewed)))
            except (ValueError, ET.ParseError):
                skipped.append(dict(ident, reason="Unverified fields, date or notice link"))
    counts = Counter(item["notice_url"] for _, item in parsed)
    rows = []
    for ident, item in parsed:
        if counts[item["notice_url"]] != 1:
            skipped.append(dict(ident, reason="Duplicate notice link"))
        else:
            rows.append(item)
    if (rows or skipped) and not any(r["published"] for r in rows):
        raise ValueError("No verifiable dated notices")
    return stamp, years, rows


def lookup(product=None, number=None):
    if product is not None and not plain(product):
        raise InputError("Supply product name text")
    if number is not None and not re.fullmatch("[0-9]+", number):
        raise InputError("Supply the printed numeric registration or permit number")
    raw, _, final = nzfetch.fetch_bytes(SOURCE_URL, allowed_hosts={HOST}, timeout=15, max_bytes=2_000_000)
    if final.rstrip("/") != SOURCE_URL.rstrip("/"):
        raise ValueError("Redirected to a different page")
    page = raw.decode("utf-8", "replace")
    skipped = []
    today = local_date()
    stamp, years, rows = parse(page, today, skipped)
    selected = rows
    if product:
        selected = [r for r in rows if product_matches(product, r["product"])]
    if number:
        selected = [r for r in rows if r["registration_or_permit"] == number]
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE, latest_data=stamp)
    meta.update(partial=bool(skipped), skipped=skipped, skipped_count=len(skipped),
                total=len(rows) + len(skipped), returned=len(selected), year_headings=years, paging_complete=True,
                index_unknown_dates=sum(r["published"] is None for r in rows),
                date_basis="Content last reviewed, as printed", notice=NOTICE)
    if not selected and skipped:
        raise IncompleteLookup(f"No verified match in snapshot reviewed {stamp}. "
                               f"{len(skipped)} unreadable notices. Recall status unknown.", meta)
    if rows and not selected:
        raise InputError(f"No match in snapshot reviewed {stamp}. Index may lag or omit numbers. Recall status unknown.")
    populated = {r["year_heading"] for r in rows + skipped}
    empty = [str(y) for y in years if y not in populated]
    if empty:
        meta["notice"] += " No recalls listed for " + ", ".join(empty) + ". Recall status unknown."
    if (today - datetime.fromisoformat(stamp).date()).days > 90:
        meta["notice"] += " Review over 90 days old. Current recall status unknown."
    return result_envelope(selected, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--product", help="substring of the printed product name")
    group.add_argument("--number", help="exact numeric registration or permit number")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        data = lookup(args.product, args.number)
    except (ValueError, ET.ParseError, nzfetch.FetchError, ZoneInfoNotFoundError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        elif isinstance(exc, ZoneInfoNotFoundError):
            code = 3
        if "--json" in argv:
            meta = exc.meta if isinstance(exc, IncompleteLookup) else provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
            print(json.dumps(error_envelope(code, str(exc), meta,
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(f"APVMA: {exc} ({SOURCE_URL})", file=sys.stderr)
            if isinstance(exc, IncompleteLookup):
                print("Skipped", exc.meta["skipped"], file=sys.stderr)
        return code
    if args.json:
        print(json.dumps(data, ensure_ascii=False))
    else:
        m = data["meta"]
        print(f"APVMA | reviewed {m['latest_data']} | {m['returned']}/{m['total']} entries in {m['year_headings']}")
        print(f"{SOURCE_URL} | retrieved {m['retrieved_at']}")
        print(LICENCE, m["notice"], sep="\n")
        if m["partial"]:
            print("Partial index. Skipped", m["skipped_count"], m["skipped"])
        for r in data["results"]:
            print(f"\n{r['published'] or 'unknown date (' + r['date_as_printed'] + ')'} | {r['product']}")
            print(f"Registration/permit {r['registration_or_permit']} | label {r['label_number']}")
            print("Batch text:", r["batch_text"])
            print(r["notice_url"])
            if r["appendix_url"]:
                print("Batch appendix", r["appendix_url"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
