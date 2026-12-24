#!/usr/bin/env python3
"""Read Charlotte Pass lift tabs and the run table under each tab."""
import unicodedata
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch

OWNER = "Charlotte Pass Snow Resort"
HOST = "charlottepass.com.au"
URL = "https://" + HOST + "/on-mountain/"
LICENCE = "Copyright Charlotte Pass. No open licence found."
ZONE = "Australia/Sydney"
NOTE = ("Current operations unknown. Date applies to the mountain update only. Lift tabs and run tables "
        "are undated. Hours are subject to conditions. A listed run may require hiking.")
HEADERS = ["Rating", "Groomed", "Run Condition", "Run Status"]
CELL = (r'<div [^>]*dvmd_tm_col_(\d+) dvmd_tm_row_(\d+) ([^>]*)>\s*'
        r'<(?:div|h6) class="dvmd_tm_cdata">(.*?)</(?:div|h6)>')


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def require(ok):
    if not ok:
        raise ValueError("Incomplete or changed mountain report")


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def one(pattern, body):
    result, = re.findall(pattern, body, re.S)
    return result


def runs(block):
    require(block.count('role="table"') == 1)
    parts = block.split("<div class='dvmd_tm_tblock dvmd_tm_rblock'>")[1:]
    require(parts and len(parts) * 9 == block.count('class="dvmd_tm_cdata"'))
    rows = []
    for index, part in enumerate(parts, 1):
        cells = re.findall(CELL, part, re.S)
        expected = [(0, index)]
        for col in range(1, 5):
            expected.extend([(col, 0), (col, index)])
        require([(int(c), int(r)) for c, r, _, _ in cells] == expected)
        for end in (cells[0], cells[-1]):
            require(("dvmd_tm_row_last" in end[2]) == (index == len(parts)))
        values = [text(cell[-1]) for cell in cells]
        require(values[1::2] == HEADERS)
        fields = values[::2]
        if not any(fields) and index == len(parts):
            continue  # Empty spacer after the last named run on some lifts.
        require(all(fields))
        rows.append(dict(zip(("name", "rating", "groomed_label", "condition", "run_status"), fields)))
    require(rows and len({r["name"] for r in rows}) == len(rows))
    return rows


def parse(doc, today):
    require("</html>" in doc and "\ufffd" not in doc)
    empty_page.no_next_page(doc)
    updated = datetime.strptime(one(r"Last updated: ([^<]+)<", doc), "%d %B %Y").date()
    require(updated <= today)
    count = int(one(r"LIFTS OPEN</strong></p>\s*<p>([0-9]+)</p>", doc))
    groomed = text(one(r"GROOMED RUNS</strong></p>\s*<p>(.*?)</p>", doc))
    times = one(r"Lift opening times \(subject to conditions\).*?</p>(.*?)</div>", doc)
    hours = {}
    for value in re.findall(r"<p>(.*?)</p>", times, re.S):
        name, timing = text(value).split(": ", 1)
        require(name not in hours and timing)
        hours[name] = timing
    menu = one(r'<ul class="et_pb_tabs_controls clearfix">(.*?)</ul>', doc)
    tabs = re.findall(r'<li class="et_pb_tab_(\d+)[^"]*"><a href="#">([^<]+)</a></li>', menu)
    blocks = re.split(r'<div class="et_pb_tab et_pb_tab_(\d+) [^"]*">', doc)[1:]
    require(len(tabs) == menu.count("<li") == len(hours) == doc.count('class="et_pb_tab_content"'))
    require(groomed and 0 <= count <= len(tabs) and len(blocks) == 2 * len(tabs))
    lifts = []
    for tab, label in tabs:
        name = text(label)
        require(tab == str(len(lifts)) and blocks[0] == tab and name in hours)
        block = blocks[1]
        blocks = blocks[2:]
        extra, heading = one(r'<div class="et_pb_tab_content">(.*?)<h4>Lift Status:(.*?)</h4>', block)
        require(text(heading) and block.count("Lift Status:") == 1)
        lifts.append(dict(lift=name, conditional_hours=hours.pop(name), lift_status_label=text(heading),
                          additional_label=text(extra) or None, runs=runs(block)))
    require(lifts and not hours)
    warnings = []
    if updated != today:
        warnings.append("Mountain update predates today. Treat as historical.")
    for lift in lifts:
        if lift["additional_label"]:
            warnings.append(f"{lift['lift']} has additional, possibly conflicting text. Status unknown.")
    if sum(lift["lift_status_label"].upper() == "OPEN" for lift in lifts) != count:
        warnings.append("Published open count and OPEN headings differ. Status unknown.")
    return updated.isoformat(), count, groomed, warnings, lifts


def lookup(argv, today=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--lift", help="part of a lift name")
    parser.add_argument("--run", help="part of a run name")
    parser.add_argument("--json", action="store_true")
    retry = None
    meta = provenance(URL, OWNER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        if any(t is not None and not plain(t) for t in (args.lift, args.run)):
            raise Invalid("Supply nonblank names")
        lift, run = (plain(t) for t in (args.lift, args.run))
        doc = nzfetch.fetch_text(URL, allowed_hosts={HOST}, timeout=15, max_bytes=1500000, same_page=True)
        today = today or datetime.now(ZoneInfo(ZONE)).date()
        stamp, count, groomed, warnings, rows = parse(doc, today)
        matches = []
        for row in rows:
            filtered = [r for r in row["runs"] if run in plain(r["name"])]
            if filtered and lift in plain(row["lift"]):
                matches.append(dict(row, runs=filtered))
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data=stamp)
        meta.update(total_lifts=len(rows), returned_lifts=len(matches), total_run_rows=sum(len(r["runs"]) for r in rows),
                    returned_run_rows=sum(len(r["runs"]) for r in matches), paging_finished=True,
                    reported_lifts_open=count, groomed_runs_label=groomed, current_operations=None,
                    timezone=ZONE, warnings=warnings, note=NOTE)
        if not matches:
            raise Invalid("No matching lift and run in the published tables")
        return result_envelope(matches, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = str(exc), exc.retry_after
    except (ValueError, KeyError, TypeError, OSError, OverflowError) as exc:
        code, message = 6, f"Could not verify Charlotte Pass report ({exc})"
    return error_envelope(code, message, meta, retry_after=retry)


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(URL, data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, URL, "mountain update", m["latest_data"], ZONE, "retrieved", m["retrieved_at"])
        print(NOTE, *m["warnings"])
        print(f"{m['returned_lifts']}/{m['total_lifts']} lifts, {m['returned_run_rows']}/{m['total_run_rows']} run rows.")
        print("Page labels | Lifts open", m["reported_lifts_open"], "| Groomed runs", m["groomed_runs_label"])
        for row in data["results"]:
            print(row["lift"], "heading", row["lift_status_label"], "additional text", row["additional_label"] or "—",
                  "conditional hours", row["conditional_hours"], sep=" | ")
            for r in row["runs"]:
                print(r["name"], r["rating"], "groomed " + r["groomed_label"], r["condition"], r["run_status"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
