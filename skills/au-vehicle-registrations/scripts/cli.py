#!/usr/bin/env python3
"""Read national and state motor vehicle estimates from the BITRE workbook."""
import argparse
import io
import json
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
import zlib
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "www.bitre.gov.au"
INDEX = f"https://{HOST}/roads-vehicles"
OWNER = "Bureau of Infrastructure and Transport Research Economics"
REGIONS = {"nsw": "New South Wales", "vic": "Victoria", "qld": "Queensland", "sa": "South Australia",
           "wa": "Western Australia", "tas": "Tasmania", "nt": "Northern Territory",
           "act": "Australian Capital Territory", "au": "Australia"}
TYPES = ("Passenger vehicles", "Campervans", "Light commercial vehicles", "Light rigid trucks",
         "Heavy rigid trucks", "Articulated trucks", "Non-freight-carrying vehicles", "Light buses",
         "Heavy buses", "Motorcycles", "Total motor vehicles")
POWER = ("Petrol", "Diesel", "Dual fuel / other", "BEV / FCEV", "HEV", "PHEV", "Other", "Total")
NOTICE = ("Motor vehicles registered for unrestricted road use. Separate breakdowns by type and motive power. "
          "Some estimates are perturbed for confidentiality. Totals may differ from sums.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def require(ok, message="unverified BITRE table structure"):
    if not ok:
        raise ValueError(message)


def release(today):
    def page(url):
        raw = nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=18, max_bytes=1_000_000)
        require("</html>" in raw and not re.search(r"""rel=['"]next""", raw), "incomplete catalogue")
        return raw

    years = re.findall(r'href="(?:https://www\.bitre\.gov\.au)?/resource/roads-vehicles/'
                       r'road-vehicles-australia-january-([0-9]{4})"', page(INDEX))
    require(years, "no annual publication")
    year = int(max(years))
    require(today.year - 1 <= year <= today.year, "outdated or future release")
    url = f"https://{HOST}/resource/roads-vehicles/road-vehicles-australia-january-{year}"
    book = f"https://{HOST}/sites/default/files/documents/bitre-road-vehicles-australia-january-{year}.xlsx"
    require(f'href="{book}"' in page(url), "annual workbook link changed")
    return year, url, book


def tables(body):
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        def xml(path):
            require(archive.namelist().count(path) == 1 and archive.getinfo(path).file_size <= 2_000_000)
            raw = archive.read(path)
            require(b"<!DOCTYPE" not in raw)
            return ET.fromstring(raw)

        strings = ["".join(t.text or "" for t in s.iterfind(".//{*}t"))
                   for s in xml("xl/sharedStrings.xml")]

        def sheet(number):
            out = {}
            root = xml(f"xl/worksheets/sheet{number}.xml")
            for c in root.iterfind(".//{*}sheetData/{*}row/{*}c"):
                ref = c.attrib["r"]
                require(ref not in out, "duplicate Excel cell")
                value = c.findtext("{*}v")
                if value is None:
                    continue
                kind = c.get("t", "n")
                if kind == "s":
                    value = strings[int(value)] if value.isdigit() and int(value) < len(strings) else ""
                elif kind not in ("str", "n"):
                    value = ""
                out[ref] = " ".join(value.split())
            return out
        return sheet(2), sheet(6)


def parse(body, region, year, selected, today):
    types, power = tables(body)
    place = REGIONS[region]
    years = f"{year-2}, {year-1} & {year}"
    published = datetime.strptime(types["B4"], "Released: %d %B %Y").date()
    require(published.year == year and 0 <= (today - published).days <= 450, "stale or future publication")
    for cells, number, label, headers, line in (
            (types, 1, "type of vehicle", tuple(REGIONS.values()), 8),
            (power, 5, "motive power type", POWER, 9)):
        require(cells["C2"] == OWNER and cells["B3"] == f"Road vehicles Australia, 31 January {year}"
                and cells["B4"] == types["B4"] and cells["B6"] == f"Table {number}"
                and cells["C6"] == f"Motor vehicles on register, by {label} and state/territory of registration, {years}"
                and cells[f"B{line}"] == "Year")
        for i, header in enumerate(headers):
            column = chr(ord("C") + i)
            require(cells[column + str(line)] == header and cells[column + str(line + 1)] == "(vehicles)")
    require(types["B54"] == power["B49"] == "Source: BITRE estimates." and power["C8"] == "ICE"
            and "perturbed" in power["B47"] and "BEV / FCEV" in power["B48"])
    rows, skipped = [], []

    def observation(table, label, cells, ref):
        raw = cells.get(ref, "")
        if not re.fullmatch(r"[0-9]{1,9}", raw):
            skipped.append(f"Table {table} {label} ({ref})")
            return
        rows.append(dict(table=table, category=label, vehicles=int(raw)))

    column = chr(ord("C") + list(REGIONS).index(region))
    offset = selected - year + 3
    for i, label in enumerate(TYPES):
        base = 10 + 4*i
        line = base + offset
        if types.get(f"C{base}") != label or types.get(f"B{line}") != str(selected):
            skipped.append(f"Table 1 {label} (unverified heading or year)")
            continue
        observation(1, label, types, column + str(line))
    base = 11 + 4*list(REGIONS).index(region)
    line = base + offset
    for i, label in enumerate(POWER):
        if power.get(f"C{base}") != place or power.get(f"B{line}") != str(selected):
            skipped.append(f"Table 5 {label} (unverified region or year)")
            continue
        observation(5, label, power, chr(ord("C") + i) + str(line))
    require(rows, "no verifiable estimates")
    return published.isoformat(), rows, skipped, power["B48"]


def lookup(args):
    today = datetime.now(timezone.utc).date()
    year, url, book = release(today)
    selected = year if args.year is None else args.year
    if not year - 2 <= selected <= year:
        raise Invalid(f"select a year from {year - 2} through {year}")
    body = nzfetch.fetch_bytes(book, allowed_hosts={HOST}, timeout=18, max_bytes=2_000_000)[0]
    published, rows, skipped, definitions = parse(body, args.region, year, selected, today)
    credit = f"© Commonwealth of Australia {year}"
    meta = provenance(url, OWNER, licence="CC BY 4.0", latest_data=f"{selected}-01-31")
    meta.update(publication_date=published, region=REGIONS[args.region], workbook=book,
                total=len(rows) + len(skipped), returned=len(rows), paging_complete=True,
                skipped=skipped, skipped_count=len(skipped), partial=bool(skipped), credit=credit,
                warning=NOTICE, definitions=definitions)
    return result_envelope(rows, meta)


def display(data):
    m = data["meta"]
    print("BITRE", m["credit"], "CC BY 4.0", m["source_url"])
    print(m["region"], "on", m["latest_data"], "published", m["publication_date"], "retrieved", m["retrieved_at"])
    print(m["workbook"], "|", m["returned"], "of", m["total"], "estimates, full workbook")
    print(NOTICE)
    print(m["definitions"])
    if m["partial"]:
        print("Partial. Skipped", m["skipped_count"], *m["skipped"])
    for row in data["results"]:
        print("Table", row["table"], row["category"], row["vehicles"], "vehicles")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("region", type=str.lower, choices=REGIONS)
    parser.add_argument("--year", type=int)
    parser.add_argument("--json", action="store_true")
    try:
        data = lookup(parser.parse_args(argv))
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, RuntimeError, zipfile.BadZipFile,
            ET.ParseError, zlib.error, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        prefix = "network error: " if code in (4, 5) else "Cannot confirm registrations: "
        data = error_envelope(code, prefix + str(exc), provenance(INDEX, OWNER, licence="CC BY 4.0"),
                              retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        display(data)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
