#!/usr/bin/env python3
"""Read approved funding and estimated abatement from EECA's GIDI project workbook."""
import html
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import io
import json
from pathlib import Path
from urllib.parse import urlsplit
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
import zipfile
import zlib

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.eeca.govt.nz"
BASE = "https://" + HOST
PAGE = BASE + "/co-funding-and-support/previously-funded-projects/approved-gidi-projects/"
OWNER = "Energy Efficiency and Conservation Authority"
HEADINGS = ["Recipient", "Project progress", "Recipient description", "Project or site location",
            "Project title", "Project benefits", "Primary fuel reduced", "Approved co-funding",
            "Estimated annual abatement (tonnes)"]
NOTE = ("Closed fund. Excludes GIDI Partnerships. Approved co-funding in NZD, payments unknown. "
        "Annual abatement estimates in tonnes from applicants. Workbook modification time only.")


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


def source(page):
    if "</html>" not in page or "GIDI Projects - source data" not in page:
        raise ValueError("Missing GIDI source page")
    path, = re.findall(r'href="(/assets/EECA-Resources/Co-funding/GIDI-Projects-source-data\.xlsx)"', page)
    return BASE + path


def parse(raw):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        def read(name):
            if z.namelist().count(name) != 1 or z.getinfo(name).file_size > 2_000_000:
                raise ValueError("Unexpected workbook part")
            return ET.fromstring(z.read(name))

        stamp = read("docProps/core.xml").findtext("{*}modified")
        modified = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        if not stamp.endswith("Z") or modified > datetime.now(timezone.utc):
            raise ValueError("Missing or future modification time")
        tab, = read("xl/workbook.xml").findall("{*}sheets/{*}sheet")
        if tab.get("name") != "GIDI Projects - Source Data":
            raise ValueError("Unexpected worksheet")
        sheet = read("xl/worksheets/sheet1.xml")
        table = read("xl/tables/table1.xml")
        strings = ["".join(el.itertext()).strip() for el in read("xl/sharedStrings.xml")]
    rows = sheet.findall("{*}sheetData/{*}row")
    size = f"A1:I{len(rows)}"
    if (len(rows) < 2 or sheet.find("{*}dimension").get("ref") != size or table.get("ref") != size
            or [e.get("name") for e in table.findall("{*}tableColumns/{*}tableColumn")] != HEADINGS):
        raise ValueError("Changed project range or columns")

    def values_for(row, i):
        for col, cell in zip("ABCDEFGHI", row.findall("{*}c"), strict=True):
            raw = cell.findtext("{*}v")
            if cell.get("r") != f"{col}{i}" or not raw or cell.find("{*}f") is not None:
                raise ValueError("Missing or unexpected project cell")
            if i == 1 or col < "H":
                if cell.get("t") != "s" or not raw.isdigit():
                    raise ValueError("Missing project label")
                if not strings[int(raw)] or "\ufffd" in strings[int(raw)]:
                    raise ValueError("Missing project label")
                yield strings[int(raw)]
            elif cell.get("t", "n") == "n" and re.fullmatch(r"\d+(?:\.\d{1,2})?", raw):
                yield raw
            else:
                raise ValueError("Changed project figure")

    if rows[0].get("r") != "1" or list(values_for(rows[0], 1)) != HEADINGS:
        raise ValueError("Unexpected headings")
    candidates, skipped = [], []
    for i, row in enumerate(rows[1:], 2):
        if row.get("r") != str(i):
            raise ValueError("Missing row")
        values = []
        try:
            values.extend(values_for(row, i))
            recipient, progress, description, site, project, benefits, fuel, award, tonnes = values
            if progress not in ("Operational", "Under way") or not tonnes.isdigit():
                raise ValueError("Unexpected project data")
            candidates.append(dict(recipient=recipient, recipient_description=description,
                                   progress=progress, site=site, project=project, project_benefits=benefits,
                                   primary_fuel_reduced=fuel, approved_nzd=format(Decimal(award), ".2f"),
                                   estimated_annual_abatement_tonnes=int(tonnes), workbook_row=i))
        except (ValueError, IndexError) as exc:
            label = f"workbook row {i}"
            if values:
                label += f" ({values[0]})"
            skipped.append(f"{label}: {exc}")

    def identity(item):
        return item["recipient"], item["project"], item["site"]

    counts = Counter(map(identity, candidates))
    projects = []
    for item in candidates:
        if counts[identity(item)] > 1:
            skipped.append(f"workbook row {item['workbook_row']} ({item['recipient']}): Duplicate project")
        else:
            projects.append(item)
    if not projects:
        raise ValueError(f"No verifiable projects. Skipped {len(skipped)}: {skipped}")
    return stamp, projects, skipped


def download(url, **kwargs):
    body, _, final = nzfetch.fetch_bytes(url, **kwargs)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != HOST or actual.port not in (None, 443)
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")
            or actual.query):
        raise ValueError("Redirect changed the requested URL or filters")
    return body


def fetch_text(url, **kwargs):
    return download(url, expect_json=False, **kwargs).decode("utf-8")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--recipient", help="part of recipient name")
    parser.add_argument("--site", help="part of project or site location")
    parser.add_argument("--project", help="part of project title or benefits")
    parser.add_argument("--progress", help="exact progress label, e.g. Under way")
    parser.add_argument("--fuel", help="exact primary fuel label")
    parser.add_argument("--json", action="store_true")
    url = PAGE

    def meta():
        return provenance(url, OWNER, licence="EECA all rights reserved")

    try:
        args = parser.parse_args(argv)
        filters = {}
        for key, value in (("recipient", args.recipient), ("site", args.site), ("project", args.project),
                           ("progress", args.progress), ("primary_fuel_reduced", args.fuel)):
            if value is not None:
                if not plain(value.strip()):
                    raise InputError("Supply nonblank filters")
                filters[key] = plain(value.strip())
        request = dict(allowed_hosts={HOST}, timeout=15, max_bytes=750_000)
        url = source(fetch_text(PAGE, **request))
        stamp, projects, skipped = parse(download(url, **request))

        def matches(row, key, term):
            if key in ("primary_fuel_reduced", "progress"):
                return term == plain(row[key])
            if key == "project":
                return term in plain(row["project"]) or term in plain(row["project_benefits"])
            return term in plain(row[key])

        rows = [r for r in projects if all(matches(r, k, v) for k, v in filters.items())]
        if not rows:
            if skipped:
                raise ValueError(f"Cannot confirm matches. Skipped {len(skipped)}: {skipped}")
            raise InputError("No matching project in the GIDI workbook. Check the filters.")
        age = datetime.now(timezone.utc) - datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        warning = " File over 120 days old. Progress may be stale." if age > timedelta(days=120) else ""
        return result_envelope(rows, dict(meta(), total=len(rows), listed=len(projects) + len(skipped),
                                          paging_complete=not skipped, partial=bool(skipped),
                                          skipped_count=len(skipped), skipped=skipped,
                                          latest_data=stamp, page_url=PAGE, note=NOTE+warning))
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              meta(), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError, IndexError, ET.ParseError,
            zipfile.BadZipFile, OverflowError, RuntimeError, EOFError, zlib.error) as exc:
        return error_envelope(6, f"Cannot verify GIDI source data: {exc}", meta())


def main(argv):
    data = lookup(argv)
    info = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], info["source_url"], file=sys.stderr)
    else:
        print(f"EECA GIDI | {info['total']} of {info['listed']} projects | modified {info['latest_data']}")
        print(info["note"])
        if info["partial"]:
            print("Partial, skipped", info["skipped_count"], ", ".join(info["skipped"]))
        for row in data["results"]:
            print("Row", row["workbook_row"], row["recipient"], "|", row["site"], "|", row["project"])
            print("  Recipient", row["recipient_description"])
            print("  Benefits", row["project_benefits"])
            print(" ", row["progress"], row["primary_fuel_reduced"], "NZD " + row["approved_nzd"],
                  str(row["estimated_annual_abatement_tonnes"]) + " estimated tonnes/year", sep=" | ")
        print(info["source_url"], "retrieved", info["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
