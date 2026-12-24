#!/usr/bin/env python3
"""Read APRA private health membership or industry benefits paid by state."""
import html
import unicodedata
import argparse
from datetime import datetime, date
from decimal import Decimal
import io
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
import zlib
from zoneinfo import ZoneInfo

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "www.apra.gov.au"
PAGE = "https://www.apra.gov.au/news-and-publications/annual-private-health-insurance-statistics"
OWNER = "Australian Prudential Regulation Authority"
TERMS = "© Australian Prudential Regulation Authority (APRA) 2024. Workbook CC BY 3.0 Australia."
TITLE = "Annual private health insurance membership and benefits statistics"
AREAS = dict(AU="Australia", NSW="New South Wales", VIC="Victoria", QLD="Queensland",
             SA="South Australia", WA="Western Australia", TAS="Tasmania",
             ACT="Australian Capital Territory", NT="Northern Territory")
BENEFIT_COLUMNS = dict(zip("BCDEFGHIJ", ["NSW", "Vic.", "Qld", "SA", "WA", "Tas.", "ACT", "NT", "Aust."]))
SHEETS = {1: "Cover", 2: "General information", 3: "List of Private Health Insurers",
          4: "M'shipbystate", 15: "Bens by State"}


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


def resolve(page):
    pattern = (r'href="(/system/files/\d{4}-\d{2}/' + TITLE.replace(" ", "%20")
               + r'%20-%20June%20(\d{4})\.xlsx)"')
    (path, year), = re.findall(pattern, page)
    empty_page.no_next_page(page)
    return f"https://{HOST}" + path, int(year)


def sheet(xml, strings):
    rows = {}
    for c in xml.findall(".//{*}row/{*}c"):
        v = c.findtext("{*}v")
        if c.find("{*}f") is not None:
            raise ValueError("Unexpected formula in published table")
        if v is None:
            continue
        col, row = re.fullmatch(r"([A-Z]+)(\d+)", c.attrib["r"]).groups()
        cells = rows.setdefault(int(row), {})
        if col in cells or c.get("t", "n") not in ("s", "n"):
            raise ValueError("Invalid workbook cell")
        if c.get("t") == "s":
            if not v.isdecimal():
                raise ValueError("Invalid string reference")
            v = strings[int(v)]
        cells[col] = v.strip()
    return rows


def workbook(raw):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        def xml(path):
            if z.getinfo(path).file_size > 1_000_000:
                raise ValueError("Oversized workbook part")
            return ET.fromstring(z.read(path))

        if len(set(z.namelist())) != len(z.namelist()):
            raise ValueError("Repeated workbook part")
        names = xml("xl/workbook.xml").findall(".//{*}sheet")
        if any(names[i-1].get("name", "").strip() != name for i, name in SHEETS.items()):
            raise ValueError("Workbook tabs changed")
        strings = ["".join(t.text or "" for t in s.findall(".//{*}t"))
                   for s in xml("xl/sharedStrings.xml")]
        return {i: sheet(xml(f"xl/worksheets/sheet{i}.xml"), strings) for i in SHEETS}


def period(tabs, year, today):
    cover = tabs[1]
    if (cover[20]["B"] != TITLE or cover[22]["B"] != f"{year-1} - {year}"
            or tabs[3][2]["A"] != f"as at 30 June {year}"
            or "Creative Commons Attribution 3.0 Australia" not in tabs[2][3]["A"]):
        raise ValueError("Unexpected workbook period, title or licence")
    release = datetime.strptime(cover[24]["B"], "(Released %d %B %Y)").date()
    end = date(year, 6, 30)
    if not end <= release <= today:
        raise ValueError("Inconsistent or future annual data")
    return end.isoformat(), release.isoformat()


def normal(value):
    return "".join(value.casefold().split())


def membership(tabs, state, fund):
    names, members = tabs[3], tabs[4]
    if names[3] != {"A": "Abbreviated name", "B": "Insurer full name"} or members[1]["A"] != "Membership by state":
        raise ValueError("Changed membership headings")
    funds = {"industry": "Industry"}
    notes = []
    for i, item in names.items():
        if i <= 3:
            continue
        if set(item) == {"A"} and "transferred" in item["A"]:
            notes.append(item["A"])
            continue
        code = normal(item["A"].rstrip("*"))
        if not code or not item["B"] or code in funds or ("*" in item["A"] and not any(
                "transferred" in v["A"] for v in names.values())):
            raise ValueError("Unrecognised fund or note")
        funds[code] = item["B"]
    header = members[3]
    if (len(funds) < 25 or len(header) != len(funds)
            or set(map(normal, header.values())) != set(funds)):
        raise ValueError("Membership and insurer lists disagree")
    base = 4 + 11 * list(AREAS).index(state)
    labels = ["Policies", "Hospital treatment", "General treatment only", "Whole fund",
              "People", "Hospital treatment", "General treatment only", "Whole fund"]
    if members[base]["A"] != AREAS[state] or [members[base+i]["A"] for i in range(2, 10)] != labels:
        raise ValueError("Unknown membership layout")
    rows = []
    for col, code in header.items():
        name = funds[normal(code)]
        counts = [members[base+i][col] for i in (3, 4, 5, 7, 8, 9)]
        if not all(re.fullmatch(r"[0-9]+", v) for v in counts):
            raise ValueError("Missing or invalid membership count")
        if fund and normal(fund) != normal(code) and plain(fund) not in plain(name):
            continue
        fields = ["hospital_policies", "general_only_policies", "whole_fund_policies",
                  "hospital_people", "general_only_people", "whole_fund_people"]
        rows.append(dict(state=state, abbreviation=code, name=name, **dict(zip(fields, map(int, counts)))))
    if not rows:
        raise Invalid("No matching APRA abbreviation or insurer name")
    return rows, notes


def benefits(table, state):
    if (table[1]["A"] != "Hospital and general treatment benefits paid"
            or table[3] != {"A": "All figures $'000", **BENEFIT_COLUMNS}
            or [table[i]["A"] for i in (4, 5, 6)] != ["Hospital treatment*", "General treatment+", "Total benefits"]):
        raise ValueError("Unexpected industry benefits labels or units")
    col = dict(zip([*list(AREAS)[1:], "AU"], BENEFIT_COLUMNS))[state]
    values = [table[i][col] for i in (4, 5, 6)]
    if not all(re.fullmatch(r"\d+(?:\.\d+)?", v) for v in values):
        raise ValueError("Invalid benefit amount")
    fields = ["hospital", "general", "total"]
    amounts = dict(zip(fields, [str(Decimal(v).quantize(Decimal("0.001"))) for v in values]))
    return [dict(state=state, scope="Industry", unit="AUD thousands", **amounts)], [table[i]["A"] for i in (7, 8)]


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("table", choices=["membership", "benefits"])
    parser.add_argument("--state", choices=AREAS, default="AU", type=str.upper)
    parser.add_argument("--fund", type=str.strip, help="APRA abbreviation or name fragment for membership")
    parser.add_argument("--json", action="store_true")
    url = PAGE

    def meta():
        return provenance(url, OWNER, licence=TERMS)

    try:
        args = parser.parse_args(argv)
        if args.fund is not None and (not plain(args.fund) or args.table != "membership"):
            raise Invalid("Use a nonblank fund only for membership. Benefits are industry-wide.")
        url, year = resolve(nzfetch.fetch_text(PAGE, allowed_hosts=[HOST], timeout=15, same_page=True))
        raw, _, _ = nzfetch.fetch_bytes(url, allowed_hosts=[HOST], timeout=40, max_bytes=26_000_000, same_page=True)
        tabs = workbook(raw)
        today = datetime.now(ZoneInfo("Australia/Sydney")).date()
        end, release = period(tabs, year, today)
        if args.table == "membership":
            rows, notes = membership(tabs, args.state, args.fund)
            scope = "Membership at June end. People and policies are separate. Industry is an aggregate."
        else:
            rows, notes = benefits(tabs[15], args.state)
            scope = "Industry payments during the year ending June, AUD thousands rounded to 0.001. No fund breakdown."
        if (today - date.fromisoformat(end)).days > 570:
            scope += " Historical data. The period ended over 570 days ago."
        info = meta()
        info.update(latest_data=end, released=release, listing_url=PAGE, scope=scope, workbook_notes=notes,
                    matched=len(rows), returned=len(rows), paging_complete=True)
        return result_envelope(rows, info)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta(),
                              retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, ET.ParseError,
            zipfile.BadZipFile, RuntimeError, EOFError, zlib.error, ArithmeticError) as exc:
        return error_envelope(6, f"Could not verify APRA workbook: {exc}", meta())


def main(argv):
    result = run(argv)
    m = result["meta"]
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], m["source_url"], file=sys.stderr)
    else:
        print(TERMS, m["source_url"], "retrieved", m["retrieved_at"])
        print("Period end", m["latest_data"], "released", m["released"], m["scope"])
        print(*m["workbook_notes"], sep="\n")
        print(m["returned"], "matches, complete")
        for r in result["results"]:
            print(" | ".join(f"{k}={v}" for k, v in r.items()))
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
