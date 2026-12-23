#!/usr/bin/env python3
"""Read trained primary teachers' annual base salaries from the Ministry's agreement."""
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

OWNER = "Ministry of Education"
INDEX = ("https://www.education.govt.nz/education-professionals/schools-year-0-13/people-and-employment/"
         "primary-teachers-collective-and-individual-employment-agreements")
PDF = ("https://web-assets.education.govt.nz/s3fs-public/2026-08/"
       "Primary%20Teachers%27%20Collective%20Agreement%202026-2028.pdf")
CREDIT = "Crown copyright, Ministry of Education. CC BY-NC 4.0 unless otherwise indicated. Selected and reformatted."
NOTICE = ("Clause 3.2, trained teachers only. Annual NZD base salary, excluding allowances. "
          "NZ effective dates include prior or future rates. No determination of individual placement.")
DATES = ("2 December 2024", "2 April 2026", "28 January 2027")
# Left and bottom edges of the cells in the August 2026 PDF, in points.
COLUMNS = ("114.96", "142.8", "232.32", "327.48", "426.72")
BASELINES = ("684.48", "663.72", "643.08", "622.32", "601.68",
             "580.92", "560.28", "539.52", "518.88", "498.12")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def agreement(index):
    links = set(re.findall(r'href="(https://web-assets\.education\.govt\.nz/[^"?]+\.pdf)(?:\?[^"]*)?"', index))
    collective = {link for link in links if "Collective" in link and "Primary" in link}
    if "</html>" not in index or collective != {PDF}:
        raise ValueError("Check the Ministry's primary agreement link and version")


def content(pdf):
    # This edition uses one FlateDecode stream for the whole of page 18.
    if not pdf.startswith(b"%PDF-1.6") or not pdf.rstrip().endswith(b"%%EOF"):
        raise ValueError("Missing or incomplete PDF")
    header, = re.finditer(rb"\b38 0 obj\s*<</Filter/FlateDecode/Length (\d+)>>stream\r?\n", pdf)
    end = header.end() + int(header[1])
    if not pdf[end:].lstrip().startswith(b"endstream"):
        raise ValueError("Truncated page stream")
    decoder = zlib.decompressobj()
    raw = decoder.decompress(pdf[header.end():end], 250000)
    if not decoder.eof or decoder.unused_data:
        raise ValueError("Unexpected compressed stream")
    page = raw.decode("latin1")
    if not literals(page).startswith("18 3.2 Base Salary Scale  Step "):
        raise ValueError("Check page number or clause")
    return page


def literals(block):
    return "".join(re.findall(r"\(([^()\n]*)\)", block))


def cell(tagged, tag, x, y):
    block, = tagged[tag]
    positions = set(re.findall(r"([\d.]+) ([\d.]+) [\d.]+ [\d.]+ re\s+W n", block))
    if positions != {(x, y)}:
        raise ValueError("Cell outside expected row or column")
    return block


def fields(page):
    tagged = {}
    for tag, block in re.findall(r"/P <</MCID (\d+) >>BDC(.*?)EMC", page, re.S):
        tagged.setdefault(int(tag), []).append(block)
    dates = []
    for i, x in enumerate(COLUMNS[2:]):
        block = cell(tagged, 144 + 2*i, x, "705.12")
        label = bytes.fromhex("".join(re.findall(r"<([0-9A-F]+)>", block))).decode("ascii").strip()
        if label != DATES[i]:
            raise ValueError("Changed effective date")
        dates.append(datetime.strptime(label, "%d %B %Y").date().isoformat())
    rows, skipped = [], []
    for index, y in enumerate(BASELINES):
        step = index + 1
        values = []
        try:
            # Tagged paragraphs provide a second check independent of physical position.
            for x, offset in zip(COLUMNS, (0, 2, 3, 4, 5)):
                block = cell(tagged, 35 + 8*index + offset, x, y)
                if "<" in block.replace("<0BD7>", ""):
                    raise ValueError("Unknown glyph")
                values.append(literals(block).strip())
            number, group, *amounts = values
            if (number != str(step) or (group and not re.fullmatch(r"Q[1-5]\+?[EM](?:, *Q[1-5]\+?[EM])*", group))
                    or not all(re.fullmatch(r"\$[1-9]\d{1,2},\d{3}", v) for v in amounts)):
                raise ValueError("Changed step, group or rate")
        except (KeyError, ValueError):
            skipped.append(f"Step {step}")
            continue
        rates = [dict(effective_from=d, amount=int(a[1:].replace(",", ""))) for d, a in zip(dates, amounts)]
        rows.append(dict(step=step, qualification_groups=group or None, annual_nzd=rates))
    return rows, skipped


def lookup(argv, today=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--step", choices=[str(i) for i in range(1, len(BASELINES)+1)])
    parser.add_argument("--json", action="store_true")
    meta = provenance(PDF + "#page=18", OWNER, licence=CREDIT)
    try:
        args = parser.parse_args(argv)
        day = today or datetime.now(NZ).date().isoformat()
        if not "2026-08-24" <= day <= "2028-10-02":
            raise ValueError("Outside this agreement revision's date range. Check for a newer agreement.")
        agreement(nzfetch.fetch_text(INDEX, allowed_hosts={"www.education.govt.nz"}, timeout=16, max_bytes=1500000))
        pdf, _, url = nzfetch.fetch_bytes(PDF, allowed_hosts={"web-assets.education.govt.nz"},
                                         timeout=20, max_bytes=2000000)
        if url.split("?")[0] != PDF:
            raise ValueError("Unexpected agreement URL")
        rows, skipped = fields(content(pdf))
        results = [r for r in rows if args.step is None or str(r["step"]) == args.step]
        meta = provenance(PDF + "#page=18", OWNER, licence=CREDIT, latest_data="2026-08-24")
        meta.update(agreement_index=INDEX, agreement_start="2026-04-02", agreement_expiry="2028-10-02",
                    timezone="Pacific/Auckland", notice=NOTICE, total=len(BASELINES), returned=len(results),
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped, paging_complete=True)
        if not results:
            return error_envelope(6, "Requested salary unavailable in clause 3.2", meta)
        return result_envelope(results, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, zlib.error) as exc:
        return error_envelope(6, f"Cannot verify Primary Teachers’ Collective Agreement: {exc}", meta)


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], m.get("skipped", []), file=sys.stderr)
    else:
        print(m["licence"], m["source_url"], "retrieved", m["retrieved_at"])
        print("Agreement variation", m["latest_data"], "|", m["returned"], "of", m["total"], "steps.", NOTICE)
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        for r in data["results"]:
            print("Step", r["step"], r["qualification_groups"] or "",
                  *[f"{a['effective_from']} NZD {a['amount']:,}" for a in r["annual_nzd"]], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
