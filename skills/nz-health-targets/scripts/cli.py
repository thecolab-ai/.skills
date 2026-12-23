#!/usr/bin/env python3
"""Read Health NZ's Q1 2026/27 health target result tables from the accessible fact sheets."""
import argparse
import io
import json
from pathlib import Path
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
import zipfile
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "static.info.content.health.nz"
URL = f"https://{HOST}/docs/publications/health-targets-factsheet-q1-2026-27.docx"
OWNER = "Health New Zealand | Te Whatu Ora"
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
TARGETS = {
    "immunisation": "Improved childhood immunisations",
    "ed": "Shorter stays in ED",
    "cancer": "Faster cancer treatment",
    "fsa": "Shorter waits for FSA",
    "elective": "Shorter wait times for elective treatment",
    "primary": "Faster access to primary care",
}
PERIOD = "Q1 2026/27 (July to September 2026)"
NOTICE = ("Historical snapshots. Timing, methodology and sources can differ across publications. "
          "Current waits and individual access unknown.")
PRIMARY = ("Provisional. Eligible appointments scheduled within seven calendar days of request. "
           "Counts appointments. Multiple visits can involve one patient. Exclusions apply. District follows facility PHO funding "
           "geography. Practice software changes can affect dates and comparisons.")


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def key(label):
    letters = unicodedata.normalize("NFD", label.casefold())
    return "".join(x for x in letters if x.isalnum())


def text(node):
    return " ".join("".join(x.text or "" for x in node.iter(W + "t")).split())


def table(node, heading, count):
    if node.tag != W + "tbl":
        raise ValueError("Missing results table")
    rows = [[text(cell) for cell in row.findall(W + "tc")] for row in node.findall(W + "tr")]
    if len(rows) != count + 1 or rows[0] != [heading, "Result"]:
        raise ValueError(f"Unexpected {heading} table")
    return rows[1:]


def percentage(value):
    if not re.fullmatch(r"(?:100\.0|\d{1,2}\.\d)%", value):
        raise ValueError("Unverified result percentage")
    return value


def document(data):
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        members = [x for x in archive.infolist() if x.filename == "word/document.xml"]
        if len(members) != 1 or members[0].file_size > 2000000 or members[0].flag_bits & 1:
            raise ValueError("Unexpected fact sheet document")
        xml = archive.read(members[0])
    if b"<!DOCTYPE" in xml or b"<!ENTITY" in xml:
        raise ValueError("Unexpected XML declarations")
    return ET.fromstring(xml)


def parse(data):
    body, = document(data).findall(W + "body")
    blocks = [x for x in body if text(x)]
    labels = [text(x) for x in blocks]
    if labels.count("National result") != len(TARGETS):
        raise ValueError("Incomplete health target sections")
    areas = {}
    results = []
    for code, name in TARGETS.items():
        prefix = name + " Q1 2026/27July – September 20262026/27 milestone = "
        i, = [idx for idx, label in enumerate(labels) if label.startswith(prefix)]
        if (labels[i + 1] != "National result" or labels[i + 3] != "Results by region and district"
                or not labels[i + 6].startswith("Caveat: Comparisons")):
            raise ValueError("Unexpected target table context")
        primary = code == "primary"
        if primary and not any("eligible appointments scheduled within seven calendar days" in x for x in labels):
            raise ValueError("Missing primary care caveat")
        national = table(blocks[i + 2], "Quarter", 1 if primary else 3)
        quarter, value = national[0]
        if quarter != "Q1 26/27":
            raise ValueError("Unexpected quarter")
        common = dict(target=code, indicator=name, provisional=primary, caveat=PRIMARY if primary else None)
        results.append(dict(common, level="national", area="New Zealand", result=percentage(value)))
        for offset, level, count in [(4, "Region", 4), (5, "District", 20)]:
            rows = table(blocks[i + offset], level, count)
            names = {key(area) for area, _ in rows}
            if "" in names or len(names) != count or names != areas.setdefault(level, names):
                raise ValueError(f"Missing, duplicate or changed {level} names")
            for area, value in rows:
                results.append(dict(common, level=level.lower(), area=area, result=percentage(value)))
    return results


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--target", choices=TARGETS)
    parser.add_argument("--level", choices=["national", "region", "district"], default="national")
    parser.add_argument("--area", help="exact district name or first part of regional label")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.area is not None and (not key(args.area) or args.level == "national"):
            raise Invalid("Use a named area with --level region or district")
        raw, _, _ = nzfetch.fetch_bytes(URL, allowed_hosts=[HOST], timeout=15, max_bytes=500000)
        rows = parse(raw)
        selected = [r for r in rows if r["level"] == args.level and (not args.target or args.target == r["target"])
                    and (not args.area or (key(r["area"]).startswith(key(args.area)) if args.level == "region"
                                           else key(r["area"]) == key(args.area)))]
        if not selected or (args.area and len({key(r["area"]) for r in selected}) != 1):
            raise Invalid("Unknown or ambiguous area. Omit --area to list names.")
        meta = provenance(URL, OWNER, licence="© Crown CC BY 4.0, filtered and reformatted", latest_data="2026-09")
        meta.update(period=PERIOD, published="2026-12-15", timezone="Pacific/Auckland", unit="percent",
                    listed=len(rows), total=len(selected), returned=len(selected), paging_complete=True, notice=NOTICE)
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(URL, OWNER), retry_after=exc.retry_after)
    except (ValueError, IndexError, ET.ParseError, zipfile.BadZipFile, zlib.error, OSError, RuntimeError, EOFError) as exc:
        return error_envelope(6, f"Could not verify Health NZ fact sheets ({exc})", provenance(URL, OWNER))


def main(argv):
    data = run(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, meta["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, PERIOD, "published", meta["published"], meta["total"], "of", meta["listed"], "results")
        print(NOTICE)
        if any(row["provisional"] for row in data["results"]):
            print("Primary care", PRIMARY)
        for row in data["results"]:
            print(row["level"], row["area"], row["indicator"], row["result"])
        print(meta["licence"], URL, "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
