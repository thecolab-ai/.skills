#!/usr/bin/env python3
"""Read Invercargill City Council's CBD parking tables."""
import argparse
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

URL = "https://www.icc.govt.nz/services/parking/parking-in-the-city"
OWNER = "Invercargill City Council"
NOTICE = ("Undated council page. Current charges and space availability unverified. "
          "Payment rules and zone fees are separate tables. Private rates unknown.")


class InvalidInput(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def text(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragment)).split())


def table_rows(source, header, minimum):
    """Expand only the final charge column, which can span several zones."""
    rows = re.findall(r"<tr>(.*?)</tr>", source, re.S)
    if (len(rows) <= minimum or len(rows) != source.count("<tr")
            or [text(c) for c in re.findall(r"<th>(.*?)</th>", rows[0], re.S)] != header):
        raise ValueError(f"Missing rows or changed {header[0]} table")
    output = []
    remaining = 0
    for row in rows[1:]:
        cells = re.findall(r'<td(?: rowspan="(\d+)")?>(.*?)</td>', row, re.S)
        if len(cells) != row.count("<td") or len(cells) != len(header) - int(remaining > 0):
            raise ValueError("Malformed parking row")
        values = [text(c) for _, c in cells]
        if not all(values) or any(span for span, _ in cells[:-1]):
            raise ValueError("Missing or merged parking information")
        span = cells[-1][0]
        if span:
            if remaining or header[-1] != "Charge" or int(span) < 1:
                raise ValueError("Unexpected merged cell")
            remaining = int(span) - 1
        elif remaining:
            values.append(output[-1][-1])
            remaining -= 1
        output.append(values)
    if remaining or len({r[0] for r in output}) != len(output):
        raise ValueError("Incomplete or duplicate parking rows")
    return output


def parse(page):
    if (page.count("</html>") != 1 or "\ufffd" in page or page.count("<table") != 4
            or re.search(r"""rel\s*=\s*['"]next['"]""", page, re.I)):
        raise ValueError("Incomplete or paginated parking page")
    first, repeat, lots, charges = re.findall(r"<table>(.*?)</table>", page, re.S)
    hours = table_rows(first, ["Day", "Time"], 4)
    if hours != table_rows(repeat, ["Day", "Time"], 4) or [a for a, _ in hours] != [
            "Monday to Friday", "Saturday", "Sundays", "Public holidays"]:
        raise ValueError("Conflicting or changed paid hours")
    sections = page.split("</table>")
    if "Zone 1" not in text(sections[1]):
        raise ValueError("Missing street zone")
    fees, conditions = re.findall(r"<ul>(.*?)</ul>", sections[2], re.S)
    bands = [text(c) for c in re.findall(r"<li>(.*?)</li>", fees, re.S)]
    notes = [text(c) for c in re.findall(r"<li>(.*?)</li>", conditions, re.S)]
    prefixes = ("First 30 minutes", "Second 30 minutes", "Second hour", "Additional hours")
    if (len(bands) != 4 or any(not b.startswith(p) or not re.search(r"\$\d+\.\d\d/hour$", b)
                               for b, p in zip(bands, prefixes))
            or len(notes) < 2 or "must register" not in text(conditions)
            or "minimum charge" not in text(conditions)):
        raise ValueError("Incomplete Zone 1 charges or conditions")
    payment = table_rows(lots, ["Car park", "Lot/Building", "Payment"], 8)
    rates = table_rows(charges, ["Address", "Zone", "Charge"], 5)
    height, = re.findall(r"<p>(\*Height restrictions.*?)</p>", sections[3], re.S)
    scope, = re.findall(r"<p>(Please note these are the charges.*?)</p>", sections[4], re.S)
    if ("independently operated" not in scope or len({r[1] for r in rates}) != len(rates)
            or any(not re.fullmatch(r"Zone [A-Z]", zone) or not re.search(r"\$\d+\.\d\d per hour", fee)
                   or "Minimum charge" not in fee for _, zone, fee in rates)):
        raise ValueError("Incomplete off-street charges")
    return {
        "street": [
            {"section": "Zone 1 paid hours", "columns": ["Day", "Time"], "rows": hours},
            {"section": "Zone 1 charges", "columns": ["Rate"], "rows": [[b] for b in bands], "notes": notes},
        ],
        "lots": [
            {"section": "Inner city payment", "columns": ["Car park", "Lot/Building", "Payment"],
             "rows": payment, "notes": [text(height)]},
            {"section": "Council lot charges", "columns": ["Address", "Zone", "Charge"],
             "rows": rates, "notes": [text(scope)]},
        ],
    }


def lookup(topic):
    page = nzfetch.fetch_text(URL, allowed_hosts={"www.icc.govt.nz"}, timeout=12)
    tables = parse(page)[topic]
    meta = provenance(URL, OWNER, licence="Council copyright")
    meta.update(timezone="Pacific/Auckland", currency="NZD", partial=True, warning=NOTICE,
                paging_complete=True, topic=topic, table_count=len(tables),
                row_count=sum(len(t["rows"]) for t in tables))
    return result_envelope(tables, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("topic", choices=["street", "lots"])
    parser.add_argument("--json", action="store_true")
    try:
        data = lookup(parser.parse_args(argv).topic)
    except (nzfetch.FetchError, ValueError) as exc:
        message, code = f"Parking information unknown. {exc}", 6
        if isinstance(exc, InvalidInput):
            code = 2
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) or exc.status == 405 else 5
            message = f"network error: {exc}. Parking information unknown."
            if code == 4 and not exc.limited:
                message += " The council may refuse cloud servers. Try a home connection."
        data = error_envelope(code, message, provenance(URL, OWNER), retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(URL, data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{OWNER} | {URL} | retrieved {meta['retrieved_at']}")
        print(f"{meta['row_count']} rows | NZD | Pacific/Auckland | {NOTICE}")
        for table in data["results"]:
            print("\n" + table["section"])
            for row in [table["columns"], *table["rows"]]:
                print(" | ".join(row))
            for note in table.get("notes", []):
                print(note)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
