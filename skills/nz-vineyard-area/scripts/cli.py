#!/usr/bin/env python3
"""Read regional vineyard area predictions from the latest NZW national snapshot."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from zoneinfo import ZoneInfoNotFoundError
import zlib

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
import nztime  # noqa: E402

HOST = "www.nzwine.com"
INDEX = "https://www.nzwine.com/en/media/statistics-reports/vineyard-snapshots/"
OWNER = "New Zealand Winegrowers"
ZONE = "Pacific/Auckland"
REGIONS = ("NORTH CANTERBURY", "NELSON", "MARLBOROUGH", "WAIRARAPA", "HAWKE’S BAY",
           "GISBORNE", "WAIKATO/BAY OF PLENTY", "AUCKLAND", "NORTHLAND", "CENTRAL OTAGO",
           "WAITAKI VALLEY")
VARIETIES = {
    "white": ("SAUVIGNON BLANC", "CHARDONNAY", "PINOT GRIS", "RIESLING", "OTHER"),
    "red": ("PINOT NOIR", "MERLOT", "SYRAH", "CABERNET SAUVIGNON", "OTHER"),
}
NOTE = ("NZW predictions based on the previous year's member register. Years are New Zealand "
        "snapshot and register years. Regional shares refer to national totals.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def latest(page, current_year):
    headings = re.findall(r"<h2[^>]*>National Snapshot (20\d\d)</h2>", page)
    links = re.findall(r'<a href="(https://www\.nzwine\.com/media/[\w./-]+\.pdf)"[^>]*>'
                       r'National Vineyard Snapshot (20\d\d)</a>', page)
    if (not page.rstrip().endswith("</html>")
            or re.search(r"""\brel\s*=\s*(?:['"](?:[^'"<>]*\s)?)?next\b|[?&](?:amp;)?page=\d|"""
                         r"""\bhref\s*=\s*['"]?(?:[^'"<>\s]*/)?page/\d+\b""", page, re.I)
            or len(headings) != 1
            or not links or max(year for _, year in links) != headings[0]):
        raise ValueError("Incomplete or changed snapshot list")
    year = int(headings[0])
    urls = [url for url, label in links if int(label) == year]
    if (len(urls) != 1 or str(year) not in urls[0] or year > current_year + 1
            or f"Predictions for {year} are based on data collected from NZW members in the "
               f"{year-1} Biosecurity Vineyard Register." not in page):
        raise ValueError("Future, ambiguous or changed register year")
    return year, urls[0]


def listing_stats(page, year, url):
    """Use only the current summary and the date attached to this PDF."""
    before = page.partition(f'<a href="{url}"')[0]
    stats = {}
    date = re.search(r'<span class="c-listing-stacked__item-meta">([^<]+)</span>\s*<h2[^>]*>\s*$', before)
    if date:
        stats["listing_date"] = datetime.strptime(date[1].strip(), "%d %b %Y").date().isoformat()
    summary = " ".join(html.unescape(re.sub(r"<[^>]*>", "", before.split(f"National Snapshot {year}")[-1])).split())
    if "national producing vineyard area" in summary:
        amount, = re.findall(r"national producing vineyard area is projected at ([\d,]+)\s*ha in "
                             + str(year) + r"\b", summary)
        if not re.fullmatch(r"[1-9]\d{0,2}(?:,\d{3})?", amount):
            raise ValueError("Invalid national producing hectares")
        stats["national_producing_ha"] = int(amount.replace(",", ""))
    return stats


def content(pdf):
    """Inflate just the listed page streams in the single-page InDesign export."""
    parts = re.findall(rb"/Contents\[([0-9 R]+)\]", pdf)
    if (not pdf.startswith(b"%PDF-1.7") or not pdf.rstrip().endswith(b"%%EOF")
            or len(re.findall(rb"/Type\s*/Page\b", pdf)) != 1 or len(parts) != 1
            or not re.fullmatch(rb"(?:\d+ 0 R *)+", parts[0])):
        raise ValueError("Expected complete single-page snapshot")
    ids = re.findall(rb"(\d+) 0 R", parts[0])
    if len(ids) > 24 or len(set(ids)) != len(ids):
        raise ValueError("Unexpected content streams")
    streams = []
    for oid in ids:
        header = re.search(rb"[\r\n]" + oid + rb" 0 obj\s*<</Filter/FlateDecode/Length (\d+)>>stream\r?\n", pdf)
        if not header:
            raise ValueError("Missing or unsupported content stream")
        end = header.end() + int(header[1])
        decoder = zlib.decompressobj()
        streams.append(decoder.decompress(pdf[header.end():end], 100_000))
        if not decoder.eof or decoder.unused_data or not pdf[end:end+15].lstrip().startswith(b"endstream"):
            raise ValueError("Oversized or incomplete content stream")
    return b"".join(streams)


def text_runs(stream):
    """Read literal Windows-1252 strings, rejecting hex or mixed encodings."""
    result = []
    literal = rb"\(((?:[^\\()]|\\.)*)\)"
    for line in stream.splitlines():
        if b"TJ" not in line and b"Tj" not in line:
            continue
        run = re.sub(rb"^(?:[-.\d]+ T[cw] )+", b"", line.strip())
        if run.endswith(b"]TJ") and run.startswith(b"["):
            values = run[1:-3]
            if not re.fullmatch(rb"[-.\d ]*", re.sub(literal, b"", values)):
                raise ValueError("Unexpected text array")
        elif run.endswith(b"Tj") and re.fullmatch(literal, run[:-2]):
            values = run[:-2]
        else:
            raise ValueError("Unexpected text encoding")
        value = b"".join(re.findall(literal, values))
        value = re.sub(rb"\\([0-7]{3})", lambda m: bytes([int(m[1], 8)]), value)
        result.append(value.replace(rb"\(", b"(").replace(rb"\)", b")").decode("cp1252"))
        if result[-1].strip() == "Bracketed percentage equals percentage of national total":
            break
    return " ".join("".join(result).split())


def labelled_entries(block, labels):
    """Split concatenated PDF text at known labels, including when a value is missing."""
    pieces = re.split("(" + "|".join(map(re.escape, labels)) + ")", block)
    if pieces[0] or tuple(pieces[1::2]) != labels:
        raise ValueError("Missing or unexpected snapshot labels")
    return zip(labels, pieces[2::2], strict=True)


def national_details(text, national, meta):
    count = re.search(r"NUMBER OF VINEYARDS([1-9]\d{0,2}(?:,\d{3})?)AVERAGE PLANTED AREA OF VINEYARD (\d+)ha", text)
    if count:
        meta.update(vineyard_count=int(count[1].replace(",", "")), average_planted_ha=int(count[2]))
    # The PDF prints the total at the top of each colour column but encodes it last.
    tail = text.partition("White Varieties")[2]
    if not tail:
        return
    white, red = tail.removesuffix("Bracketed percentage equals percentage of national total").split("Red Varieties")
    groups = {}
    for colour, column in (("white", white), ("red", red)):
        values, total = column.split("TOTAL ")
        if not re.fullmatch(r"[1-9]\d{0,2}(?:,\d{3})?ha", total):
            raise ValueError("Unexpected variety total")
        shares, skipped = {}, []
        for name, value in labelled_entries(values, VARIETIES[colour]):
            if value.count("%") > 1 or re.search(r"(?<![A-Z])[A-Z]{2,}\s*<?\d+%", value):
                raise ValueError("Unexpected variety label or extra share")
            if re.fullmatch(r"(?:<1|\d{1,2})%", value.strip()):
                shares[name] = value.strip()
            else:
                skipped.append(name)
        if not shares:
            raise ValueError("Missing variety shares")
        group = dict(planted_ha=int(total[:-2].replace(",", "")), shares=shares)
        if skipped:
            group.update(skipped=skipped, skipped_count=len(skipped))
        groups[colour] = group
    if sum(g["planted_ha"] for g in groups.values()) != national:
        raise ValueError("Variety totals disagree with national planted area")
    meta["varieties"] = groups


def areas(text, year, meta):
    header = (f"A Snapshot {year}Predictions for this Snapshot are based on data collected "
              f"from NZW members in the {year-1} Biosecurity Vineyard Register.")
    number = r"([1-9]\d{0,2}(?:,\d{3})?)"
    totals = re.findall(r"TOTAL PLANTED AREA " + number + r"ha", text)
    if not text.startswith(header) or len(totals) != 1 or text.count("White Varieties") != 1:
        raise ValueError("Snapshot date, total or layout changed")
    national = int(totals[0].replace(",", ""))
    national_details(text, national, meta)
    block = text.partition("TOTAL PLANTED AREA BY VARIETYREDWHITE")[2].partition("White Varieties")[0]
    # Require the known map labels in order before isolating bad measurements.
    if block.count(" PLANTED ") > len(REGIONS):
        raise ValueError("Missing or unexpected region")
    rows, skipped = [], []
    for region, entry in labelled_entries(block, REGIONS):
        share = r" \((<1%|[0-9]{1,2}%)\)"
        unit = r"(?: ha)?" if region == "MARLBOROUGH" else " ha"
        pattern = " PLANTED " + number + unit + share + "PRODUCING " + number + " ha" + share
        match = re.fullmatch(pattern, entry)
        if not match:
            skipped.append(region)
            continue
        planted, producing = (int(match[i].replace(",", "")) for i in (1, 3))
        if producing > planted:
            skipped.append(region)
            continue
        rows.append(dict(region=region, planted_ha=planted, planted_share=match[2],
                         producing_ha=producing, producing_share=match[4]))
    if not rows:
        raise ValueError("No verifiable regional measurements")
    if skipped:
        meta.update(skipped=skipped, skipped_count=len(skipped))
    return national, rows


def region_key(name):
    return re.sub(r"\s*/\s*", "/", plain(name))


def read(argv):
    meta = provenance(INDEX, OWNER)
    try:
        parser = Parser(description=__doc__, allow_abbrev=False)
        parser.add_argument("--region", help="substring of a region, e.g. Otago")
        parser.add_argument("--json", action="store_true")
        args = parser.parse_args(argv)
        if args.region is not None and not plain(args.region):
            raise InputError("Supply a nonblank region")
        raw, _, final = nzfetch.fetch_bytes(INDEX, allowed_hosts={HOST}, timeout=18, max_bytes=500_000)
        if final.partition("#")[0].removesuffix("/") != INDEX.removesuffix("/"):
            raise ValueError("Unexpected source redirect")
        page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", raw.decode("utf-8"), flags=re.S | re.I)
        current = nztime.now().year
        year, url = latest(page, current)
        scope = ("Prediction year has passed. " if year < current else "") + NOTE
        meta.update(source_url=url, listing_url=INDEX, latest_data=str(year),
                    prediction_year=year, register_year=year-1, scope=scope)
        stats = listing_stats(page, year, url)
        pdf, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=20, max_bytes=2_000_000)
        if final.partition("#")[0] != url:
            raise ValueError("Unexpected snapshot PDF redirect")
        national, rows = areas(text_runs(content(pdf)), year, meta)
        if stats.get("national_producing_ha", 0) > national:
            raise ValueError("National producing area exceeds planted area")
        meta.update(stats)
        meta.update(national_planted_ha=national, total=len(REGIONS), paging_complete=True)
        for measure in ("planted", "producing"):
            regional = None if meta.get("skipped") else sum(row[measure + "_ha"] for row in rows)
            meta[f"regional_{measure}_sum_ha"] = regional
            printed = meta.get(f"national_{measure}_ha")
            if regional is not None and printed is not None and regional != printed:
                meta["scope"] += f" National {measure} area differs from the sum of regions. Reason unknown."
        if meta.get("skipped"):
            meta["scope"] += " Incomplete regional data. Regional sums withheld."
        if args.region:
            query = region_key(args.region)
            rows = [r for r in rows if query in region_key(r["region"])]
        if not rows:
            if meta.get("skipped"):
                raise ValueError("Cannot verify requested region. Skipped " + ", ".join(meta["skipped"]))
            raise InputError("No matching NZW region")
        meta["returned"] = len(rows)
        return result_envelope(rows, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing New Zealand time zone data", meta)
    except nzfetch.UnexpectedReply as exc:
        return error_envelope(6, str(exc), meta, retry_after=exc.retry_after)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta,
                              retry_after=exc.retry_after)
    except (ValueError, zlib.error, OverflowError) as exc:
        return error_envelope(6, f"Invalid vineyard snapshot: {exc}", meta)


def main(argv):
    data = read(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{OWNER} | {meta['source_url']} | retrieved {meta['retrieved_at']}")
        print(f"{meta['prediction_year']} prediction from {meta['register_year']} register | {meta['scope']}")
        print("Listing", meta["listing_url"], meta.get("listing_date", "date unknown"))
        if meta.get("skipped"):
            print("Skipped", meta["skipped_count"], *meta["skipped"], sep=" | ")
        for measure in ("planted", "producing"):
            printed = meta.get(f"national_{measure}_ha")
            regional = meta[f"regional_{measure}_sum_ha"]
            if printed is not None:
                line = f"{measure.title()} nationally {printed} ha"
                if regional is not None:
                    line += f" | regions sum {regional} ha"
                print(line)
        if "vineyard_count" in meta:
            print(f"{meta['vineyard_count']} vineyards | average planted area {meta['average_planted_ha']} ha")
        for colour, group in meta.get("varieties", {}).items():
            if group.get("skipped"):
                print(f"Skipped {colour} varieties", group["skipped_count"], *group["skipped"], sep=" | ")
            print(f"National {colour} plantings {group['planted_ha']} ha | shares within {colour}",
                  *(f"{name} {share}" for name, share in group["shares"].items()), sep=" | ")
        print(f"{meta['returned']} of {meta['total']} regions on one page")
        for r in data["results"]:
            print("{region} | planted {planted_ha} ha ({planted_share}) | producing {producing_ha} ha ({producing_share})".format(**r))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
