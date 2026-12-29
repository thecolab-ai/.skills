#!/usr/bin/env python3
"""Read the approved Hastings parking fee schedule, optionally by section or infringement code."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
import nztime

HOST = "www.hastingsdc.govt.nz"
URL = f"https://{HOST}/services/parking/fees-and-costs/"
OWNER = "Hastings District Council"
SECTIONS = {"parking": "Parking Fees by Bylaw", "infringements": "Infringement Fees (fixed by statute)",
            "towage": "Towage Fees"}
CODE = r"[A-Z][0-9]{3}"
DASH = r"[-\u2010-\u2015\u2212]"


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def normalise_code(value):
    value = html.unescape(value).strip()
    if len(value) >= 2 and value[0] + value[-1] in ('""', "''", "‘’", "“”"):
        value = value[1:-1].strip()
    match = re.fullmatch(rf"([A-Za-z])\s*{DASH}?\s*([0-9]{{3}})", value)
    return match[1].upper() + match[2] if match else ""


def clean(s):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", s)).split())


def schedule(page):
    if "</html>" not in page or re.search(r"""rel\s*=\s*['"]?next\b""", page, re.I):
        raise ValueError("Incomplete or paginated schedule")
    body, = re.findall(r'<div id="_fees_"[^>]*>(.*?)</table>', page, re.S)
    intro, table = body.split("<table")
    dates, gst = [clean(p) for p in re.findall(r"<p>(.*?)</p>", intro, re.S)]
    prefix = "Parking Fees and Charges approved for "
    if not dates.startswith(prefix) or "inclusive of GST" not in gst:
        raise ValueError("Missing approval period or GST basis")
    start, end = [datetime.strptime(s, "%d %B %Y").date()
                  for s in dates[len(prefix):].rstrip(" .").split(" to ")]
    if end <= start:
        raise ValueError("Invalid approval period")
    head, body = table.split("</thead>")
    if [clean(x) for x in re.findall(r"<th\b[^>]*>(.*?)</th>", head, re.S)] != ["Parking Fees", "Fee (incl GST)"]:
        raise ValueError("Unexpected fee columns")
    # The source omits the opening tr on price rows. Never pair cells across closing tags.
    note, *lines, tail = body.split("</tr>")
    if "Stationary Vehicle" not in clean(note) or note.count("<td") != 1 or tail.strip() not in ("", "</tbody>"):
        raise ValueError("Missing scope note or unfinished fee row")
    groups = {}
    for line in lines:
        if "<th" in line:
            if "<td" in line or clean(line) not in SECTIONS.values() or clean(line) in groups:
                raise ValueError("Unexpected fee section")
            current = clean(line)
            groups[current] = []
        elif groups:
            groups[current].append(line)
        else:
            raise ValueError("Unlabelled price section")
    if set(groups) != set(SECTIONS.values()) or not all(groups.values()):
        raise ValueError("Missing fee section")
    return start, end, gst, clean(note), groups


def prices(groups):
    rows, skipped = [], []
    for section, title in SECTIONS.items():
        previous = None
        for index, line in enumerate(groups[title], 1):
            cells = [clean(x) for x in re.findall(r"<td\b[^>]*>(.*?)</td>", line, re.S)]
            label = cells[0] if cells else ""
            prior, previous = previous, None
            try:
                if (line.count("<td") != 2 or len(cells) != 2 or not label or "\ufffd" in line
                        or re.search(r"<(?:del|s|strike)\b|line-through", line, re.I)
                        or not re.fullmatch(r"\$[0-9]+\.[0-9]{2}", cells[1])):
                    raise ValueError("Invalid description or price")
                code = weight = None
                if section == "infringements":
                    code, description = re.split(rf" {DASH} ", label, maxsplit=1)
                    if not re.fullmatch(CODE, code) or not description:
                        raise ValueError("Missing infringement code or description")
                elif section == "towage":
                    if label == "Any other time" and prior:
                        weight = prior
                    else:
                        match = re.fullmatch(r"(Vehicle gross weight (?:not )?exceeding \d+\s*kgs?) "
                                             rf"\d{{4}}\s*{DASH}\s*\d{{4}} hrs .+", label)
                        if not match:
                            raise ValueError("Unknown towage weight or time")
                        weight = previous = match[1]
                rows.append(dict(section=section, code=code, label=label, vehicle_weight=weight,
                                 amount_nzd=cells[1][1:]))
            except ValueError as exc:
                skipped.append(f"{section} row {index} {label or '(unnamed)'}: {exc}")
    return rows, skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--section", choices=SECTIONS)
    group.add_argument("--code", type=normalise_code, help="published infringement code, e.g. P106")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence="© Hastings District Council")
    try:
        args = parser.parse_args(argv)
        if args.code is not None and not re.fullmatch(CODE, args.code):
            raise Invalid("Enter one letter and three digits")
        body, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={HOST}, timeout=15, max_bytes=800_000)
        if final != URL:
            raise ValueError("Parking schedule redirected")
        start, end, gst, note, groups = schedule(body.decode("utf-8", "replace"))
        rows, skipped = prices(groups)
        selected = [r for r in rows if (not args.section or args.section == r["section"])
                    and (not args.code or args.code == r["code"])]
        today = nztime.now().date()
        meta.update(approved_from=start.isoformat(), approved_to=end.isoformat(), latest_data=end.isoformat(),
                    local_date=today.isoformat(), outside_period=not start <= today <= end,
                    timezone="Pacific/Auckland", currency="NZD", gst=gst, scope=note, sections=SECTIONS,
                    total=len(rows) + len(skipped), returned=len(selected), partial=bool(skipped),
                    skipped_count=len(skipped), skipped=skipped, paging_complete=True)
        if not selected:
            if skipped:
                raise ValueError("No verified match in partial schedule")
            raise Invalid("No matching fee in published schedule")
        return result_envelope(selected, meta)
    except (ValueError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), meta, retry_after=getattr(exc, "retry_after", None))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(URL, m["retrieved_at"], data["error"]["message"], file=sys.stderr)
    else:
        print(m["licence"], URL, "retrieved", m["retrieved_at"])
        print("Approved", m["approved_from"], "to", m["approved_to"], m["timezone"])
        if m["outside_period"]:
            print("Outside the approved period. Current charges unknown.")
        print(m["gst"], m["scope"])
        print(m["returned"], "of", m["total"], "published rows on one page")
        for issue in m["skipped"]:
            print("Partial. Skipped", issue)
        for row in data["results"]:
            text = row["label"]
            if row["vehicle_weight"] and text == "Any other time":
                text = row["vehicle_weight"] + " — " + text
            print(SECTIONS[row["section"]], text, "NZD " + row["amount_nzd"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
