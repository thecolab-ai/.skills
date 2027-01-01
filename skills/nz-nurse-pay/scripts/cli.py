#!/usr/bin/env python3
"""Read Health NZ registered and enrolled nurse salary steps from NZNO's agreement."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import re
import sys
import zlib

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ

OWNER = "New Zealand Nurses Organisation"
HOST = "https://www.nzno.org.nz"
INDEX = HOST + "/groups/te_whatu_ora"
PDF = (HOST + "/Portals/0/Files/Documents/Support/CA/Health%20NZ%20%E2%80%93%20Te%20Whatu%20Ora%20and%20"
       "Toputanga%20Tapuhi%20Kaitiaki%20O%20Aoteraroa%20NZNO%20Nursing%20and%20Midwifery%20CA%201%20"
       "March%202026%20%E2%80%93%2031%20October%202027%20WEB%20V2.pdf")
CREDIT = "Copyright NZNO. No open licence identified."
NOTICE = ("Annual NZD salaries by NZ effective date. Includes prior and scheduled rates. "
          "Excludes allowances and individual placement.")
DATES = ("1-Apr-24", "2-Mar-26", "2-Mar-27")
# Clause, heading tag, date tags, first step tag, column and row positions in PDF points.
TABLES = {
    "registered": ("8.0.1 Registered Nurses", 1, (4, 5, 6), 8,
                   ("78.984", "213.67", "277.54", "343.8"),
                   ("653.47", "636.67", "620.11", "603.55", "586.99", "570.41", "553.85", "537.29")),
    "enrolled": ("8.0.2 Enrolled, Obstetric, Karitane and Assistant Nurses", 46, (52, 55, 58), 60,
                 ("72.744", "214.39", "278.26", "341.88"),
                 ("409.08", "395.88", "382.92", "369.72", "356.52", "343.56")),
}


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def agreement(index):
    links = set(re.findall(r'href="([^"]+)"[^>]*>[^<]*Collective Agreement\b', index, re.I))
    if "</html>" not in index or links != {PDF.removeprefix(HOST)}:
        raise ValueError("Check NZNO's agreement link and version")


def content(pdf):
    # This edition uses one FlateDecode stream for the whole of page 14.
    if not pdf.startswith(b"%PDF-1.5") or not pdf.rstrip().endswith(b"%%EOF"):
        raise ValueError("Missing or incomplete PDF")
    header, = re.finditer(rb"\b1270 0 obj\s*<<\s*/Filter /FlateDecode\s*/Length (\d+)\s*>>\s*stream\r?\n", pdf)
    end = header.end() + int(header[1])
    if not pdf[end:].lstrip().startswith(b"endstream"):
        raise ValueError("Truncated page stream")
    decoder = zlib.decompressobj()
    raw = decoder.decompress(pdf[header.end():end], 250000)
    if not decoder.eof or decoder.unused_data:
        raise ValueError("Unexpected compressed stream")
    page = raw.decode("latin1")
    if "[(14)] TJ" not in page:
        raise ValueError("Unexpected page number")
    return page


def cell(tagged, tag, xy=None):
    block, = tagged[tag]
    if xy:
        positions = set(re.findall(r"([\d.]+) ([\d.]+) [\d.]+ [\d.]+ re\s+W\* n", block))
        if positions != {xy}:
            raise ValueError("Unexpected cell position")
    if "<" in block:
        raise ValueError("Unknown glyph")
    text = "".join(re.findall(r"\(((?:\\.|[^()\\\n])*)\)", block)).strip()
    return text.replace(r"\(", "(").replace(r"\)", ")")


def fields(page, scale):
    tagged = {}
    for tag, block in re.findall(r"/P <</MCID (\d+)>> BDC(.*?)EMC", page, re.S):
        tagged.setdefault(int(tag), []).append(block)
    title, heading, headers, start, xs, ys = TABLES[scale]
    if cell(tagged, 0) != "8.0 Salaries" or cell(tagged, heading) != title:
        raise ValueError("Changed salary clause")
    dates = []
    for tag, x, expected in zip(headers, xs[1:], DATES):
        label = cell(tagged, tag, (x, ys[0]))
        if label != expected:
            raise ValueError("Changed effective date")
        dates.append(datetime.strptime(label, "%d-%b-%y").date().isoformat())
    rows, skipped = [], []
    for i, y in enumerate(ys[1:]):
        step = len(ys) - 1 - i
        try:
            label, *amounts = [cell(tagged, start + 5*i + j, (x, y)) for j, x in enumerate(xs)]
            graduate = scale == "registered" and step == 1
            if label != f"Step {step}" + (" (New Graduate)" if graduate else ""):
                raise ValueError("Unexpected step label")
            rates = []
            for j, (date, amount) in enumerate(zip(dates, amounts)):
                marked = scale == "enrolled" and step == 5 and j == 1
                match = re.fullmatch(r"\$([1-9]\d{1,2},\d{3})(\*?)", amount)
                if not match or bool(match[2]) != marked:
                    raise ValueError("Unexpected rate or marker")
                rate = dict(effective_from=date, amount=int(match[1].replace(",", "")))
                if marked:
                    note = cell(tagged, 86)
                    if not note.startswith("*Printed rate") or not note.endswith("adjustment."):
                        raise ValueError("Missing footnote")
                    rate["footnote"] = note
                rates.append(rate)
        except (KeyError, ValueError):
            skipped.append(f"Step {step}")
            continue
        rows.append(dict(step=step, label=label, annual_nzd=rates))
    return rows, skipped


def lookup(argv, today=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("scale", choices=TABLES)
    parser.add_argument("--step")
    parser.add_argument("--json", action="store_true")
    meta = provenance(PDF + "#page=14", OWNER, licence=CREDIT)
    try:
        args = parser.parse_args(argv)
        title, *_, ys = TABLES[args.scale]
        if args.step is not None and args.step not in map(str, range(1, len(ys))):
            raise Invalid(f"Choose a step from 1 to {len(ys)-1} for {args.scale}")
        day = today or datetime.now(NZ).date().isoformat()
        if not "2026-03-01" <= day <= "2027-10-31":
            raise ValueError("Outside this agreement's term. Check for a newer agreement.")
        hosts = {"www.nzno.org.nz"}
        agreement(nzfetch.fetch_text(INDEX, allowed_hosts=hosts, timeout=16, max_bytes=1500000))
        pdf, _, url = nzfetch.fetch_bytes(PDF, allowed_hosts=hosts, timeout=20, max_bytes=3500000)
        if url.split("?")[0] != PDF:
            raise ValueError("Unexpected agreement URL")
        rows, skipped = fields(content(pdf), args.scale)
        results = [r for r in rows if args.step is None or str(r["step"]) == args.step]
        meta = provenance(PDF + "#page=14", OWNER, licence=CREDIT, latest_data="2026-03-01")
        meta.update(agreement_index=INDEX, agreement_start="2026-03-01", agreement_expiry="2027-10-31",
                    clause=title, timezone="Pacific/Auckland", notice=NOTICE, total=len(ys)-1,
                    returned=len(results), partial=bool(skipped), skipped_count=len(skipped),
                    skipped=skipped, paging_complete=True)
        if not results:
            return error_envelope(6, "Requested salary unavailable in " + title, meta)
        return result_envelope(results, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, zlib.error) as exc:
        return error_envelope(6, f"Cannot verify NZNO agreement: {exc}", meta)


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], m.get("skipped", []), file=sys.stderr)
    else:
        print(m["licence"], m["source_url"], "retrieved", m["retrieved_at"])
        print(m["clause"], m["agreement_start"], "to", m["agreement_expiry"])
        print(m["returned"], "of", m["total"], "steps.", NOTICE)
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        for r in data["results"]:
            print(r["label"])
            for rate in r["annual_nzd"]:
                print(rate["effective_from"], f"NZD {rate['amount']:,}", rate.get("footnote", ""))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
