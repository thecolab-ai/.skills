#!/usr/bin/env python3
"""Read Coalgate Saleyards' latest posted sheep price ranges."""
import argparse
import html
from datetime import datetime
import json
from pathlib import Path
import re
import sys
import time
import unicodedata
from urllib.parse import urljoin
import zlib

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from nztime import NZ
import nzfetch  # noqa: E402

HOST = "www.coalgatesaleyards.co.nz"
INDEX = "https://www.coalgatesaleyards.co.nz/"
OWNER = "Canterbury Central Sale Yards Ltd"
ZONE = "Pacific/Auckland"
STOCK = {"prime-lambs": "Prime Lambs", "prime-ewes": "Prime Ewes", "store-lambs": "Store Lambs"}
SIZES = ["Large", "Medium", "Small"]
NOTE = ("Published sheep ranges only. Dollars assumed NZD. The report does not state the pricing "
        "basis or tax treatment. No cattle prices or live bids.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def fetch_report(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    if not final or final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Unexpected redirect to a different resource")
    return body


def age_warning(days):
    return " This sale is over 28 days old. Check for updates." if days > 28 else ""


class InputError(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def latest(page, today):
    if not page.strip().endswith("</html>") or re.search(r"""\brel\s*=\s*['"]?next\b""", page, re.I):
        raise ValueError("Incomplete or paged report index")
    links = re.findall(r'<a href="([^"]+)">Post Sales Report</a>', page)
    dates = {}
    for path in re.findall(r'href="([^"]*Post_Sales_Report[^"]*)"', page):
        match = re.fullmatch(r"/files/Post_Sales_Report_(\d{1,2}_[A-Za-z]+_20\d\d)\.pdf", path)
        if not match:
            raise ValueError("Unexpected post sale report link")
        dates[path] = datetime.strptime(match[1], "%d_%B_%Y").date()
    if len(links) != 1 or links[0] not in dates or dates[links[0]] != max(dates.values()):
        raise ValueError("Featured report missing or older than another listed report")
    day = dates[links[0]]
    if day > today:
        raise ValueError(f"Featured sale {day} is future dated")
    return day, urljoin(INDEX, links[0])


def page_text(pdf):
    """Bound the single page stream for both observed Microsoft PDF exports."""
    if (not pdf.startswith(b"%PDF-1.7") or not pdf.rstrip().endswith(b"%%EOF")
            or len(re.findall(rb"/Type\s*/Page\b", pdf)) != 1
            or len(re.findall(rb"/Contents\b", pdf)) != 1):
        raise ValueError("Expected a complete single-page PDF")
    header = re.search(rb"/MediaBox\s*\[\s*0 0 612 792\s*\]\s*/Contents\s+(\d+) 0 R", pdf)
    codes = {}
    if not header:
        header = re.search(rb"/Contents\s*\[\s*(\d+) 0 R\s*\]", pdf)
        if not header or b"/MediaBox [ 0.0 0.0 595.32001 841.92004 ]" not in pdf:
            raise ValueError("Page layout changed")
        # Print to PDF uses two fonts with consistent, explicit glyph maps.
        for block in re.findall(rb"beginbfchar(.*?)endbfchar", pdf, re.S):
            for key, value in re.findall(rb"<([A-F0-9]{4})>\s*<([A-F0-9]{4})>", block):
                char = chr(int(value, 16))
                if codes.setdefault(key, char) != char:
                    raise ValueError("Conflicting glyph definitions")
        if not codes:
            raise ValueError("No glyph map")
    stream = re.search(rb"\n" + header[1] + rb" 0 obj\s*<<\s*/Filter\s*/FlateDecode\s*"
                       rb"/Length\s+(\d+)\s*>>\s*stream\r?\n", pdf)
    if not stream:
        raise ValueError("Unsupported page compression")
    end = stream.end() + int(stream[1])
    inflater = zlib.decompressobj()
    text = inflater.decompress(pdf[stream.end():end], 250_000)
    if not inflater.eof or inflater.unused_data or not pdf[end:].lstrip().startswith(b"endstream"):
        raise ValueError("Incomplete or oversized page stream")
    return text, codes


def lines(page):
    """Read positioned text on the right, excluding the left-hand calendar."""
    text, codes = page
    matrix = rb"1 0 0.000000 -1 " if codes else rb"1 0 0 1 "
    rows = {}
    for block in re.findall(rb"\bBT\b(.*?)\bET\b", text, re.S):
        location = re.search(matrix + rb"([.0-9]+) ([.0-9]+) Tm", block)
        if not location:
            raise ValueError("Unknown text placement")
        x, y = map(float, location.groups())
        if x < (6000 if codes else 225):
            continue
        run = re.findall(rb"\[(.*?)\] TJ", block)
        if len(run) != 1:
            raise ValueError("Unexpected text operator")
        if codes:
            if not re.fullmatch(rb"(?:<[A-F0-9]{4}>|[-.0-9 ])+", run[0]):
                raise ValueError("Unknown printed text encoding")
            value = "".join(codes.get(key, "?") for key in re.findall(rb"<(....)>", run[0]))
        elif re.fullmatch(rb"(?:\([^()\\]*\)|[-.0-9 ])+", run[0]):
            value = b"".join(re.findall(rb"\(([^()]*)\)", run[0])).decode("cp1252")
        else:
            value = "?"
        rows.setdefault(y, []).append((x, value))
    for y in sorted(rows, reverse=not codes):
        line = "".join(v for _, v in sorted(rows[y]))
        if line.strip():
            yield " ".join(line.split())


def ranges(page, day):
    report = list(lines(page))
    stamp = day.strftime("%A %d %B %Y").replace(" 0", " ", 1)
    if report[:2] != ["Post Sales Report", stamp]:
        raise ValueError("Report heading or sale date disagrees with index")
    if "Prime & Store Cattle" not in report:
        raise ValueError("Missing end of sheep section")
    sheep = report[2:report.index("Prime & Store Cattle")]
    starts = [i for i, line in enumerate(sheep) if re.match(r"^(Prime Lambs|Prime Ewes|Store Lambs)\b", line)]
    if len(starts) != len(STOCK) or starts[0] != 0:
        raise ValueError("Missing or repeated sheep section")
    rows, skipped, comments = [], [], {}
    no_stores = False
    for stock, start, end in zip(STOCK.values(), starts, starts[1:] + [len(sheep)]):
        heading = sheep[start].replace(" ? ", " - ").replace(" – ", " - ")
        section = sheep[start + 1:end]
        if stock == "Store Lambs" and heading == "Store Lambs - N/A":
            if section != ["No store lambs were on offer today."]:
                raise ValueError("Unverified store lamb absence")
            no_stores = True
            continue
        if not (re.fullmatch(stock + r"(?:(?: - |: | )[0-9][0-9,]*)?", heading)
                or stock == "Prime Lambs" and re.fullmatch(
                    r"Prime Lambs(?: - [\d,]+ Spring Lambs - [\d,]+ Hoggets"
                    r"|: [\d,]+ Hoggets / [\d,]+ Spring)", heading)):
            raise ValueError("Unexpected sheep heading")

        # Keep each size tied to its printed label even if a neighbouring line is damaged.
        prices = {size: [] for size in SIZES}
        prose = []
        for line in section:
            # A dash can introduce prose. Count malformed price-like repeats too.
            match = re.match(r"^(Large|Medium|Small)\b:?\s*(?:[$\d?]|[-–]\s*(?:[$\d?]|$))", line)
            if match:
                prices[match[1]].append(line)
            elif not any(prices.values()) and not line.isdigit():
                prose.append(line)
        comment = " ".join(prose)
        if comment.endswith(".") and "?" not in comment and "$" not in comment:
            comments[stock] = comment
        for size, entries in prices.items():
            price = re.fullmatch(size + r" \$(\d{1,4}) [-–] \$(\d{1,4})", entries[0]) if len(entries) == 1 else None
            if not price or not 0 < int(price[1]) <= int(price[2]):
                skipped.append(dict(stock=stock, size=size, reason="Missing, repeated or invalid price range"))
                continue
            row = dict(stock=stock, size=size, low=int(price[1]), high=int(price[2]))
            if heading != stock:
                row["heading"] = heading
            rows.append(row)
    return rows, skipped, no_stores, comments


def stock_key(value):
    return plain(value).replace(" ", "-")


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--stock", type=stock_key, choices=STOCK, help="one sheep class, default all three")
    parser.add_argument("--size", type=lambda s: plain(s).title(), choices=SIZES, help="published size class")
    parser.add_argument("--json", action="store_true")
    meta = provenance(INDEX, OWNER)
    try:
        args = parser.parse_args(argv)
        page = fetch_report(INDEX, allowed_hosts={HOST}, timeout=15, max_bytes=500_000).decode("utf-8")
        day, url = latest(page, datetime.now(NZ).date())
        meta.update(source_url=url, listing_url=INDEX, latest_data=day.isoformat(), time_zone=ZONE,
                    unit="$", note=NOTE + age_warning((datetime.now(NZ).date() - day).days))
        time.sleep(3)  # robots.txt crawl delay
        pdf = fetch_report(url, allowed_hosts={HOST}, timeout=20, max_bytes=2_000_000)
        all_rows, skipped, no_stores, comments = ranges(page_text(pdf), day)
        stock = STOCK.get(args.stock)
        rows = [r for r in all_rows if (not stock or r["stock"] == stock)
                and (not args.size or r["size"] == args.size)]
        meta.update(total=len(rows), before_filter=len(all_rows), paging_complete=True,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                    market_comments={k: v for k, v in comments.items() if not stock or k == stock})
        if no_stores:
            meta["not_offered"] = ["Store Lambs"]
        if not all_rows or (not rows and not (no_stores and stock == "Store Lambs")):
            raise ValueError("No verifiable prices for this selection")
        result = result_envelope(rows, meta)
    except InputError as exc:
        result = error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        result = error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta,
                                retry_after=exc.retry_after)
    except (ValueError, zlib.error) as exc:
        result = error_envelope(6, f"Invalid Coalgate report: {exc}", meta)
    if "--json" not in argv and meta.get("skipped"):
        print("Skipped", meta["skipped_count"], "price ranges", *meta["skipped"], file=sys.stderr)
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], file=sys.stderr)
    else:
        print(f"{OWNER} | {day} {ZONE} | {url} | retrieved {meta['retrieved_at']}")
        print(f"{len(rows)} of {len(all_rows)} rows. {meta['note']}")
        if meta.get("not_offered"):
            print("No store lambs were on offer.")
        for stock, comment in meta["market_comments"].items():
            print(stock, comment, sep=" | ")
        for row in rows:
            print(row.get("heading", row["stock"]), "| {size} | ${low} - ${high}".format(**row))
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
