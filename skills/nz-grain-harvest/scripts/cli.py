#!/usr/bin/env python3
"""Canonical Python CLI for nz-grain-harvest."""
from __future__ import annotations

import argparse
from datetime import date, datetime
import html
import io
from pathlib import Path
import re
import time
from urllib.parse import parse_qs, urlsplit
import xml.etree.ElementTree as ET
import zipfile
import zlib
import json
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import unicodedata
import nzfetch
from nztime import NZ

from provenance import error_envelope, provenance, result_envelope

SOURCE_URL = "https://www.stats.govt.nz/publications/?categoryFiltersID=139&dateFiltersID=4&filters=Information+releases%2CAgricultural+production+statistics&start=0"
PUBLISHER = "Stats NZ"
LICENCE = "CC BY 4.0, Stats NZ"
BASE = "https://www.stats.govt.nz"
HOSTS = {"www.stats.govt.nz"}
TITLE = "Agricultural production statistics: Year to June "
REGIONS = ["Northland", "Auckland", "Waikato", "Bay of Plenty", "Gisborne", "Hawke's Bay",
           "Taranaki", "Manawatū-Whanganui", "Wellington", "Total North Island", "Tasman",
           "Nelson", "Marlborough", "West Coast", "Canterbury", "Otago", "Southland",
           "Chatham Islands", "Total South Island", "Total New Zealand"]
CROPS = {"wheat": (10, "CDEFGH"), "barley": (10, "IJKLMN"), "maize": (36, "CDEFGH")}
NOTE = ("Years end 30 June NZ. Estimates rounded to 100 tonnes or hectares. Published changes use "
        "unrounded values. Totals may differ from sums. '-' means nil or zero at published precision, "
        "null means suppressed. Nelson latest year and changes withheld per footnote 5 despite dashes.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def page(url):
    raw, _, final = nzfetch.fetch_bytes(url, timeout=35, max_bytes=1_000_000, allowed_hosts=HOSTS)
    if url == SOURCE_URL:
        target = urlsplit(final)
        require(target.hostname in HOSTS and target.path.rstrip("/") == "/publications"
                and parse_qs(target.query, keep_blank_values=True) == parse_qs(urlsplit(url).query),
                "Redirect changed the publication filters or page")
    else:
        require(final == url, "Unexpected release redirect")
    body = raw.decode("utf-8", "replace")
    require(body.rstrip().endswith("</html>") and "\ufffd" not in body, "Incomplete publication page")
    records = [json.loads(html.unescape(s)) for s in re.findall(r'data-value="(\{&quot;[^"]+)"', body)]
    data, = [v for v in records if isinstance(v, dict) and "PageLink" in v]
    return data


def latest(today):
    index = page(SOURCE_URL)
    paging, releases = index["Pagination"], index["PaginatedBlockPages"]
    require(index["PageLink"] == "/publications/" and paging["currentPage"] == 1
            and paging["pageStart"] == 0 and not paging["notFirstPage"]
            and len(releases) == paging["pageLength"] > 0, "Incomplete release index")
    dates = [datetime.strptime(r["PageDate"], "%Y-%m-%d %H:%M:%S").date() for r in releases]
    require(dates == sorted(dates, reverse=True) and dates.count(dates[0]) == 1
            and dates[0] <= today, "Unordered or future releases")
    first = releases[0]
    match = re.fullmatch(re.escape(TITLE) + r"(20\d\d)", first["Title"])
    require(match, "Latest release is not the expected annual table")
    year = int(match[1])
    path = f"/information-releases/agricultural-production-statistics-year-to-june-{year}/"
    require(first["PageLink"] == path and year == dates[0].year - 1, "Unexpected release year or path")
    time.sleep(10)
    data = page(BASE + path)
    require(all(data[k] == first[k] for k in ("PageLink", "Title", "PageDate")), "Mismatched release")
    require(all(isinstance(b, dict) for b in data["PageBlocks"]), "Malformed release block")
    book, = [x["DocumentLink"] for b in data["PageBlocks"] for x in b.get("BlockDocuments", [])
             if x["DocumentExtension"] == "xlsx"]
    require(book == f"/assets/Uploads/Agricultural-production-statistics/Agricultural-production-statistics-Year-to-June-{year}"
            f"/Download-data/agricultural-production-statistics-year-to-june-{year}.xlsx", "Changed workbook URL")
    return year, dates[0].isoformat(), BASE + path, BASE + book


def worksheet(blob, number):
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        def xml(path):
            if archive.namelist().count(path) != 1 or archive.getinfo(path).file_size > 1_000_000:
                raise ValueError("Unexpected workbook part")
            return ET.fromstring(archive.read(path))

        strings = ["".join(t.text or "" for t in s.findall(".//{*}t")).strip()
                   for s in xml("xl/sharedStrings.xml")]
        sheet = xml(f"xl/worksheets/sheet{number}.xml")
        cells = {}
        for cell in sheet.findall(".//{*}c"):
            raw = cell.findtext("{*}v")
            if raw is None:
                continue
            key, kind = cell.attrib["r"], cell.get("t", "n")
            if key in cells:
                raise ValueError("Duplicate cell")
            if kind == "s" and raw.isdigit() and int(raw) < len(strings):
                cells[key] = strings[int(raw)]
            else:
                # Leave Excel errors and broken string references unreadable.
                cells[key] = raw if kind == "n" else ""
        return cells


def measure(values, nelson):
    result = {}
    for key, raw in zip(("previous", "current", "change_percent"), values):
        if nelson and key != "previous":
            require(raw in ("-", "S"), "Nelson suppression changed")
            value = None
        elif raw in ("S", "-"):
            value = None if raw == "S" else raw
        elif key == "change_percent":
            require(re.fullmatch(r"-?\d+(\.\d+)?", raw), "Unknown percentage")
            value = round(float(raw), 1)
            require(abs(float(raw) - value) < 1e-8, "Unexpected change precision")
        else:
            require(raw.isdigit() and int(raw) % 100 == 0, "Unexpected tonnage or area")
            value = int(raw)
        result[key] = value
    return result


def parse(cells, year):
    expected = {"A1": "Table 8", "A2": "Grain crops(1)(2)(3)(4)(5)", "A3": "By region",
                "A5": "Region", "C5": "Harvested in year to 30 June", "C6": "Wheat", "I6": "Barley",
                "A32": "Region", "C32": "Maize grain", "A65": "S", "B65": "suppressed",
                "A66": "-", "B66": "nil or zero", "A68": "Source: Stats NZ",
                "B57": f"{year-1} and {year} were agricultural production survey years.",
                "B58": "Figures may not add to the totals due to rounding.",
                "B59": "Estimates have been rounded to the nearest 100 tonnes or hectares.",
                "B60": "Percentage changes are calculated on unrounded numbers.",
                "B61": f"Nelson region statistics for {year} are suppressed because the sampling error "
                       "could not be calculated for this region. See the technical notes for more information."}
    for i, groups in [(7, "CFIL"), (33, "CF")]:
        expected.update({f"{col}{i}": unit for col, unit in zip(groups, ["Tonnes", "Hectares"] * 2)})
        expected.update({f"{col}{i+1}": label for col, label in zip("CDEFGHIJKLMN"[:3*len(groups)],
                         [str(year-1), str(year), "% change"] * 4)})
    require(all(cells.get(k) == v for k, v in expected.items()), "Table headers, years or footnotes changed")
    rows, skipped = [], []
    for crop, (start, columns) in CROPS.items():
        labels = [plain(cells.get(f"A{i}")) for i in range(start, start + len(REGIONS))]
        require(sum(a != plain(b) for a, b in zip(labels, REGIONS)) <= 1, "Changed regional layout")
        for i, region in enumerate(REGIONS, start):
            try:
                label = cells.get(f"A{i}")
                require(plain(label) == plain(region), "Unverified region label")
                require(labels.count(plain(region)) == 1, "Duplicate region label")
                values = [cells[f"{col}{i}"] for col in columns]
                rows.append(dict(region=label, crop="maize grain" if crop == "maize" else crop, sheet_row=i,
                                 tonnes=measure(values[:3], region == "Nelson"),
                                 hectares=measure(values[3:], region == "Nelson")))
            except (KeyError, ValueError) as exc:
                skipped.append(f"Table 8 row {i} ({region}, {crop}): {exc}")
    return rows, skipped


def crop_name(value):
    name = plain(value)
    return "maize" if name == "maize grain" else name


def read(argv):
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
    parser = ArgumentParser(description="Stats NZ annual grain harvest", allow_abbrev=False)
    parser.add_argument("--region", help="full region or total label, North Island, South Island or NZ")
    parser.add_argument("--crop", type=crop_name, choices=CROPS, help="maize also accepts 'maize grain'")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        region = plain(args.region) if args.region is not None else None
        if region in ("north island", "south island", "new zealand", "nz"):
            region = "total new zealand" if region == "nz" else "total " + region
        if region is not None and region not in {plain(r) for r in REGIONS}:
            raise InputError("Choose a region from " + ", ".join(REGIONS))
        today = datetime.now(NZ).date()
        year, released, report, book = latest(today)
        time.sleep(10)
        data, _, final = nzfetch.fetch_bytes(book, timeout=35, max_bytes=2_000_000, allowed_hosts=HOSTS)
        require(final == book, "Unexpected workbook redirect")
        cells = worksheet(data, 9)
        rows, skipped = parse(cells, year)
        matches = [r for r in rows if (not region or region == plain(r["region"]))
                   and (not args.crop or args.crop == r["crop"].split()[0])]
        meta = provenance(report, PUBLISHER, licence=LICENCE, latest_data=f"{year}-06-30")
        meta.update(workbook_url=book, release_date_nz=released, previous_year=year-1, current_year=year,
                    scope=NOTE, nelson_note=cells["B61"], paging_complete=True, total=len(rows) + len(skipped),
                    skipped=skipped, skipped_count=len(skipped), partial=bool(skipped),
                    returned=len(matches), index_url=SOURCE_URL, selection="Newest release on first index page")
        require(matches, "Requested harvest data unreadable. Skipped " + ", ".join(skipped))
        if (today - date.fromisoformat(released)).days > 460:
            meta["scope"] += " Stale release. Latest publication over 460 days old."
        return result_envelope(matches, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"Stats NZ unavailable: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, IndexError, ET.ParseError, zipfile.BadZipFile,
            OverflowError, RuntimeError, EOFError, zlib.error, NotImplementedError) as exc:
        return error_envelope(6, f"Check Stats NZ release and workbook: {exc}", meta)


def main(argv):
    data = read(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        m = data["meta"]
        print(f"Stats NZ | released {m['release_date_nz']} | {m['returned']} of {m['total']} rows "
              f"in Table 8 | {m['previous_year']} to {m['current_year']}")
        print(m["scope"].replace("null", "S"))
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        print(m["source_url"], "retrieved", m["retrieved_at"])
        print(m["workbook_url"])
        for r in data["results"]:
            print(r["region"], r["crop"], sep=" | ")
            for unit in ("tonnes", "hectares"):
                prev, current, change = [v if v is not None else "S" for v in r[unit].values()]
                print(f"  {unit} {prev} to {current} | change (%) {change}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
