#!/usr/bin/env python3
"""Read the basic ESCT threshold table from the NZ Income Tax Act."""
import argparse
from datetime import datetime
from decimal import Decimal
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ

URL = "https://www.legislation.govt.nz/act/public/2007/97/en/latest/sections/DLM1523192/"
PUBLISHER = "Parliamentary Counsel Office"
LICENCE = "No copyright in New Zealand legislation. Other site content generally Crown copyright CC BY."
NOTICE = ("Income Tax Act 2007 Schedule 1 Part D clause 1, table 1 for section RD 67(a). "
          "Bands use the ESCT rate threshold amount in NZD. This lookup does not determine "
          "that amount, applicability or an individual rate.")
MONEY = r"\$(?:0|[1-9]\d{0,2}(?:,\d{3})*)"


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def cell_text(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def require(test, message):
    if not test:
        raise ValueError(message)


def parse(page, today):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    require(page.count("</html>") == 1 and "<!--" not in page
            and not re.search(r"""\brel\s*=\s*(?:["'][^"'<>]*\b)?next\b""", page, re.I),
            "Incomplete or paginated legislation")
    intro, schedule = page.split('<div class="schedule" id="DLM1523192">')
    stamp, = set(re.findall(r"Act In force Latest version as at (\d\d? [A-Za-z]+ \d{4}) "
                            r"\| 2007 No 97", cell_text(intro)))
    version = datetime.strptime(stamp, "%d %B %Y").date()
    require("Income Tax Act 2007" in intro and cell_text(schedule[:400]).startswith("Schedule 1 Basic tax rates:"),
            "Check Act and schedule")
    before, clause = schedule.split('<div class="prov" id="DLM1523216">')
    require(cell_text(before[-300:]).endswith("Part D Basic rates for withholding Basic rates for ESCT"),
            "Check Part D")
    clause = clause.split('<div class="prov" id=', 1)[0]
    wording, history = clause.split('<div class="history">', 1)
    replaced, = re.findall(r"Schedule 1 part D table 1 : replaced , on (\d+ [A-Za-z]+ \d{4})", cell_text(history))
    changed = datetime.strptime(replaced, "%d %B %Y").date()
    require(changed <= version <= today, "Check legislation dates")
    lines = [cell_text(p).replace(" ,", ",") for p in re.findall(r'<p class="text">(.*?)</p>', wording, re.S)]
    require(len(lines) == 3 and lines[1] == "How to use this table:" and "section RD 67(a)" in lines[0]
            and "each dollar of an employers superannuation contribution" in plain(lines[0])
            and "last dollar of the amount of the ESCT rate threshold amount" in lines[2], "Check rate basis")
    header, body = wording.split("</thead>")
    table_body, instructions = body.split("</table>", 1)
    unsafe = r"<(?:del|s|strike|template)\b|<[^>]*\shidden\b|line-through|display\s*:\s*none"
    require(not re.search(unsafe, header + table_body.split("<tr", 1)[0] + instructions, re.I),
            "Hidden ESCT table, heading or instructions")
    require(cell_text(header).endswith("Table 1 Row ESCT rate threshold amount Tax rate"), "Check table heading")
    ids = re.findall(r'<th id="([^"]+)"', header)
    require(len(ids) == len(set(ids)) == 3, "Changed column identifiers")
    table, = re.findall(r"<tbody>(.*?)</tbody>", table_body, re.S)
    records = re.findall(r"<tr\b[^>]*>.*?</tr>", table, re.S)
    require(records and len(records) == table.count("<tr") == table.count("</tr>"), "Incomplete ESCT rows")
    rows, skipped = [], []
    previous = -1
    bad_numbers = 0
    for i, record in enumerate(records, 1):
        cells = re.findall(r'<td headers="([^"]+)"[^>]*>(.*?)</td>', record, re.S)
        if ([key for key, _ in cells] != ids or record.count("<td") != 3 or record.count("</td>") != 3
                or re.search(unsafe, record, re.I)):
            skipped.append(f"Table 1 row {i} (check cells)")
            previous = None
            continue
        number, label, rate = [cell_text(v) for _, v in cells]
        if number != str(i):
            bad_numbers += 1
            require(bad_numbers == 1, "Changed table row order")
        band = re.fullmatch(rf"({MONEY})(?: *[-\u2010-\u2015\u2212] *({MONEY})| upwards)", label)
        if not band:
            skipped.append(f"Table 1 row {i} (check threshold)")
            previous = None
            continue
        lower = int(band[1][1:].replace(",", ""))
        upper = int(band[2][1:].replace(",", "")) if band[2] else None
        require((previous is None or lower == previous + 1) and (upper is None) == (i == len(records))
                and (upper is None or upper >= lower), "Non-contiguous or truncated threshold bands")
        previous = upper
        # A missing entire band can look like just one damaged row number.
        # Verify the readable boundaries before deciding to skip this row.
        if number != str(i):
            skipped.append(f"Table 1 row {i} (check row number)")
            continue
        if not re.fullmatch(r"0\.\d{3}", rate):
            skipped.append(f"Table 1 row {i} ({label}, check rate)")
            continue
        rows.append(dict(row=i, threshold_nzd=label, rate_per_dollar=rate,
                         rate_percent=format(Decimal(rate) * 100, ".1f")))
    require(rows, "No readable bands")
    return version.isoformat(), changed.isoformat(), [lines[0], lines[2]], rows, skipped


def lookup(argv, today=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--json", action="store_true")
    try:
        parser.parse_args(argv)
    except ValueError as exc:
        return error_envelope(2, str(exc), provenance(URL, PUBLISHER))
    try:
        body, _, final_url = nzfetch.fetch_bytes(
            URL, allowed_hosts={"www.legislation.govt.nz"}, timeout=25, max_bytes=7_000_000)
        if final_url != URL:
            raise ValueError("Unexpected source redirect")
        page = body.decode("utf-8")
        if not page.strip():
            raise nzfetch.Blocked("Empty response from NZ Legislation. Try a home connection.")
        version, changed, lines, rows, skipped = parse(page, today or datetime.now(NZ).date())
        meta = provenance(URL, PUBLISHER, licence=LICENCE, latest_data=version)
        meta.update(total=len(rows) + len(skipped), returned=len(rows), paging_complete=True, notice=NOTICE,
                    timezone="Pacific/Auckland", table_replaced=changed, basis=lines, clause_url=URL + "#DLM1523216",
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)
        return result_envelope(rows, meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              provenance(URL, PUBLISHER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify ESCT schedule. {exc}", provenance(URL, PUBLISHER))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        m = data["meta"]
        print(PUBLISHER, "version", m["latest_data"], "table replaced", m["table_replaced"], "(NZ)")
        print(NOTICE, *m["basis"], sep="\n")
        print(m["returned"], "of", m["total"], "bands")
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        for r in data["results"]:
            print(r["row"], r["threshold_nzd"], r["rate_per_dollar"], r["rate_percent"] + "%", sep=" | ")
        print(m["clause_url"], "retrieved", m["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
