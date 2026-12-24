#!/usr/bin/env python3
"""Read APRA's monthly deposits and loans on Australian books."""
import html
import unicodedata
import argparse
import io
import json
import math
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
import zlib
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "www.apra.gov.au"
PAGE = "https://www.apra.gov.au/news-and-publications/monthly-authorised-deposit-taking-institution-statistics"
OWNER = "Australian Prudential Regulation Authority"
TERMS = "© APRA, CC BY 3.0 Australia (workbook Notes)"
SCOPE = ("Australian books of selected individual ADIs, unconsolidated. Amounts in AUD millions. "
         "Resident totals include the sectors shown. Intra-group column omitted.")
SECTORS = {"B": "Non-financial businesses", "C": "Financial institutions", "D": "General government"}
COMMUNITY = "Community service organisations"
LOANS = {**SECTORS, "E": "Housing: Owner-occupied", "F": "Housing: Investment",
         "G": "Credit cards", "H": "Other"}
DEPOSITS = {**SECTORS, "E": "Households", "F": COMMUNITY, "G": "Total residents deposits"}


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def release(page, today):
    title = "Monthly authorised deposit-taking institution statistics "
    links = re.findall(r'<a href="(/system/files/\d{4}-\d{2}/' + title.replace(" ", "%20")
                       + r'([A-Za-z]+)%20(20\d\d)(?:_\d+)?\.xlsx)"[^>]*>(.*?)</a>', page, re.S)
    if len(links) != 1 or "</html>" not in page:
        raise ValueError("Missing or ambiguous monthly APRA download")
    empty_page.no_next_page(page)
    path, month, year, tile = links[0]
    label = month + " " + year
    if f">{title}{label}</span>" not in tile:
        raise ValueError("Changed monthly report title")
    stamp, = re.findall(r"<span>(\d+ [A-Za-z]+ \d{4})</span>", tile)
    (scheduled, edition), = re.findall(r"Next release</h2>\s*<p>([\w ]+) \(([\w ]+) edition\)</p>", page)
    published = datetime.strptime(stamp, "%d %B %Y").date()
    following = datetime.strptime(scheduled, "%d %B %Y").date()
    period = datetime.strptime(label, "%B %Y").date()
    next_period = (period + timedelta(days=32)).replace(day=1)
    if (edition != next_period.strftime("%B %Y") or not next_period <= published <= today
            or following <= published):
        raise ValueError("Inconsistent report dates")
    return "https://" + HOST + path, period, published, following


def sheet(xml, strings):
    rows = {}
    for row in xml.findall("{*}sheetData/{*}row"):
        index = int(row.attrib["r"])
        if index in rows:
            raise ValueError("Duplicate worksheet row")
        fields = {}
        for cell in row.findall("{*}c"):
            match = re.fullmatch(r"([A-Z]+)" + str(index), cell.attrib["r"])
            if not match or match[1] in fields:
                raise ValueError("Unexpected cell reference")
            col = match[1]
            value = cell.findtext("{*}v")
            if value is None:
                if cell.get("t", "n") != "n" or len(cell):
                    raise ValueError("Unexpected blank cell")
                continue
            if cell.get("t") == "s" and value.isdigit():
                value = strings[int(value)]
            elif cell.get("t", "n") != "n":
                raise ValueError("Unexpected cell type")
            fields[col] = " ".join(value.split())
        rows[index] = fields
    return rows


def amounts(fields, labels):
    out = {}
    for col, label in labels.items():
        raw = fields[col]
        if not re.fullmatch(r"[0-9]{1,9}(?:\.[0-9]+)?", raw):
            raise ValueError("Missing or invalid amount")
        n = float(raw)
        if not math.isclose(n, round(n, 1), abs_tol=1e-8, rel_tol=0):
            raise ValueError("Changed balance precision")
        out[label] = f"{n:.1f}"
    return out


def balances(rows, period, loans):
    month = period.strftime("%B %Y")
    if loans:
        title = "Table 2 Loans and finance leases on Australian books of selected individual ADIs ($ million)"
        total = "Total residents loans and finance leases"
        header = {"A": month, "E": "Households", "I": COMMUNITY, "J": total, "K": "Intra-group loans and finance leases"}
        if rows[4] != LOANS:
            raise ValueError("Changed loan categories")
        labels = {k: ("Households - " if k in "EFGH" else "") + v for k, v in LOANS.items()}
        labels.update(I=COMMUNITY, J=total)
        first = 5
    else:
        title = "Table 4 Deposits on Australian books of selected individual ADIs ($ million)"
        header = {"A": month, **DEPOSITS}
        labels = DEPOSITS
        first = 4
    if rows[1] != {"A": title} or rows[3] != header:
        raise ValueError("Unexpected table, units, month or columns")
    last, = [i for i, row in rows.items() if row.get("A") == "Total"]
    if last <= first or any(row for i, row in rows.items() if i > last):
        raise ValueError("Unexpected table boundary")
    banks = {}
    for i in range(first, last):
        row = rows[i]
        name = row["A"]
        if not name or name in banks or set(row) - ({"A", *labels} | ({"K"} if loans else set())):
            raise ValueError("Missing or repeated institution or unexpected column")
        banks[name] = amounts(row, labels)
    # The source rounds individual cells independently to tenths of a million.
    for key, value in amounts(rows[last], labels).items():
        if abs(sum(float(r[key]) for r in banks.values()) - float(value)) > 0.05 * (len(banks) + 1) + 1e-7:
            raise ValueError("Balances inconsistent with published total")
    return banks


def parse(raw, period):
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        def read(name):
            if archive.getinfo(name).file_size > 4_000_000 or archive.namelist().count(name) != 1:
                raise ValueError("Unexpected workbook part")
            return ET.fromstring(archive.read(name))

        strings = ["".join(el.itertext()) for el in read("xl/sharedStrings.xml")]
        loans = balances(sheet(read("xl/worksheets/sheet6.xml"), strings), period, True)
        deposits = balances(sheet(read("xl/worksheets/sheet8.xml"), strings), period, False)
    if loans.keys() != deposits.keys():
        raise ValueError("Different institutions in loan and deposit tables")
    return [dict(institution=name, loans_and_finance_leases=row, deposits=deposits[name])
            for name, row in loans.items()]


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("name", help="substring of the institution name")
    parser.add_argument("--json", action="store_true")
    url = PAGE
    try:
        query = plain(parser.parse_args(argv).name)
        if not query:
            raise InputError("Supply an institution name")
        today = datetime.now(ZoneInfo("Australia/Sydney")).date()
        page = nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=12, max_bytes=1_000_000, same_page=True)
        url, period, published, following = release(page, today)
        raw, _, _ = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=1_000_000, same_page=True)
        rows = parse(raw, period)
        matches = [r for r in rows if query in plain(r["institution"])]
        if not matches:
            raise InputError("No matching institution in this APRA monthly report. Check the legal name.")
        meta = provenance(url, OWNER, licence=TERMS, latest_data=period.strftime("%Y-%m"))
        meta.update(publication_url=PAGE, published=published.isoformat(), next_release=following.isoformat(),
                    total=len(rows), returned=len(matches), complete_workbook=True, scope=SCOPE,
                    unit="AUD million", release_due=today >= following)
        return result_envelope(matches, meta)
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER), retry_after=exc.retry_after)
    except ZoneInfoNotFoundError:
        code, message = 3, "Australia/Sydney time zone data unavailable"
    except (ValueError, KeyError, TypeError, IndexError, ET.ParseError, zipfile.BadZipFile,
            RuntimeError, EOFError, zlib.error, OverflowError) as exc:
        code, message = 6, f"Cannot verify APRA workbook: {exc}"
    return error_envelope(code, message, provenance(url, OWNER))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print("APRA | {latest_data} | published {published} | next release {next_release}".format(**meta))
        print("{returned} of {total} institutions | {scope}".format(**meta))
        if meta["release_due"]:
            print("Next publication due. Current amounts unknown.")
        for row in data["results"]:
            print(row["institution"])
            for key in ("loans_and_finance_leases", "deposits"):
                print(key.replace("_", " ").capitalize())
                for label, amount in row[key].items():
                    print(f"  {label}  {amount}")
        print("{source_url} | retrieved {retrieved_at}".format(**meta))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
