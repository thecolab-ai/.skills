#!/usr/bin/env python3
"""Read the PIE prescribed investor rates from the NZ Income Tax Act."""
import argparse
from datetime import datetime
from decimal import Decimal
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ

URL = "https://www.legislation.govt.nz/act/public/2007/97/en/latest/sections/DLM2918738/"
PUBLISHER = "Parliamentary Counsel Office"
LICENCE = "No copyright in New Zealand legislation. Other site content generally Crown copyright CC BY."
NOTICE = ("Income Tax Act 2007 Schedule 6. Table 1 covers multi-rate PIEs. Table 1B applies "
          "to income attributed to notified foreign investors in foreign investment variable-rate PIEs. "
          "Amounts in NZD. No individual rate determination.")
CLAUSES = {"1": "DLM2885947", "1B": "DLM4063609"}
HEADINGS = {"1": "1 PIE investments", "1B": "1B Foreign investment variable-rate PIEs and notified foreign investors"}
# These rows are referenced by other conditions, so a missing row changes the meaning.
REFERENCES = {"1": "1 2 3 4 5 6 7 7B 8 9 10".split(), "1B": "1 2 3 4 5 6 7 8 9".split()}
# A truncated condition can still end in a full stop while losing its exclusion.
EXCLUSIONS = {
    ("1", "1"): "other than a person described in row 4 or 6",
    ("1", "2"): "other than a person described in row 7B or 9",
    ("1B", "2"): "other than an amount referred to in rows 1, 3 to 7, and 9",
    ("1B", "7"): "other than a dividend in relation to which a supplementary dividend is paid",
    ("1B", "9"): "other than an amount of interest referred to in row 6",
}


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def plain(fragment):
    text = " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())
    return re.sub(r" +([.,;])", r"\1", text)


def require(test, message):
    if not test:
        raise ValueError(message)


def condition_ok(table, number, condition):
    exclusion = EXCLUSIONS.get((table, number))
    if exclusion and exclusion not in condition:
        return False
    if table == "1B":
        return len(condition.split()) >= 3 and condition.endswith(".")
    if not condition.startswith("For a "):
        return False
    if number in ("4", "6"):
        exclusion = "and is not a person described in row 6 " if number == "4" else ""
        return bool(re.fullmatch(
            rf"For a natural person who is resident in New Zealand {exclusion}"
            r"and who, in either of the 2 income years before the relevant tax year, derives— "
            r"\(a\) \$\d{1,3}(?:,\d{3})+ or less in taxable income; and "
            r"\(b\) \$\d{1,3}(?:,\d{3})+ or less in the sum of their taxable income and "
            r"attributed PIE income after subtracting any attributable PIE loss\.?$", condition))
    if number in ("3", "5", "7"):
        return ("(a) is resident" in condition and "(b) notifies this rate" in condition
                and "other than a trust with income that is exempt income under section CW 41 or CW 42" in condition
                and (number != "7" or "testamentary trust to which section HC 37 applies" in condition))
    if number == "7B":
        return "see table 1B" in condition
    return condition.endswith(".")


def read_table(schedule, table):
    _, clause = schedule.split(f'<div class="prov" id="{CLAUSES[table]}">')
    wording = clause.split('<div class="prov" id=', 1)[0].split('<div class="history">', 1)[0]
    header, body = wording.split("</thead>")
    middle = "Conditions" if table == "1" else "Amounts"
    require(plain(header).startswith(HEADINGS[table] + " ") and
            plain(header).endswith(f"Table {table} Row {middle} Prescribed rate"), "Check table heading")
    ids = re.findall(r'<th id="([^"]+)"', header)
    require(len(ids) == len(set(ids)) == 3, "Changed column identifiers")
    content, _ = body.split("</table>", 1)
    block, = re.findall(r"<tbody>(.*?)</tbody>", content, re.S)
    records = re.findall(r"<tr\b[^>]*>.*?</tr>", block, re.S)
    require(records and len(records) == block.count("<tr") == block.count("</tr>"), "Incomplete table")
    rows, skipped, seen, unknown = {}, [], set(), []
    for pos, record in enumerate(records, 1):
        cells = re.findall(r'<td headers="([^"]+)"[^>]*>(.*?)</td>', record, re.S)
        number = plain(cells[0][1]) if cells and cells[0][0] == ids[0] else ""
        if not re.fullmatch(r"[1-9]\d*[A-Z]?", number):
            unknown.append(pos)
            continue
        name = f"Table {table} row {number}"
        if number in seen:
            if rows.pop(number, None):
                skipped.append(name + " (duplicate)")
            skipped.append(name + " (duplicate)")
            continue
        seen.add(number)
        if ([key for key, _ in cells] != ids or record.count("<td") != 3 or record.count("</td>") != 3
                or re.search(r"<(?:del|s|strike|template|script|style)\b|<[^>]*\shidden\b|line-through|display\s*:\s*none",
                             record, re.I)):
            skipped.append(name + " (check cells)")
            continue
        condition, rate = [plain(v) for _, v in cells[1:]]
        if "\ufffd" in condition or not condition_ok(table, number, condition):
            skipped.append(name + " (check wording)")
            continue
        variable = table == "1" and number == "7B"
        if variable and rate == "variable":
            percent = None
        elif not variable and re.fullmatch(r"0\.\d{3,4}", rate):
            percent = format(Decimal(rate) * 100, "f").rstrip("0").rstrip(".")
        else:
            skipped.append(name + " (check rate)")
            continue
        rows[number] = dict(table=table, row=number, condition=condition,
                            rate_per_dollar=rate, rate_percent=percent,
                            clause_url=URL + "#" + CLAUSES[table])
    missing = [num for num in REFERENCES[table] if num not in seen]
    for num in missing:
        skipped.append(f"Table {table} row {num} (missing or unreadable)")
    for pos in unknown[len(missing):]:
        skipped.append(f"Table {table} position {pos} (check row number)")
    return list(rows.values()), skipped


def parse(page, today, selected):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    require(page.count("</html>") == 1 and "<!--" not in page
            and not re.search(r"""\brel\s*=\s*(?:["'][^"'<>]*\b)?next\b""", page, re.I),
            "Incomplete or paginated legislation")
    intro, schedule = page.split('<div class="schedule" id="DLM2918738">')
    stamp, = set(re.findall(r"Act In force Latest version as at (\d\d? [A-Za-z]+ \d{4}) "
                            r"\| 2007 No 97", plain(intro)))
    version = datetime.strptime(stamp, "%d %B %Y").date()
    require(version <= today and "Income Tax Act 2007" in intro and
            plain(schedule[:400]).startswith("Schedule 6 Prescribed rates: PIE investments"),
            "Check Act, version and schedule")
    rows, skipped = [], []
    for table in selected:
        good, bad = read_table(schedule, table)
        rows.extend(good)
        skipped.extend(bad)
    require(rows, "No readable rates")
    return version.isoformat(), rows, skipped


def lookup(argv, today=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--table", choices=CLAUSES, help="1 for conditions or 1B for notified foreign investor amounts")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
    except ValueError as exc:
        return error_envelope(2, str(exc), provenance(URL, PUBLISHER))
    try:
        body, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={"www.legislation.govt.nz"}, timeout=25,
                                             max_bytes=7_000_000, expect_json=False)
        require(final == URL, "Redirect changed the latest schedule URL")
        page = body.decode("utf-8", "replace")
        if not page.strip():
            raise nzfetch.Blocked("Empty response from NZ Legislation. Try a home connection.")
        tables = [args.table] if args.table else list(CLAUSES)
        version, rows, skipped = parse(page, today or datetime.now(NZ).date(), tables)
        meta = provenance(URL, PUBLISHER, licence=LICENCE, latest_data=version)
        meta.update(total=len(rows) + len(skipped), returned=len(rows), paging_complete=True, notice=NOTICE,
                    timezone="Pacific/Auckland", tables=tables, partial=bool(skipped),
                    skipped_count=len(skipped), skipped=skipped)
        return result_envelope(rows, meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              provenance(URL, PUBLISHER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify PIE schedule. {exc}", provenance(URL, PUBLISHER))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        m = data["meta"]
        print(PUBLISHER, "version", m["latest_data"], "(NZ)")
        print(NOTICE)
        print(m["returned"], "of", m["total"], "rows")
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        for r in data["results"]:
            rate = r["rate_percent"]
            print("Table", r["table"], "row", r["row"], r["condition"],
                  rate + "%" if rate is not None else "variable")
        print(URL, "retrieved", m["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
