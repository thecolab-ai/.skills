#!/usr/bin/env python3
"""Read Wine Australia purchase data by vintage, region, variety and price band."""
import html
import unicodedata
import argparse
from datetime import datetime
from collections import Counter
import io
import json
import math
from pathlib import Path
import re
import sys
from urllib.parse import parse_qsl, urlsplit
import xml.etree.ElementTree as ET
import zipfile
import zlib
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

# The rel attribute can contain several space-separated tokens in any order.
NEXT_REL = r"""\srel\s*=\s*(?:["'](?:[^"'<>]*\s)?)?next(?=[\s"'/>])"""
HOST = "www.wineaustralia.com"
URL = f"https://{HOST}/insights/national-vintage-report"
# Some page selectors are plain numbered links without a rel attribute.
PAGE_LINK = (r"""<a\b[^>]*\shref\s*=\s*["']?(?:(?:https://""" + re.escape(HOST) + r")?"
             + re.escape(urlsplit(URL).path) + r"""/?)?\?(?:[^"'<>]*&(?:amp;)?)?page=\d+""")
OWNER = "Wine Australia"
LICENCE = "© Wine Australia. Personal non-commercial use subject to terms."
NOTE = ("Reported winegrape purchases only. Prices in AUD per tonne within each band. "
        "No market quotes. Unreported bands unknown. No publication time supplied.")
HEADER = ["Vintage", "Combination", "Region", "Variety", "Price range",
          "Total purchased tonnes", "Total value of purchases", "Average price"]


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    return " ".join(text.split())


def latest(page, today):
    if "</html>" not in page or re.search(PAGE_LINK + "|" + NEXT_REL, page, re.I):
        raise ValueError("Incomplete or paged report index")
    year, = re.findall(r"<h3>National Vintage Report (20[0-9]{2})</h3>", page)
    (link, first, last), = re.findall(
        r'<a href="([^"]+)" class="c-quick-link">Price Dispersion Report (20[0-9]{2})-(20[0-9]{2})</a>', page)
    if int(first) > int(last) or year != last or int(year) > today.year:
        raise ValueError("Inconsistent report years")
    if not re.fullmatch(r"/getContentAsset/(?:[a-f0-9-]{36}/){2}Price-dispersion-report-" +
                        first + "-" + last + r"\.xlsx\?language=en-AU", link):
        raise ValueError("Unrecognised workbook URL")
    return "https://" + HOST + link, range(int(first), int(last)+1)


def xml(book, path):
    raw = book.read("xl/" + path)
    if b"<!DOCTYPE" in raw:
        raise ValueError("Unexpected XML declarations")
    return ET.fromstring(raw)


def cells(row, n, strings):
    values = []
    if row.get("hidden") in ("1", "true"):
        raise ValueError("Hidden row")
    for col, cell in zip("ABCDEFGH", row.findall("{*}c"), strict=True):
        if cell.get("r") != col + str(n):
            raise ValueError("Missing or unexpected cells")
        raw = cell.findtext("{*}v") or ""
        kind = cell.get("t", "n")
        if kind == "s" and raw.isdigit() and int(raw) < len(strings):
            v = strings[int(raw)]
            if not v or "\ufffd" in v:
                raise ValueError("Unreadable text")
        elif kind == "n":
            v = float(raw)
            if not math.isfinite(v) or v < 0:
                raise ValueError("Unexpected value")
        else:
            raise ValueError("Unknown cell type")
        values.append(v)
    return values


def record(row, n, strings, years):
    year, combination, region, variety, band, tonnes, value, average = cells(row, n, strings)
    if (year not in years or not all(isinstance(s, str) for s in (region, variety, band)) or
            combination != region + " " + variety or
            not all(isinstance(v, float) for v in (tonnes, value, average)) or not tonnes):
        raise ValueError("Invalid purchase row")
    unreliable = band == "92: unreliable"
    if unreliable:
        value = average = None
    else:
        if not math.isclose(average * tonnes, value, abs_tol=0.01):
            raise ValueError("Price and value disagree")
        # Compare band labels to the reported mean allowing for Excel float noise.
        normal, = re.findall(r"^([0-9]{2}): ", band)
        low = (int(normal)-11)*50
        expected = f"{normal}: ${low} - <${low+50}"
        if normal == "11":
            expected = "11: Under $50"
        elif normal == "91":
            expected = "91: $4000 and above"
        if (not 0 <= low <= 4000 or band != expected or average < low-1e-7 or
                (low < 4000 and average > low+50+1e-7)):
            raise ValueError("Unconfirmed price band")
    return dict(row=n, vintage=int(year), region=region, variety=variety, price_band=band,
                purchased_tonnes=tonnes, purchase_value_aud=value, average_aud_per_tonne=average,
                unreliable=unreliable)


def workbook(payload, years):
    with zipfile.ZipFile(io.BytesIO(payload)) as book:
        if (len(book.namelist()) != len(set(book.namelist())) or
                sum(f.file_size for f in book.infolist()) > 28_000_000):
            raise ValueError("Ambiguous or oversized workbook")
        strings = [clean("".join(t.text or "" for t in s.iterfind(".//{*}t")))
                   for s in xml(book, "sharedStrings.xml")]
        rels = {r.attrib["Id"]: r.attrib["Target"] for r in xml(book, "_rels/workbook.xml.rels")}
        sheets = {}
        for sheet in xml(book, "workbook.xml").findall("./{*}sheets/{*}sheet"):
            rid, = [v for k, v in sheet.items() if k.endswith("}id")]
            name = clean(sheet.attrib["name"])
            path = rels[rid]
            if name in sheets or not re.fullmatch(r"worksheets/sheet[0-9]+\.xml", path):
                raise ValueError("Unexpected sheet reference")
            if sheet.get("state", "visible") == "visible":
                sheets[name] = path
        path = sheets["Data"]
        sheet = xml(book, path)
        ref = sheet.find("{*}dimension").attrib["ref"]
        last, = re.findall(r"^A1:H([0-9]+)$", ref)
        if not 2 <= int(last) <= 60000:
            raise ValueError("Unexpected sheet size")
        table, = [t for t in (xml(book, f[3:]) for f in book.namelist()
                              if re.fullmatch(r"xl/tables/table[0-9]+\.xml", f))
                  if [c.attrib["name"] for c in t.findall("./{*}tableColumns/{*}tableColumn")] == HEADER]
        if table.get("ref") != ref:
            raise ValueError("Inconsistent data range")
        rows = {}
        for row in sheet.findall("./{*}sheetData/{*}row"):
            n = int(row.attrib["r"])
            if n in rows or not 1 <= n <= int(last):
                raise ValueError("Unexpected worksheet row number")
            rows[n] = row
        if cells(rows[1], 1, strings) != HEADER:
            raise ValueError("Changed Data headers")
        records, skipped, counts = [], [], Counter()
        for n in range(2, int(last)+1):
            try:
                item = record(rows[n], n, strings, years)
                key = (item["vintage"], item["region"], item["variety"], item["price_band"])
                records.append((key, item))
                counts[key] += 1
            except (KeyError, ValueError):
                skipped.append(dict(row=n, reason="Invalid or missing purchase row"))
        valid = []
        for key, item in records:
            if counts[key] > 1:
                skipped.append(dict(row=item["row"], reason="Duplicate purchase band"))
            else:
                valid.append(item)
        # Identify rejected rows by their published combination where readable.
        for issue in skipped:
            row = rows.get(issue["row"])
            if row is None:
                continue
            year = row.find(f"{{*}}c[@r='A{issue['row']}']")
            if year is not None and year.get("t", "n") == "n":
                raw = year.findtext("{*}v") or ""
                if re.fullmatch(r"20[0-9]{2}(?:\.0+)?", raw):
                    issue["vintage"] = int(raw[:4])
            for col, field in (("B", "combination"), ("C", "region"), ("D", "variety")):
                cell = row.find(f"{{*}}c[@r='{col}{issue['row']}']")
                if cell is None or cell.get("t") != "s":
                    continue
                index = cell.findtext("{*}v") or ""
                if index.isdecimal() and len(index) <= 6 and int(index) < len(strings):
                    issue[field] = strings[int(index)]
        if not skipped and {r["vintage"] for r in valid} != set(years):
            raise ValueError("Missing vintage in workbook")
        return valid, skipped


def fetch_file(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    expected, actual = urlsplit(url), urlsplit(final)
    # Wine Australia redirects workbook paths to lowercase, retaining both asset IDs.
    paths = {expected.path.removesuffix("/")}
    if expected.path.startswith("/getContentAsset/"):
        paths.add(expected.path.lower())
    if (actual.scheme != expected.scheme or actual.hostname != expected.hostname
            or actual.port not in (None, 443) or actual.username is not None
            or actual.path.removesuffix("/") not in paths
            or sorted(parse_qsl(actual.query, keep_blank_values=True)) !=
               sorted(parse_qsl(expected.query, keep_blank_values=True))):
        raise ValueError("Source redirected to a different page or query")
    if not body:
        raise ValueError("Empty source file")
    return body


def fetch_text(url, **options):
    return fetch_file(url, **options).decode("utf-8", "replace")


def select_variety(rows, variety, rejected=()):
    exact = [r for r in rows if plain(r["variety"]) == variety]
    if exact or any(plain(label) == variety for label in rejected):
        return exact
    # Match only names actually grouped in this region and vintage.
    labels = set()
    for label in {r["variety"] for r in rows} | set(rejected):
        if "/" not in label:
            continue
        names = {plain(part) for part in label.split("/")}
        if label == "Pinot Gris/Grigio":
            names = {"pinot gris", "pinot grigio"}
        if variety in names:
            labels.add(label)
    if len(labels) > 1:
        raise Invalid("Choose a published variety label from " + ", ".join(sorted(labels)))
    return [r for r in rows if r["variety"] in labels]


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("region", help="Exact reported region")
    parser.add_argument("variety", help="Reported variety or name in a combined label")
    parser.add_argument("--vintage", help="Vintage YYYY, default latest reported vintage")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        region, variety = plain(clean(args.region)), plain(clean(args.variety))
        if not region or not variety:
            raise Invalid("Supply the region and variety")
        if args.vintage is not None and not re.fullmatch(r"20[0-9]{2}", args.vintage):
            raise Invalid("Use YYYY for vintage")
        today = datetime.now(ZoneInfo("Australia/Adelaide")).date()
        page = fetch_text(URL, allowed_hosts=[HOST], timeout=15, max_bytes=750_000)
        url, years = latest(page, today)
        vintage = int(args.vintage or years[-1])
        if vintage not in years:
            raise Invalid(f"Select a vintage from {years[0]} through {years[-1]}")
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=str(years[-1]))
        meta.update(index_url=URL, vintage=vintage, historical=vintage < years[-1],
                    stale=years[-1] < today.year-1, note=NOTE)
        payload = fetch_file(url, allowed_hosts=[HOST], timeout=25, max_bytes=5_000_000)
        rows, skipped = workbook(payload, years)
        local = [r for r in rows if r["vintage"] == vintage and plain(r["region"]) == region]
        rejected = {r["variety"] for r in skipped if "variety" in r and r.get("vintage") == vintage
                    and plain(r.get("region")) == region}
        matches = select_variety(local, variety, rejected)
        if matches and "/" in matches[0]["variety"]:
            meta["note"] += f" Combined category {matches[0]['variety']}. Separate figures are unavailable."
        if meta["historical"]:
            meta["note"] += f" Historical vintage {vintage}."
        uncertain = sum(r["unreliable"] for r in matches)
        meta.update(total=len(rows)+len(skipped), returned=len(matches), skipped=skipped, skipped_count=len(skipped),
                    unreliable_count=uncertain, partial=bool(skipped or uncertain), paging_complete=True)
        if not matches:
            return error_envelope(6 if skipped else 2, "No verified bands for this vintage, region and variety.", meta)
        return result_envelope(matches, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Australia/Adelaide time zone", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError, IndexError, ET.ParseError, zipfile.BadZipFile,
            RuntimeError, EOFError, OSError, zlib.error) as exc:
        return error_envelope(6, f"Cannot verify Wine Australia purchases: {exc}", meta)


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], m.get("skipped", ""), file=sys.stderr)
    else:
        print(m["licence"], m["source_url"], "retrieved", m["retrieved_at"])
        print("Workbook through", m["latest_data"], "STALE" if m["stale"] else "", m["note"])
        print(m["returned"], "matches in", m["total"], "source rows")
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], m["skipped"], "Unreliable bands", m["unreliable_count"])
        print("Vintage | Region | Variety | Band | Tonnes | Value AUD | Average AUD/t")
        for r in data["results"]:
            print(r["vintage"], r["region"], r["variety"], r["price_band"], format(r["purchased_tonnes"], ".12g"),
                  "unknown" if r["unreliable"] else format(r["purchase_value_aud"], ".12g"),
                  "unknown" if r["unreliable"] else format(r["average_aud_per_tonne"], ".12g"), sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
