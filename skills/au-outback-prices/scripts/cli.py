#!/usr/bin/env python3
"""Read the published monthly Product List linked by Outback Stores."""
import unicodedata
import html
import argparse
from datetime import datetime, timedelta
import json
from pathlib import Path
import re
import sys
import zlib
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "outbackstores.com.au"
ROOT = "https://" + HOST + "/"
OWNER = "Outback Stores Pty Ltd"
EXPECTED_GROUPS, EXPECTED_PRODUCTS = 30, 65
ROLLOVER = timedelta(days=7)
WARNING = ("Intended maximum prices in AUD including GST, based on a dated corporate average. "
           "Actual shelf prices, stock and store participation are unknown.")
OPTIONS = dict(allowed_hosts={HOST}, timeout=15, max_bytes=2000000)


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


def product_list(page):
    links = set(re.findall(r'<a [^>]*href="([^"]+)"[^>]*>Product List</a>', page))
    if len(links) != 1 or "</html>" not in page:
        raise ValueError("Missing or ambiguous Product List link")
    url = links.pop()
    if not re.fullmatch(re.escape(ROOT) + r"wp-content/uploads/20\d\d/\d\d/[a-z0-9-]+\.pdf", url, re.I):
        raise ValueError("Unexpected Product List link")
    return url


def content(pdf):
    """Only the verified single-page linearized PDF and its ordered Flate streams."""
    size, = re.findall(rb"/Linearized 1/L (\d+)/O \d+/E \d+/N 1/", pdf[:200])
    if (not pdf.startswith((b"%PDF-1.4", b"%PDF-1.6")) or int(size) != len(pdf) or not pdf.rstrip().endswith(b"%%EOF")
            or b"/Encrypt" in pdf or pdf.count(b"/Type/Page>") != 1):
        raise ValueError("Unexpected PDF structure, length or page count")
    if b"/ProcSet[/PDF/ImageC]" in pdf and b"/Subtype/Image" in pdf:
        raise ValueError("Image-only price list unsupported. Check the original PDF.")
    refs, = re.findall(rb"/Contents\[((?:\d+ 0 R\s*)+)\]", pdf)
    order = re.findall(rb"(\d+) 0 R", refs)
    if not 1 <= len(order) <= 16 or len(set(order)) != len(order):
        raise ValueError("Ambiguous page content")
    parts = []
    for ident in order:
        match, = re.finditer(rb"\b" + ident + rb" 0 obj\s*<</Filter/FlateDecode/Length (\d+)>>stream\r?\n", pdf)
        start = match.end()
        end = start + int(match[1])
        if not pdf[end:].lstrip().startswith(b"endstream"):
            raise ValueError("Incorrect stream length")
        reader = zlib.decompressobj()
        parts.append(reader.decompress(pdf[start:end], 100000))
        if not reader.eof or reader.unused_data:
            raise ValueError("Incomplete or oversized PDF stream")
    return b"".join(parts)


def text_runs(stream):
    # This export uses literal strings, WinAnsi punctuation and numeric kerning.
    tokens = re.findall(rb"\[([^\[\]]*)\]\s*TJ|(\((?:\\.|[^()])*\))\s*Tj", stream)
    if (not tokens or len(tokens) != stream.count(b"TJ") + stream.count(b"Tj")
            or re.search(rb"\s(?:Tr|'|\")\s", stream)):
        raise ValueError("Unsupported text operators")
    runs = []
    for array, string in tokens:
        raw = array + string
        literal = rb"\(((?:\\[()]|[^()\\])*)\)"
        if not re.fullmatch(rb"[\s.0-9+-]*", re.sub(literal, b"", raw)):
            raise ValueError("Unknown font encoding or text syntax")
        value = b"".join(re.findall(literal, raw)).replace(b"\\(", b"(").replace(b"\\)", b")")
        text = value.decode("cp1252")
        if not text.isprintable():
            raise ValueError("Unreadable text")
        runs.append(text)
    return runs


def calendar_date(value):
    return datetime.strptime(value, "%d %B %Y").date()


def parse(pdf, today):
    runs = text_runs(content(pdf))
    if runs[1:3] != ["#ITEMBARCODEDESCRIPTION", "IMP (INC. GST)*"] or not runs[0].startswith("Effective "):
        raise ValueError("Changed price columns or tax basis")
    effective = calendar_date(runs[0][10:])
    body, separator, foot = "".join(runs[3:]).partition("*Intended Maximum Price (IMP) based on the corporate average price as of ")
    if not separator:
        raise ValueError("Missing reference date")
    reference = calendar_date(foot)
    latest = (today + ROLLOVER).replace(day=1)
    if (effective.day != 1 or effective > latest
            or reference > today or not 0 <= (effective - reference).days <= 45):
        raise ValueError(f"Future or inconsistent price list effective {effective}")
    rows, seen = [], set()
    group, category, pos = 0, None, 0
    while pos < len(body):
        match = re.match(r"(?:(\d{1,2})([A-Z][A-Z ()&-]*?))?(\d{13})([^$]+)\$(\d+\.\d\d)", body[pos:])
        if not match:
            raise ValueError("Unrecognised price row")
        number, name, barcode, description, amount = match.groups()
        if number:
            if int(number) != group + 1:
                raise ValueError("Unexpected category order")
            group, category = int(number), name.strip()
        if (not category or not description.strip() or barcode in seen or amount == "0.00"
                or sum(int(c) * (1 if i % 2 == 0 else 3) for i, c in enumerate(barcode)) % 10):
            raise ValueError("Missing category, invalid barcode or invalid price")
        seen.add(barcode)
        rows.append(dict(category=category, barcode=barcode, description=" ".join(description.split()),
                         intended_maximum_aud_incl_gst=amount))
        pos += match.end()
    if group != EXPECTED_GROUPS or len(rows) != EXPECTED_PRODUCTS:
        raise ValueError("Product list size changed. Check the original PDF.")
    return effective.isoformat(), reference.isoformat(), rows


def request(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("query", help="description or category substring, or full 13-digit barcode")
    parser.add_argument("--json", action="store_true")
    url = ROOT
    try:
        raw = parser.parse_args(argv).query.strip()
        query = plain(raw)
        if not query or (raw.isdigit() and not re.fullmatch("[0-9]{13}", raw)):
            raise Invalid("Enter item text or a complete 13-digit barcode")
        zone = ZoneInfo("Australia/Darwin")
        url = product_list(nzfetch.fetch_text(ROOT, **OPTIONS, same_page=True))
        pdf = nzfetch.fetch_bytes(url, **OPTIONS, same_page=True)[0]
        today = datetime.now(zone).date()
        effective, reference, rows = parse(pdf, today)
        current = today.replace(day=1).isoformat()
        period, warning = "current", WARNING
        if effective > current:
            period, warning = "upcoming", "Upcoming list, not yet effective. " + WARNING
        elif effective < current:
            period, warning = "previous", "Previous list from " + effective + ". Current prices are unconfirmed. " + WARNING
        matches = [r for r in rows if (raw == r["barcode"] if raw.isdigit() else
                   query in plain(r["category"]) or query in plain(r["description"]))]
        if not matches:
            raise Invalid("No matching entry on the linked Product List")
        meta = provenance(url, OWNER, latest_data=effective, licence="Copyright Outback Stores")
        meta.update(index_url=ROOT, reference_date=reference, effective_date=effective, currency="AUD",
                    total=len(rows), returned=len(matches), paging_complete=True, list_period=period, warning=warning)
        return result_envelope(matches, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Australia/Darwin time zone data required", provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}. Try a home connection if blocked or timed out.",
                              provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, IndexError, zlib.error) as exc:
        return error_envelope(6, f"Cannot verify price list: {exc}", provenance(url, OWNER))


def main(argv):
    data = request(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(OWNER, meta["source_url"], "retrieved", meta["retrieved_at"])
        print("Effective", meta["effective_date"], "reference", meta["reference_date"], meta["warning"])
        print(meta["returned"], "of", meta["total"], "products")
        for r in data["results"]:
            print(r["category"], r["barcode"], r["description"], "AUD " + r["intended_maximum_aud_incl_gst"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
