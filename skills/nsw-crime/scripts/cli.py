#!/usr/bin/env python3
"""Read recorded offences from a NSW BOCSAR summary workbook."""
import unicodedata
import argparse
import html
import io
import json
import math
import re
import sys
import zipfile
import zlib
from collections import Counter
from datetime import date, datetime
from pathlib import Path
from xml.etree import ElementTree as ET
from zoneinfo import ZoneInfo

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "bocsar.nsw.gov.au"
INDEX = "https://bocsar.nsw.gov.au/statistics-dashboards/crime-and-policing/lga-excel-crime-tables.html"
PUBLISHER = "NSW Bureau of Crime Statistics and Research"
LICENCE = "CC BY 4.0 with exceptions"
OPTIONS = dict(timeout=15, max_bytes=1_000_000, allowed_hosts={HOST})


def age_warning(days):
    return " The quarterly directory is over 125 days old. Check for updates." if days > 125 else ""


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


def key(label):
    return plain(label).replace(" ", "")


def directory(page, today, skipped):
    stamp = re.search(r'Last updated:.*?<time datetime="([\d-]+)"', page, re.S)
    if not stamp or date.fromisoformat(stamp[1]) > today:
        raise ValueError("Missing or stale quarterly directory date")
    areas = {}
    links = re.findall(r'<a\b[^>]*href="(/content/dam/dcj/bocsar/documents/publications/lga/'
                       r'[^"]*)"[^>]*>(.*?)</a>', page, re.S)
    if not links or len(links) != page.count("XLSX,"):
        raise ValueError("Incomplete workbook directory")
    for path, anchor in links:
        name = html.unescape(re.sub("<[^>]+>", "", anchor)).replace("\u200b", "").strip()
        # The directory misspells Gundagai. The file and the sheet agree.
        if name == "Cootamundra-Gandagai" and path.endswith("/Cootamundra-GundagaiLGA.xlsx"):
            name = "Cootamundra-Gundagai"
        if name == "Incustody":
            name = "In Custody"
        if not key(name) or not re.fullmatch(r"[A-Za-z-]+\.xlsx", path.split("/lga/", 1)[1]):
            skipped.append(name or path)
            continue
        row = dict(area=name, workbook="https://" + HOST + path)
        if areas.setdefault(key(name), row) != row:
            raise ValueError("Ambiguous area")
    if not {"newsouthwales", "greatersydney", "regionalnewsouthwales"} <= areas.keys():
        raise ValueError("Missing state or regional workbook")
    return areas, stamp[1]


def cells(blob):
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        def xml(path):
            if archive.getinfo(path).file_size > 2_000_000:
                raise ValueError("Oversized worksheet")
            return ET.fromstring(archive.read(path))

        first = xml("xl/workbook.xml").find("./{*}sheets/{*}sheet")
        if first is None or first.get("name") != "Summary of offences":
            raise ValueError("Expected offence summary sheet")
        strings = ["".join(t.text or "" for t in s.findall(".//{*}t"))
                   for s in xml("xl/sharedStrings.xml")]
        values = {}
        for c in xml("xl/worksheets/sheet1.xml").findall(".//{*}c"):
            v = c.findtext("{*}v")
            if v is None:
                continue
            if c.get("t") == "s":
                v = strings[int(v)] if v.isdecimal() and len(v) < 8 and int(v) < len(strings) else ""
            elif c.get("t", "n") not in {"n", "str"}:
                v = ""
            address = c.attrib["r"]
            # Conflicting cells invalidate the corresponding row or heading.
            values[address] = "" if address in values else v.strip()
    return values


def rate(value):
    if value == "nc":
        return None
    n = float(value)
    if not math.isfinite(n) or n < 0:
        raise ValueError("Invalid rate")
    return round(n, 1)


def summary(c, area, today, skipped, extended=False):
    expected = "NSW Regional" if area == "Regional New South Wales" else area
    if key(c["A5"].removesuffix(" Local Government Area")) != key(expected):
        raise ValueError("Workbook area differs from directory")
    headers = {"G6": "Number of incidents", "Q6": "Rate per 100,000 population",
               "A7": "Offence group", "B7": "Offence type", "A8": "The major offences",
               "B8": "Murder^", "A21": "Other Homicide"}
    if any(c[k] != v for k, v in headers.items()) or "counts of recorded victims" not in c["A74"]:
        raise ValueError("Offence definitions or columns changed")
    if extended and (c.get("B23") != "Manslaughter^" or c.get("A70") != "Transport regulatory offences"
                     or c.get("A71") != "Other offences" or any(c.get(col + "71") for col in "OPYZ")):
        raise ValueError("Additional offence definitions or boundaries changed")
    periods = [c["O7"], c["P7"]]
    if periods != [c["Y7"], c["Z7"]] or c["C1"] != periods[1]:
        raise ValueError("Count and rate periods differ")
    dates = [datetime.strptime(part, "%B %Y").date() for period in periods for part in period.split(" - ")]
    months = [d.year * 12 + d.month for d in dates]
    if ([m - months[0] for m in months] != [0, 11, 12, 23]
            or today.year * 12 + today.month <= months[-1]):
        raise ValueError("Unexpected or stale annual periods")
    rows = []
    # These rows have a standalone label in A. Never substitute a group
    # heading for a missing offence type in B.
    standalone = {25, 29, 30, 31, 32, 39, 56, 61, 62, 63, 70}
    labels = {i: c.get(("A" if i in standalone else "B") + str(i), "").removesuffix("^")
              for i in range(8, 71 if extended else 21)}
    # A duplicate does not tell us which row has the correct counts.
    counts = Counter(plain(label) for label in labels.values())
    for i, label in labels.items():
        if not plain(label) or counts[plain(label)] > 1:
            skipped.append(f"row {i} ({label or 'missing label'})")
            continue
        row = {"offence": label, "unit": "recorded victims" if i in (8, 23) else "recorded incidents"}
        try:
            for field, count_col, rate_col in (("previous", "O", "Y"), ("latest", "P", "Z")):
                count = c[count_col + str(i)]
                if not count.isdecimal():
                    raise ValueError("Invalid count")
                row[field] = dict(count=int(count), rate_per_100000=rate(c[rate_col + str(i)]))
        except (ValueError, KeyError):
            skipped.append(f"row {i} ({label})")
            continue
        rows.append(row)
    if not rows:
        raise ValueError("No verifiable offence rows")
    return rows, periods


def download(url):
    body, _, final = nzfetch.fetch_bytes(url, **OPTIONS)
    # BOCSAR shortens its workbook links without changing the document path.
    canonical = url.replace("/content/dam/dcj/bocsar/documents/", "/documents/", 1)
    if final.partition("#")[0] not in (url, canonical):
        raise ValueError("Unexpected BOCSAR redirect")
    return body


def lookup(argv):
    url = INDEX
    try:
        parser = Parser(description=__doc__, allow_abbrev=False)
        commands = parser.add_subparsers(dest="command", required=True)
        commands.add_parser("areas", allow_abbrev=False)
        for name in ("major", "offences"):
            cmd = commands.add_parser(name, allow_abbrev=False)
            cmd.add_argument("area")
            cmd.add_argument("--offence", help="case-insensitive label fragment")
        for cmd in commands.choices.values():
            cmd.add_argument("--json", action="store_true")
        args = parser.parse_args(argv)
        today = datetime.now(ZoneInfo("Australia/Sydney")).date()
        skipped = []
        areas, updated = directory(download(url).decode("utf-8"), today, skipped)
        rows = list(areas.values())
        meta = provenance(url, PUBLISHER, licence=LICENCE, latest_data=updated)
        total = len(rows) + len(skipped)
        warning = age_warning((today - date.fromisoformat(updated)).days)
        if args.command != "areas":
            area = plain(args.area)
            local = area.removesuffix(" lga").removesuffix(" local government area")
            area_key = key(local)
            aliases = {"nsw": "newsouthwales", "regionalnsw": "regionalnewsouthwales",
                       "cootamundragandagai": "cootamundragundagai"}
            area_key = aliases.get(area_key, area_key)
            if local != area and area_key in {"newsouthwales", "regionalnewsouthwales", "greatersydney", "incustody"}:
                raise InputError("That reporting area is not an LGA. Use areas for published names.")
            if area_key not in areas:
                if skipped:
                    raise ValueError(f"Incomplete area directory. Skipped {len(skipped)}: {skipped}")
                raise InputError("Unknown area. Use areas for published names.")
            selected = areas[area_key]
            url = selected["workbook"]
            blob = download(url)
            extended = args.command == "offences"
            before = len(skipped)
            rows, periods = summary(cells(blob), selected["area"], today, skipped, extended)
            total = len(rows) + len(skipped) - before
            if extended:
                warning += (" Robbery includes its weapon subtypes. Do not sum rows."
                            " BOCSAR warns that individual robbery subtype rates are unreliable."
                            " Additional rates are shown as stored despite the workbook note"
                            " that rates are only calculated for major offences.")
            if args.offence is not None:
                value = plain(args.offence)
                rows = [r for r in rows if value and value in plain(r["offence"])]
                if not rows:
                    if len(skipped) > before:
                        raise ValueError(f"Incomplete offence rows. Skipped {len(skipped)}: {skipped}")
                    raise InputError("Check the offence label. Use offences without --offence for all labels.")
            meta = provenance(url, PUBLISHER, licence=LICENCE, latest_data=periods[1])
            meta.update(area=selected["area"], previous_period=periods[0], directory_updated=updated,
                        directory_url=INDEX, rate_note="Null means rate not calculated by BOCSAR (nc)")
            end = datetime.strptime(periods[1].split(" - ")[-1], "%B %Y")
            if (today.year - end.year) * 12 + today.month - end.month > 6:
                warning += " The latest period ended over six months ago."
        if skipped:
            warning += f" Skipped {len(skipped)}: {', '.join(skipped)}."
        meta.update(partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)
        if warning:
            meta["warning"] = warning.strip()
        meta.update(total=total, returned=len(rows), paging_complete=True)
        return result_envelope(rows, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(url, PUBLISHER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc),
                              provenance(url, PUBLISHER), retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, IndexError, ET.ParseError, OSError, RuntimeError,
            zlib.error, zipfile.BadZipFile) as exc:
        return error_envelope(6, f"Cannot verify BOCSAR data: {exc}", provenance(url, PUBLISHER))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        m = data["meta"]
        print(f"Source: {PUBLISHER} | {m['source_url']} | retrieved {m['retrieved_at']}")
        print(f"{m['returned']} of {m['total']} rows | {m['latest_data']}")
        if m.get("warning"):
            print(m["warning"])
        if "area" in m:
            print(f"{m['area']} | {m['previous_period']} then {m['latest_data']} | count (rate per 100,000)")
        for r in data["results"]:
            if "area" in r:
                print(r["area"], r["workbook"])
                continue
            def show(x):
                rate_value = x["rate_per_100000"]
                return f"{x['count']} ({rate_value if rate_value is not None else 'not calculated'})"
            print(f"{r['offence']} | {r['unit']} | {show(r['previous'])} | {show(r['latest'])}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
