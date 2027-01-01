#!/usr/bin/env python3
"""Canonical Python CLI for nz-business-loans."""
from __future__ import annotations

import argparse
import html
import json
import re
import unicodedata
import xml.etree.ElementTree as ET
from datetime import datetime, date, timedelta
from io import BytesIO
from zipfile import ZipFile, BadZipFile
import zlib
from pathlib import Path
from urllib.parse import unquote, urlsplit
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

SOURCE_URL = "https://www.rbnz.govt.nz/statistics/series/registered-banks/banks-assets-loans-by-business-size"
PUBLISHER = "Reserve Bank of New Zealand"
LICENCE = "Copyright Reserve Bank of New Zealand"


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


ROOT = SOURCE_URL.rsplit("/", 1)[0]
TABLES = {
    "size": ("S35", SOURCE_URL, "Banks: Assets - Loans by business size - S35"),
    "product": ("S36", ROOT + "/banks-assets-business-loans-by-product",
                "Banks: Assets - Business loans by product - S36"),
    "quality": ("S51", ROOT + "/business-loans-by-asset-quality",
                "Banks: Assets- Business loans by asset quality - S51"),
}
HEADERS = {"User-Agent": "RBNZ-Automated-Agent/TheColab/nz-business-loans"}
NOTICE = ("NZ bank business loans at month end, excluding agriculture. Totals and components overlap. "
          "Check revisions and reclassifications. Asset quality coverage differs for business loans "
          "fully secured by residential property. Keep S51 totals separate from S35 and S36.")
GROUPS = {
    "size": {
        "total": ("BSPAS.MALA4.P3",),
        "sme": ("BSNA.MALA4.AR63", "BSNA.MALA4.AR63.ay",),
        "large": ("BSNA.MALA4.AR61", "BSNA.MALA4.AR61ZC", "BSNA.MALA4.AR61ZD",
                  "BSNA.MALA4.AR61.ay",),
        "small": ("BSNA.MALA4.AR69", "BSNA.MALA4.AR69ZC", "BSNA.MALA4.AR69ZC6",
                  "BSNA.MALA4.AR69ZC2", "BSNA.MALA4.AR69ZC3", "BSNA.MALA4.AR69ZD",),
        "medium": ("BSNA.MALA4.AR62", "BSNA.MALA4.AR62ZC", "BSNA.MALA4.AR62ZC6",
                   "BSNA.MALA4.AR62ZC2", "BSNA.MALA4.AR62ZC3", "BSNA.MALA4.AR62ZD",),
    },
    "product": {
        "total": ("BSPAS.MALA4.P3", "BSPA.MALA4.P3N1", "BSPA.MALA4.P3N2",
                  "BSPA.MALA4.P3N3", "BSPA.MALA4.P3N6",),
        "commercial": ("BSPA.MALA4.P3ZC", "BSPA.MALA4.P3N1C", "BSPA.MALA4.P3N2C",
                       "BSPA.MALA4.P3N3C", "BSPA.MALA4.P3N6C",),
        "sme-other": ("BSNA.MALA4.AR63ZD", "BSNA.MALA4.AR63N1D", "BSNA.MALA4.AR63N2D",
                      "BSNA.MALA4.AR63N3D", "BSNA.MALA4.AR63N6D",),
        "large-other": ("BSNA.MALA4.AR61ZD", "BSNA.MALA4.AR61N1D", "BSNA.MALA4.AR61N2D",
                        "BSNA.MALA4.AR61N3D", "BSNA.MALA4.AR61N6D",),
    },
    "quality": {
        "total": ("BSAQS.MPA6A4.P3", "BSAQS.MPA5A4.P3", "BSAQS.MPA4A4.P3",
                  "BSAQS.MPR1A4.P3", "BSAQS.MPR2A4.P3", "BSAQS.MPP1A4.P3",
                  "BSAQS.MPP2A4.P3",),
        "sme": ("BSAQ.M0PA6.A4P3.R63", "BSAQ.M0PA5.A4P3.R63", "BSAQ.M0PA4.A4P3.R63",
                "BSAQS.M0PR1.A4P3.R63", "BSAQS.M0PR2.A4P3.R63", "BSAQ.M0PP1.A4P3.R63",
                "BSAQ.M0PP2.A4P3.R63",),
        "large": ("BSAQ.M0PA6.A4P3.R61", "BSAQ.M0PA5.A4P3.R61", "BSAQ.M0PA4.A4P3.R61",
                  "BSAQS.M0PR1.A4P3.R61", "BSAQS.M0PR2.A4P3.R61", "BSAQ.M0PP1.A4P3.R61",
                  "BSAQ.M0PP2.A4P3.R61",),
    },
}


def option(text):
    """Match pasted labels while keeping canonical option values in results."""
    text = re.sub(r"""["'`´ʻʼ‘-‟′-‶＇]""", "", html.unescape(text))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return re.sub(r"[\s‐-―−]+", "-", text.strip().casefold())


def require(test, message):
    if not test:
        raise ValueError(message)


def read_book(blob):
    with ZipFile(BytesIO(blob)) as archive:
        def xml(path):
            entry = archive.getinfo("xl/" + path)
            require(entry.file_size <= 2_000_000, "Oversize Excel part")
            return ET.fromstring(archive.read(entry))

        book = xml("workbook.xml")
        props = book.find("{*}workbookPr")
        require(props is not None and props.get("date1904", "0") in ("0", "false"), "Changed Excel date base")
        links = {r.attrib["Id"]: r.attrib["Target"] for r in xml("_rels/workbook.xml.rels")}
        strings = ["".join(t.text or "" for t in s.findall(".//{*}t")).strip() for s in xml("sharedStrings.xml")]

        def cells(name):
            sheet, = [s for s in book.find("{*}sheets") if s.get("name") == name]
            require(sheet.get("state", "visible") == "visible", "Hidden workbook sheet")
            target = links[sheet.attrib["{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"]]
            require(re.fullmatch(r"worksheets/sheet\d+\.xml", target), "Unexpected sheet path")
            data = {}
            seen = set()
            sheet_xml = xml(target)
            hidden = set()
            for col in sheet_xml.findall("{*}cols/{*}col"):
                if col.get("hidden", "0") not in ("0", "false"):
                    low, high = int(col.attrib["min"]), int(col.attrib["max"])
                    require(1 <= low <= high, "Invalid column range")
                    hidden.update(chr(64 + i) for i in range(low, min(high, 26) + 1))
            rows = sheet_xml.findall("{*}sheetData/{*}row")
            for cell in (c for row in rows if row.get("hidden", "0") in ("0", "false")
                         for c in row.findall("{*}c")):
                ref = cell.attrib["r"]
                if ref[0] in hidden:
                    continue
                # Even blank cells count when checking for duplicate addresses.
                values = cell.findall("{*}v")
                ambiguous = ref in seen or len(values) > 1
                seen.add(ref)
                if ambiguous:
                    require(name == "Data" and re.fullmatch(r"[B-Z](?:[6-9]|[1-9][0-9]+)", ref),
                            "Ambiguous workbook cell")
                    data[ref] = ""
                    continue
                value = values[0].text if values else None
                if (name == "Data" and re.fullmatch(r"[A-Z]{1,2}(?:[6-9]|[1-9]\d+)", ref)
                        and cell.get("t", "n") != "n"):
                    # Treat text and Excel errors as unavailable observations.
                    data[ref] = ""
                    continue
                if value is None:
                    continue
                if cell.get("t") == "s":
                    require(value.isdigit(), "Bad shared string")
                    value = strings[int(value)]
                else:
                    require(cell.get("t", "n") == "n", "Unknown Excel value type")
                data[ref] = value
            return data
        return cells("Data"), cells("Table Description"), cells("Series Definitions")


def excel_date(value):
    require(value.isdigit() and 0 < int(value) < 100000, "Invalid Excel date")
    return date(1899, 12, 30) + timedelta(days=int(value))


def parse(blob, metric, month, today):
    table, _, title = TABLES[metric]
    data, info, definitions = read_book(blob)
    require(info["B2"] == title and info["B1"] == PUBLISHER and info["A4"] == "Published Date"
            and data["A4"] == "Unit" and data["A5"] == "Series Id"
            and [definitions[c + "1"] for c in "ABCDE"] == ["Group", "Series", "Series Id", "Unit", "Note"],
            f"Unexpected {table} workbook")
    published = excel_date(info["B4"])
    require(published <= today, f"Future business loan release {published}")
    indexes = sorted(int(k[1:]) for k in data if re.fullmatch("A[0-9]+", k) and int(k[1:]) >= 6)
    require(indexes and indexes == list(range(6, 6 + len(indexes))), "Incomplete business loan month sequence")
    last = excel_date(data[f"A{indexes[-1]}"])
    require(18 <= (published - last).days <= 38, "Unexpected lag or missing latest business loan month")
    months = {}
    day = last
    for i in reversed(indexes):
        require(excel_date(data[f"A{i}"]) == day and (day + timedelta(days=1)).day == 1,
                "Unexpected business loan month end")
        months[day.isoformat()[:7]] = str(i)
        day = day.replace(day=1) - timedelta(days=1)
    start = date(2018, 2, 28) if metric == "quality" else date(2016, 11, 30)
    require(day == start, "Changed business loan start month")
    latest = max(months)
    selected = month or latest
    if selected not in months:
        raise InputError(f"Month unavailable for {table}. Range {min(months)} to {latest}")
    series = {code: key for key, codes in GROUPS[metric].items() for code in codes}
    columns = {k[:-1]: v for k, v in data.items() if re.fullmatch("[A-Z]+5", k) and k != "A5"}
    ids = {k[1:]: v for k, v in definitions.items() if re.fullmatch("C[0-9]+", k) and k != "C1"}
    require(len(set(columns.values())) == len(columns) and set(columns.values()) <= series.keys()
            and len(ids) == len(series) and set(ids.values()) == series.keys(), "Changed series identifiers")
    refs = {code: col for col, code in columns.items()}
    results = []
    for row, code in ids.items():
        col = refs.get(code)
        group, label, unit = [definitions[c + row] for c in "ABD"]
        note = definitions.get("E" + row)
        require(group and label and unit in ("NZDm", "%"), f"Check series definition for {code}")
        aligned = (col and [data.get(col + k) for k in "124"] == [group, label, unit]
                   and data.get(col + "3") == ("Yes" if note else None))
        raw = data.get(col + months[selected], "") if aligned else ""
        value = None
        if unit == "NZDm" and re.fullmatch("[0-9]{1,10}", raw):
            value = int(raw)
        if unit == "%" and re.fullmatch(r"-?[0-9]{1,3}(?:\.[0-9]+)?", raw):
            rate = float(raw)
            if (metric == "quality" and 0 <= rate <= 100) or (metric == "size" and rate >= -100):
                value = rate
        results.append(dict(group=group, selection=series[code], measure=label, series=code, value=value,
                            unit="NZD million" if unit == "NZDm" else "%", note=note))
    return published.isoformat(), latest, selected, results


def lookup(argv):
    parser = ArgumentParser(description=NOTICE, allow_abbrev=False)
    parser.add_argument("metric", type=option, choices=TABLES)
    parser.add_argument("--month", type=option, help="YYYY-MM, default latest")
    parser.add_argument("--group", type=option, help="Group within this table. Omit for all series.")
    parser.add_argument("--json", action="store_true")
    args = argparse.Namespace(metric=None)

    def metadata():
        source = TABLES.get(args.metric, TABLES["size"])[1]
        return provenance(source, PUBLISHER, licence=LICENCE)

    try:
        parser.parse_args(argv, namespace=args)
        table = TABLES[args.metric][0]
        if args.group is not None and args.group not in GROUPS[args.metric]:
            raise InputError("Choose --group from " + ", ".join(GROUPS[args.metric]))
        if args.month is not None and not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", args.month):
            raise InputError("Use month YYYY-MM")
        name = table.lower()
        url = f"https://www.rbnz.govt.nz/-/media/project/sites/rbnz/files/statistics/series/l-s/{name}/h{name}.xlsx"
        body, _, final_url = nzfetch.fetch_bytes(
            url, timeout=15, max_bytes=500_000, headers=HEADERS,
            browser_headers=False, allowed_hosts={"www.rbnz.govt.nz"})
        final = urlsplit(final_url)
        expected = urlsplit(url).path
        if (final.scheme != "https" or final.hostname != "www.rbnz.govt.nz"
                or unquote(final.path).lower().rstrip("/") not in (expected, "/en" + expected)):
            raise ValueError("Unexpected redirect away from the requested RBNZ workbook")
        today = datetime.now(NZ).date()
        published, latest, selected, rows = parse(body, args.metric, args.month, today)
        rows = [r for r in rows if not args.group or args.group == r["selection"]]
        unknown = [r["series"] for r in rows if r["value"] is None]
        require(len(unknown) < len(rows), f"No readable {table} observations for selection")
        meta = metadata()
        meta.update(partial=bool(unknown), missing_series=unknown, missing_count=len(unknown),
                    metric=args.metric, table=table, latest_data=published, workbook_url=url,
                    latest_month=latest, month=selected, total=len(rows), returned=len(rows),
                    paging_complete=True, timezone="Pacific/Auckland", notice=NOTICE)
        if (today - date.fromisoformat(published)).days > 45:
            meta["notice"] += " Possibly stale. This release is over 45 days old. Check for an update."
        return result_envelope(rows, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), metadata())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"network error: {exc}", metadata(), retry_after=exc.retry_after)
    except (ValueError, LookupError, TypeError, BadZipFile, ET.ParseError, RuntimeError, zlib.error) as exc:
        return error_envelope(6, f"Cannot verify business loan workbook: {exc}", metadata())


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(LICENCE, "published", meta["latest_data"], "NZ")
        print(meta["table"], meta["month"], meta["returned"], "of", meta["total"], "selected series")
        print(meta["notice"])
        if meta["partial"]:
            print("Partial results. Unknown values", meta["missing_count"], *meta["missing_series"])
        print("Group | Measure | Value | Unit")
        for r in data["results"]:
            value = r["value"]
            print(r["group"], r["measure"],
                  "unknown" if value is None else value, r["unit"], sep=" | ")
            if r["note"]:
                print(" ", r["note"])
        print(meta["workbook_url"])
        print(meta["source_url"], "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
