#!/usr/bin/env python3
"""Read combined Frankton saleyard reports."""
import argparse
from datetime import datetime
from html import unescape
import json
from pathlib import Path
import re
import sys
import unicodedata
import html
import time
from urllib.parse import quote, unquote, urlsplit
import zlib

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

from nztime import NZ  # noqa: E402

INDEX = "https://mylivestock.co.nz/go/report/marketReports"
HOSTS = {"mylivestock.co.nz", "admin.mylivestock.co.nz"}
BASE = "https://admin.mylivestock.co.nz//media/marketReports/Waikato/"
OWNER = "NZ Farmers Livestock"
LICENCE = "© NZ Farmers Livestock. No commercial rights granted."
HEAD = ["TYPE", "AVE WEIGHT", "$ PER KILO", "PRICE PER HEAD"]
NOTE = ("First combined Frankton listing. Sale dates assumed NZ local. Dollars assumed NZD, average "
        "weights assumed kg. GST unknown. Ranges as reported. Endpoints may represent different lots. "
        "Standalone sales excluded. NZ Farmers Livestock does not warrant accuracy or completeness.")


class InputError(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def checked_bytes(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    expected, actual = urlsplit(url), urlsplit(final)

    # The published PDF link has a double leading slash and escaped file name.
    def path(parts):
        return [unquote(part, errors="strict") for part in parts.path.strip("/").split("/")]

    if (actual.scheme != "https" or actual.netloc.lower().removesuffix(":443") != expected.netloc
            or path(actual) != path(expected) or actual.query):
        raise ValueError("Redirect changed the requested source")
    return body


def fetch_text(url, **options):
    body = checked_bytes(url, **options)
    return body.decode("utf-8", "replace")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(text):
    return " ".join(unescape(text).split())


def require(ok, message):
    if not ok:
        raise ValueError(message)


def latest(page, today, previous=False):
    require(page.rstrip().endswith("<!-- NORMAL WEB SOCKETS -->") and "</html>" in page
            and not re.search(r"""\brel\s*=\s*(?:["'](?:[^"']*\s)?next(?=\s|["'])|next(?=[\s/>]))|[?&]page=|class=['"]pagination""", page, re.I),
            "Incomplete or paged report index")
    table, = [s for s in re.findall(r'<table class="table table-hover market-report-table">(.*?)</table>', page, re.S)
              if BASE in s]
    rows = re.findall(r"<tr>(.*?)</tr>", table, re.S)
    require(rows and len(rows) == table.count("<tr") and clean(re.sub("<[^>]+>", " ", rows[0])) == "Report Date",
            "Market report headings changed")
    newest = None
    for row in rows[1:]:
        item, label = re.findall(r"<td>(.*?)</td>", row, re.S)
        title = clean(re.sub("<[^>]+>", " ", item))
        if title == "Frankton Dairy Beef Weaner Sale":
            continue
        require(title in ("Frankton Cattle, Sheep & Pig Sale", "Frankton Cattle & Sheep Sale"),
                "Unrecognised first Frankton report")
        path, = re.findall(r'href="([^"]+)"', item)
        path = unescape(path)
        require(path.startswith(BASE) and re.fullmatch(r"Market Report Frankton [A-Za-z0-9 &.]+\.pdf",
                                                       path[len(BASE):]), "Unexpected Frankton report link")
        match = re.fullmatch(r"(\d{1,2})(?:st|nd|rd|th)(?: ([A-Za-z]+))? & "
                             r"(\d{1,2})(?:st|nd|rd|th) ([A-Za-z]+) (20\d\d)", clean(label))
        require(match, "Unknown sale period on index")
        d1, m1, d2, m2, year = match.groups()
        days = [datetime.strptime(f"{day} {month} {year}", "%d %B %Y").date()
                for day, month in [(d1, m1 or m2), (d2, m2)]]
        require((days[1] - days[0]).days == 1 and days[1] <= today, "Inconsistent or future report")
        if previous and newest is None:
            newest = days[0]
            continue
        require(newest is None or days[1] < newest, "Combined reports overlap or are out of order")
        return quote(path, safe=":/"), days, "Pig" in title
    raise ValueError("No previous combined Frankton sale listed" if previous else "No combined Frankton sale listed")


def object_data(pdf, ref):
    prefix = b"\r" + ref + b" 0 obj\r"
    require(pdf.count(prefix) == 1, "Missing or duplicate PDF object")
    start = pdf.index(prefix) + len(prefix)
    end = pdf.index(b"\rendobj", start)
    return pdf[start:end]


def stream(obj):
    header, data = obj.split(b"stream\r\n", 1)
    size, = re.findall(rb"/Length (\d+)", header)
    length = int(size)
    require(b"/Filter/FlateDecode" in header and data[length:].strip() == b"endstream", "Invalid page stream")
    decoder = zlib.decompressobj()
    raw = decoder.decompress(data[:length], 300_000)
    require(decoder.eof and not decoder.unused_data, "Oversized or incomplete PDF stream")
    return header, raw


def alphabet(pdf, header):
    """Read the report's two identity fonts. Only simple contiguous Unicode ranges are supported."""
    ref, = re.findall(rb"/Font (\d+) 0 R", header)
    fonts = {}
    for key, font in re.findall(rb"/(F\d+) (\d+) 0 R", object_data(pdf, ref)):
        cmap, = re.findall(rb"/ToUnicode (\d+) 0 R", object_data(pdf, font))
        _, mapping = stream(object_data(pdf, cmap))
        chars = {}
        for lines in re.findall(rb"beginbf(?:char|range)\n(.*?)endbf", mapping, re.S):
            for line in lines.splitlines():
                numbers = [int(x, 16) for x in re.findall(rb"<([A-Fa-f0-9]{4})>", line)]
                first, last = numbers[0], numbers[-2]
                require(len(numbers) in (2, 3) and first <= last < 256, "Unexpected font range")
                for code in range(first, last + 1):
                    require(code not in chars, "Duplicate character")
                    chars[code] = chr(numbers[-1] + code - first)
        fonts[key] = chars
    require(len(fonts) == 2, "Changed table fonts")
    return fonts


def cells(pdf, ref, page):
    header, raw = stream(object_data(pdf, ref))
    fonts = alphabet(pdf, header)
    parts = re.split(rb"/(\w+) <</MCID (\d+) >> BDC\n", raw)
    require(len(parts) == raw.count(b"/MCID") * 3 + 1 and b" TJ" not in raw, "Unsupported table tags")
    result = []
    for i, (tag, number, block) in enumerate(zip(parts[1::3], parts[2::3], parts[3::3])):
        # A separate disclaimer object occupies three IDs before the page-two title.
        expected = i + (3 if page == 2 and tag == b"H1" else 0)
        require(int(number) == expected, "Missing or reordered PDF cells")
        if tag == b"Figure":
            require(b" Tj" not in block, "Unexpected figure text")
            continue
        letters = []
        chunks = re.findall(rb"BT\n/(F\d+) [0-9.]+ Tf\n(.*?)\nET", block, re.S)
        require(len(chunks) == block.count(b"BT\n") > 0, "Missing text object")
        for key, chunk in chunks:
            tokens = re.findall(rb"(\(.*?\)|<[a-fA-F0-9]+>) Tj", chunk)
            require(len(tokens) == chunk.count(b" Tj") > 0, "Changed glyph layout")
            for token in tokens:
                data = (bytes.fromhex(token[1:-1].decode("ascii")) if token.startswith(b"<")
                        else re.sub(rb"\\([\\()])", rb"\1", token[1:-1]))
                letters.extend(fonts[key][ord(code)] for code in data.decode("utf-16be"))
        value = " ".join("".join(letters).split())
        require(value.isprintable() and "�" not in value, "Unfamiliar sale cell")
        result.append((tag.decode(), value))
    return result


def report_pages(pdf):
    require(pdf.startswith(b"%PDF-1.4") and pdf.rstrip().endswith(b"%%EOF")
            and len(re.findall(rb"/Type/Page\b", pdf)) == 2, "Expected a complete two-page Frankton PDF")
    pages = re.findall(rb"/XObject<</X\d+ (\d+) 0 R>>>>/Rotate 0/StructParents (\d+)[^\r]*/Type/Page>>", pdf)
    require([k for ref, k in pages] == [b"0", b"1"], "Changed PDF page order")
    return [cells(pdf, ref, i) for i, (ref, _) in enumerate(pages, 1)]


def price(value, decimal=False):
    pattern = r"\d+\.\d\d" if decimal else r"\d+"
    parts = re.split(r" *[-–—] *", value)
    require(len(parts) <= 2 and all(re.fullmatch(pattern, x) for x in parts), "Unknown sale amount")
    numbers = [int(x.replace(".", "")) for x in parts]
    require(0 < numbers[0] <= numbers[-1], "Invalid amount range")
    return value


def sale_date(values, label):
    title, month, suffix = values
    prefix = f"Frankton {label} Sale - "
    require(title.startswith(prefix) and suffix in ("st", "nd", "rd", "th"), "Unrecognised sale heading")
    return datetime.strptime(title[len(prefix):] + " " + month, "%d %B %Y").date()


def parse(pages, days, pigs, skipped):
    first, second = pages
    titles = [[v for tag, v in p if tag == "H1"] for p in pages]
    require(len(titles[0]) == 6 and titles[1] == titles[0][3:], "Missing or inconsistent page dates")
    sheep = sale_date(titles[0][:3], "Sheep & Pig" if pigs else "Sheep")
    cattle = sale_date(titles[1], "Cattle")
    require(sorted([sheep, cattle]) == days, "Sale dates disagree with the index")
    result = []
    pos = 0
    for stock in (["sheep", "pigs"] if pigs else ["sheep"]):
        require(first[pos:pos+2] == [("H2", stock.upper()), ("H2", "PRICE PER HEAD")],
                "Missing per-head table")
        pos += 2
        before = len(result) + len(skipped)
        while pos < len(first) and first[pos][0] == "P":
            (_, name), (tag, head) = first[pos:pos+2]
            require(tag == "P", "Incomplete sheep or pig row")
            pos += 2
            try:
                require(any(c.isalpha() for c in name), "Unknown livestock type")
                result.append(dict(stock=stock, category=None, name=name, sale_date=sheep.isoformat(), page=1,
                                   average_weight_kg=None, nzd_per_kilo=None, nzd_per_head=price(head)))
            except ValueError as exc:
                skipped.append(f"p1 {stock} {name}: {exc}")
        require(len(result) + len(skipped) > before, "Empty per-head table")
    require([tag for tag, _ in first[pos:pos+6]] == ["H1"] * 6 and [tag for tag, _ in second[-3:]] == ["H1"] * 3,
            "Sale title order changed")
    category = None
    for page, data in enumerate([first[pos+6:], second[:-3]], 1):
        require(data[:4] == [("H2", label) for label in HEAD] and len(data) > 4, "Changed cattle headings")
        pos = 4
        while pos < len(data):
            tag, title = data[pos]
            continuation = title.endswith(" ctd")
            group = title.removesuffix(" ctd")
            require(tag in ("H2", "H3") and group.isupper() and
                    (not continuation or (page == 2 and pos == 4 and group == category)),
                    "Unknown cattle class or broken continuation")
            category = group
            pos += 1
            before = len(result) + len(skipped)
            while pos < len(data) and not data[pos][1].isupper():
                cells4 = data[pos:pos+4]
                name, weight, kilo, head = [value for tag, value in cells4]
                # H3 can mark either a class or a data cell. Never recover
                # a damaged row by swallowing the next class as a price.
                require(all(tag in ("P", "H3", "H4") and
                            not (tag == "H3" and value.removesuffix(" ctd").isupper())
                            for tag, value in cells4), "Unaligned cattle columns")
                pos += 4
                try:
                    require(any(c.isalpha() for c in name), "Unknown cattle type")
                    result.append(dict(stock="cattle", category=category, name=name, sale_date=cattle.isoformat(),
                                       page=page, average_weight_kg=price(weight), nzd_per_kilo=price(kilo, True),
                                       nzd_per_head=price(head)))
                except ValueError as exc:
                    skipped.append(f"p{page} {category} {name}: {exc}")
            require(len(result) + len(skipped) > before, "Missing cattle details")
    return result


def matches(row, term):
    name, group = plain(row["name"]), plain(row["category"])
    if term in name or term in group:
        return True
    # Match mixed breed and class queries in either order, keeping whole words.
    return set(term.split()) <= set((name + " " + group).split())


def read(argv):
    meta = provenance(INDEX, OWNER, licence=LICENCE)
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--stock", choices=("sheep", "pigs", "cattle"))
    parser.add_argument("--query", help="substring or words across type, breed and cattle class")
    parser.add_argument("--previous", action="store_true", help="read the preceding combined sale")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = plain(args.query)
        if args.query is not None and not any(c.isalnum() for c in term):
            raise InputError("Supply a breed, type or class")
        index = fetch_text(INDEX, timeout=30, max_bytes=3_000_000, allowed_hosts=HOSTS)
        today = datetime.now(NZ).date()
        url, days, pigs = latest(index, today, args.previous)
        time.sleep(2)
        meta["source_url"] = url
        pdf = checked_bytes(url, timeout=30, max_bytes=1_000_000, allowed_hosts=HOSTS)
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=days[-1].isoformat())
        skipped = []
        rows = parse(report_pages(pdf), days, pigs, skipped)
        result = [r for r in rows if (not args.stock or r["stock"] == args.stock)
                  and matches(r, term)]
        note = NOTE.replace("First combined", "Previous combined") if args.previous else NOTE
        if (today - days[1]).days > 28:
            note = "Report over 28 days old. Historical prices only. " + note
        meta.update(scope=note, total=len(rows) + len(skipped), returned=len(result), paging_complete=True,
                    partial=bool(skipped), skipped=skipped, skipped_count=len(skipped),
                    report_pages=2, index_url=INDEX, latest_data_basis="Later of the two published sale dates")
        if not result and skipped:
            raise ValueError("Incomplete report. Skipped lines may match: " + ", ".join(skipped))
        if not result:
            raise InputError("No matching price lines in this combined sale. Prices unknown.")
        return result_envelope(result, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"Report unavailable: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, IndexError, OverflowError, zlib.error) as exc:
        return error_envelope(6, f"Check Frankton report dates and layout: {exc}", meta)


def main(argv):
    data = read(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        m = data["meta"]
        print(f"{LICENCE} | Frankton | {m['returned']} of {m['total']} lines across both pages")
        print(m["scope"])
        if m["partial"]:
            print(f"Skipped {m['skipped_count']} lines", *m["skipped"], sep="\n")
        print(m["source_url"], "retrieved", m["retrieved_at"])
        print(INDEX)
        for r in data["results"]:
            detail = (f"{r['category']} | {r['name']} | avg {r['average_weight_kg']} kg | "
                      f"{r['nzd_per_kilo']} NZD/kg" if r["category"] else r["name"])
            print(f"{r['sale_date']} | {r['stock']} | {detail} | {r['nzd_per_head']} NZD/head | p{r['page']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
