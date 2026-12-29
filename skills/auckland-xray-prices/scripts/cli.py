#!/usr/bin/env python3
"""Read indicative Auckland X-Ray & Imaging Services prices."""
import unicodedata
import argparse
from collections import defaultdict
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nztime
import nzfetch
from provenance import error_envelope, provenance, result_envelope

# The rel attribute can contain several space-separated tokens in any order.
NEXT_REL = r"""\srel\s*=\s*(?:["'](?:[^"'<>]*\s)?)?next(?=[\s"'/>])"""
HOST = "aucklandxray.co.nz"
URL = "https://aucklandxray.co.nz/transparent-pricing/"
OWNER = "Auckland X-Ray & Imaging Services Limited"
LICENCE = "Reproduction and distribution require written consent."
NOTICE = ("Indicative NZD including GST, subject to confirmation. No discounts applied. "
          "Section notes describe general terms, not individual eligibility or availability.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", text)).split())


def today():
    return datetime.now(nztime.NZ).date()


def fee_notice(intro, footer):
    """Keep the age range and voucher restrictions printed outside the rows."""
    notes = [NOTICE]
    children = re.search(r", with (children \d+[-–]\d+) receiving (\$\d+ off CT and ultrasound)(?: and |\.)",
                         clean(intro))
    if children:
        notes.append(f"The provider lists {children[2]} for {children[1]}.")
    vouchers = re.search(r"\. (ProXtra vouchers [^.]+\.)", clean(footer.partition("</p>")[0]))
    if vouchers:
        notes.append(vouchers[1])
    return " ".join(notes)


def parse(page):
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.S | re.I)
    headings = re.findall(r"<(title|h1)\b[^>]*>(.*?)(?:</\1>|\Z)", page, re.I | re.S)
    if (any(re.search(r"\b(?:service unavailable|temporarily unavailable|under maintenance)\b",
                      plain(re.sub(r"<[^>]*>", " ", heading))) for _, heading in headings)
            or re.search(r"<meta\b[^>]*http-equiv\s*=\s*['\"]?refresh\b", page, re.I)):
        raise ValueError("Source unavailable or redirecting")
    if "</html>" not in page or re.search(NEXT_REL, page, re.I) or page.count("ax-price-list ") != 1:
        raise ValueError("Unexpected or incomplete price list")
    intro, listing = page.split("ax-price-list ")
    body, sep, footer = listing.partition("Prices in NZD incl. GST, current at ")
    if not sep or not re.match(r"[A-Za-z]+ \d{4}\. Indicative", footer):
        raise ValueError("Unknown date, units or price basis")
    stamp = datetime.strptime(footer.split(".", 1)[0], "%B %Y")
    now = today()
    age = (now.year - stamp.year)*12 + now.month - stamp.month
    if age < 0:
        raise ValueError("Future price list")
    title = re.search(r"<title>[^<]*?(\d+) Clear Scan Prices", page)
    advertised = int(title[1]) if title else None
    groups = re.split(r'<div\b[^>]*\sclass="[^"]*\bax-pg [^"]*"[^>]*>', body)[1:]
    rows, skipped, unknown = [], [], []
    observed = defaultdict(list)
    sections = []
    total = cell_count = 0
    cell_class = re.compile(r'class="ax-pr-[nv]\b')
    for group in groups:
        header, *blocks = re.split(r'<div\b[^>]*\sclass="[^"]*\bax-pr [^"]*"[^>]*>', group)
        section, = re.findall(r"<h2\b[^>]*>(.*?)</h2>", header, re.S)
        note, = re.findall(r"<p\b[^>]*>(.*?)</p>", header, re.S)
        section, note = clean(section), clean(note)
        if not section or not note or "�" in section + note or not blocks:
            raise ValueError("Incomplete price section")
        sections.append(section)
        # Keep fee qualifications. A promotional header is not a live booking signal.
        note = note.replace("Newly Launched. Appointments Available.", "").strip()
        for i, block in enumerate(blocks, 1):
            total += 1
            row = block.partition("</div>")[0]
            cell_count += len(cell_class.findall(row))
            key = f"{section} row {i}"
            cells = re.findall(r'<p\b[^>]*\sclass="ax-pr-([nv])\b[^"]*"[^>]*>(.*?)</p>', row, re.S)
            if [c for c, _ in cells] not in (["n"], ["n", "v"]) or len(cells) != row.count("<p "):
                skipped.append(key)
                continue
            name = clean(cells[0][1])
            price = clean(cells[1][1]) if len(cells) == 2 else ""
            if not name or "�" in name:
                skipped.append(key)
                continue
            if re.search(r"<(?:del|s|strike)\b|line-through", row) or not re.fullmatch(r"\$\d+(?:\.\d{2})?", price):
                price = None
                unknown.append(f"{key} ({name})")
            else:
                observed[plain(section), plain(name)].append((price, f"{key} ({name})"))
            rows.append(dict(section=section, section_note=note, item=name, price_nzd=price))
    if (not rows or total != body.count("ax-pr ") or len(groups) != body.count("ax-pg ")
            or len(cell_class.findall(body)) != cell_count):
        raise ValueError("Unrecognised section or row layout")
    conflicts = []
    for entries in observed.values():
        if len({price for price, _ in entries}) > 1:
            conflicts.extend(label for _, label in entries)
    mismatch = advertised is not None and advertised != total
    return rows, dict(latest_data=stamp.strftime("%Y-%m"), total=total, advertised=advertised, sections=sections,
                      notice=fee_notice(intro, footer) + (" Stale price list, over 12 months old." if age > 12 else ""),
                      count_conflict=mismatch, skipped_count=len(skipped), skipped=skipped,
                      unknown_prices=unknown, conflicting_rows=conflicts,
                      partial=bool(mismatch or skipped or unknown or conflicts))


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != expected.scheme or actual.hostname != expected.hostname
            or actual.port not in (None, 443) or actual.username is not None
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")
            or actual.query != expected.query):
        raise ValueError("Source redirected to a different page or query")
    return body.decode("utf-8", "replace")


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--section", help="section heading (also CT, CT Scan or Xray), case insensitive")
    parser.add_argument("--item", help="literal text within the published item label")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        if any(s is not None and not plain(s) for s in (args.item, args.section)):
            raise Invalid("Enter nonblank text")
        page = fetch_text(URL, allowed_hosts=[HOST], timeout=18, max_bytes=1500000)
        rows, info = parse(page)
        section, item = plain(args.section), plain(args.item)
        # Honour exact headings even when every row under one was skipped.
        if section not in {plain(heading) for heading in info["sections"]}:
            section = {"ct": "ct scans", "ct scan": "ct scans", "xray": "x ray"}.get(section, section)
        selected = [r for r in rows if (not section or section == plain(r["section"]))
                    and item in plain(r["item"])]
        meta.update(**info, returned=len(selected), paging_complete=True)
        if not selected:
            if info["skipped"] or info["count_conflict"]:
                raise ValueError("No verified match in incomplete price list")
            raise Invalid("No matching visible row. Omit filters to list sections and items.")
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Could not verify price list ({exc})", meta)


def main(argv):
    data = run(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, m["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, m["latest_data"], m["returned"], "of", m["total"], "visible rows on one page")
        print(m["notice"])
        if m["count_conflict"]:
            print("Partial coverage. Page title advertises", m["advertised"], "prices.")
        if m["conflicting_rows"]:
            print("Partial. Conflicting prices for the same item", *m["conflicting_rows"])
        if m["skipped"] or m["unknown_prices"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"], "Unknown prices", *m["unknown_prices"])
        previous = None
        for row in data["results"]:
            if previous != (row["section"], row["section_note"]):
                previous = row["section"], row["section_note"]
                print(*previous, sep=" | ")
            print(row["item"], row["price_nzd"] or "unknown", sep=" | ")
        print(URL, "retrieved", m["retrieved_at"], LICENCE)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
