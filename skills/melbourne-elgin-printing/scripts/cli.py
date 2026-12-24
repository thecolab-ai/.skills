#!/usr/bin/env python3
"""Read the published print and copy rates at Elgin Printing, Carlton."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "elginprinting.com.au"
URL = f"https://{HOST}/print-and-copy-prices/"
SECTIONS = {
    "bw": ("B/W COPIES & PRINTS", ["QTY", "A4", "A3"]),
    "colour": ("COLOUR COPIES & PRINTS", ["QTY", "A4", "A3"]),
    "plans": ("LARGE FORMAT PLAN PRINTING", ["SIZE", "B/W", "COLOUR"]),
    "posters": ("HIGH QUALITY LARGE FORMAT POSTER PRINTING", ["COLOUR", "200gsm Gloss/Satin | 170gsm Matt Coated"]),
    "wire": ("WIRE RING BINDING", ["QTY", "Wire Ring Binding / Plastic Spiral Binding"]),
    "perfect": ("PERFECT BINDING", ["QTY", "Perfect Binding"]),
    "laminating": ("LAMINATING", ["QTY", "A4", "A3"]),
    "scanning": ("SCANNING", ["SERVICE", "A4", "A3"]),
    "finishing": ("FINISHING", ["FINISHING TYPE", "COST", "MIN"]),
}
NOTE = ("AUD. c means cents. Keep section conditions, fees and minimums with prices. "
        "GST treatment unknown unless specified. Page revision only. Rate effective date unknown.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(s):
    return " ".join(html.unescape(re.sub("<[^>]+>", " ", s)).split())


def require(ok, message):
    if not ok:
        raise ValueError(message)


def bands(labels):
    previous, warnings = 0, []
    for i, label in enumerate(labels):
        group = re.fullmatch(r"(\d+)(?:\s*-\s*(\d+)|(\+))?", label)
        require(group and bool(group[3]) == (i == len(labels) - 1), "Incomplete quantity bands")
        start, end = int(group[1]), int(group[2] or group[1])
        require(0 < start <= end and start <= previous + 1 and (end > previous or group[3]), "Unexpected quantity interval")
        if start <= previous:
            warnings.append(f"Overlapping source bands {labels[i-1]} and {label}. Applicable rate unclear.")
        previous = end
    return warnings


def section_data(key, title, note, grid):
    heading, columns = SECTIONS[key]
    require(title == heading, "Changed service heading")
    if key in {"bw", "colour", "plans", "posters", "wire"}:
        require("+GST" in note, f"Missing GST note for {key}")
    if key in {"bw", "colour"}:
        require("per side" in note and "output from file" in note, "Missing copy conditions")
    if key == "perfect":
        require("setup cost" in note, "Missing setup fee")
    headers = [clean(s) for s in re.findall(r"<h5\b[^>]*>([^<]*)</h5>", grid)]
    require(headers == columns, f"Unexpected {key} column labels")
    cells = [clean(s) for s in re.findall(r'<div class="[^"]* bde-text">([^<]*)</div>', grid)]
    width = len(headers)
    require(cells and len(cells) == grid.count("<div") and len(cells) % width == 0,
            f"Incomplete {key} price grid")
    rows, labels = [], []
    for i in range(0, len(cells), width):
        label, *prices = cells[i:i + width]
        require(label and label not in labels, f"Missing or repeated {key} row label")
        labels.append(label)
        values = {}
        for name, value in zip(headers[1:], prices):
            if name == "MIN":
                require(not value or re.fullmatch(r"Min \$\d+\.\d\d", value), "Unrecognised minimum")
            else:
                require(re.fullmatch(r"(?:\d+c|\$\d+\.\d\d)", value), f"Missing or changed {key} price")
            values[name] = value or None
        rows.append(dict(label=label, rates=values))
    warnings = bands(labels) if headers[0] == "QTY" else []
    return dict(section=key, service=title, conditions=note or None, row_heading=headers[0],
                rows=rows, warnings=warnings)


def parse(page):
    require(f'rel="canonical" href="{URL}"' in page and "</html>" in page and "\ufffd" not in page,
            "Unexpected or truncated rate sheet")
    empty_page.no_next_page(page)
    stamp, = re.findall(r'property="article:modified_time" content="([^"]+)"', page)
    revision = datetime.fromisoformat(stamp)
    require(revision.tzinfo, "Unknown revision time zone")
    require(revision <= datetime.now(revision.tzinfo), "Future revision date")
    parts = re.findall(r'<h3\b[^>]*>([^<]+)</h3>((?:(?!<h3\b).)*?)<div class="[^"]* bde-grid">'
                       r'(.*?</div>)\s*</div>', page, re.S)
    require(len(parts) == page.count(' bde-grid"') == len(SECTIONS), "Incomplete price sections")
    sections, skipped = [], {}
    for key, (title, note, grid) in zip(SECTIONS, parts):
        try:
            sections.append(section_data(key, clean(title), clean(note), grid))
        except ValueError as exc:
            skipped[key] = str(exc)
    return stamp, sections, skipped


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--section", choices=SECTIONS)
    parser.add_argument("--json", action="store_true")
    retry = None

    def metadata():
        return provenance(URL, "Elgin Printing Melbourne", licence="© Elgin Printing Melbourne. All rights reserved.")

    try:
        args = parser.parse_args(argv)
        page = nzfetch.fetch_text(URL, allowed_hosts={HOST}, timeout=12, max_bytes=500_000, same_page=True)
        stamp, sections, skipped = parse(page)
        if args.section in skipped:
            raise ValueError(f"{args.section}: {skipped[args.section]}")
        require(sections, "No readable price sections")
        selected = [s for s in sections if not args.section or args.section == s["section"]]
        doc = result_envelope(selected, dict(metadata(), latest_data=stamp, currency="AUD", note=NOTE,
                                             partial=bool(skipped), skipped_sections=skipped, skipped_count=len(skipped),
                                             total=len(SECTIONS), returned=len(selected), paging_finished=True,
                                             returned_rows=sum(len(s["rows"]) for s in selected)))
        code = 0
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code, message = (4 if isinstance(exc, nzfetch.Blocked) else 5), f"network error: {exc}"
        retry = exc.retry_after
    except ValueError as exc:
        code, message = 6, f"Cannot verify Elgin price sheet: {exc}"
    if code:
        doc = error_envelope(code, message, metadata(), retry_after=retry)
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif code:
        print(f"Error: {message} ({URL})", file=sys.stderr)
    else:
        print(URL, doc["meta"]["retrieved_at"], "Page modified", stamp)
        print(f"{len(selected)} of {len(SECTIONS)} sections on one page.", NOTE)
        if skipped:
            print(f"Partial. Skipped {len(skipped)} sections", ", ".join(skipped))
        for s in selected:
            print(s["service"], s["conditions"] or "")
            for warning in s["warnings"]:
                print(warning)
            for row in s["rows"]:
                print(s["row_heading"], row["label"], "|", " | ".join(
                    f"{k} {v or 'not stated'}" for k, v in row["rates"].items()))
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
