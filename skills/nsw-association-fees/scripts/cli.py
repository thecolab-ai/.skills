#!/usr/bin/env python3
"""Read NSW Fair Trading's incorporated association fee tables."""
import argparse
from collections import Counter
from datetime import date, datetime
import html
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://www.nsw.gov.au/business-and-economy/incorporated-associations/incorporated-associations-forms-and-fees"
OWNER = "NSW Fair Trading"
LICENCE = "© State of New South Wales. For current information go to www.nsw.gov.au. CC BY 4.0 with exceptions."
PERIOD = "The fees are grouped by purpose and apply to the current financial year."
SECTIONS = {
    "registration": "Registration fees",
    "changes": "Change of details fees",
    "tier1": "Tier 1 incorporated associations",
    "tier2": "Tier 2 incorporated associations",
    "agm": "AGM and special resolution fees",
    "documents": "Document request fees",
    "evidence": "Certificate of evidence fees",
    "other": "Other",
}


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def fee_row(raw, key):
    fields = [clean(s) for s in re.findall(r"<td\b[^>]*>(.*?)</td>", raw, re.S)]
    if (len(fields) != 3 or raw.count("<td") != 3 or raw.count("</td>") != 3
            or not all(fields) or "\ufffd" in "".join(fields)
            or re.search(r"<(?:s|strike|del)\b|rowspan|colspan|line-through", raw, re.I)):
        raise ValueError("Missing or changed cells")
    action, form, fee = fields
    amount = r"\$[1-9]\d*(?:\.\d\d)?"
    if action.startswith("Lodge annual summary"):
        if key not in ("tier1", "tier2") or form != "Form A12-T" + key[-1]:
            raise ValueError("Form and tier disagree")
        standard = "Lodge annual summary of financial affairs and other documents"
        if key == "tier2":
            standard += " by the due date"
        if action != standard:
            window = r"between \d+ days? and \d+ months?" if key == "tier1" else r"\d+ days? to \d+ months?"
            if not re.fullmatch(r"Lodge annual summary and other documents (?:"
                                + window + r"|more than \d+ months?) after the due date", action):
                raise ValueError("Incomplete annual summary deadline")
            amount += " plus late fee of " + amount
    elif action.startswith("Issue an uncertified copy of, or extract from, a document"):
        amount += r", or \$0 if fee was already paid to inspect the document"
    if not re.fullmatch(amount, fee):
        raise ValueError("Unrecognised fee or condition")
    return dict(section=SECTIONS[key], application=action, form=form, fee_aud=fee)


def parse(page, today):
    if ("<h1>Incorporated associations forms and fees</h1>" not in page or "</html>" not in page
            or PERIOD not in clean(page) or re.search(r"""\brel\s*=\s*['"]?next\b""", page, re.I)):
        raise ValueError("Incomplete, changed or paginated fee page")
    stamp, = re.findall(r'property="article:modified_time" content="([^"]+)"', page)
    modified = date.fromisoformat(stamp)
    start = date(today.year - int(today.month < 7), 7, 1)
    if not start <= modified <= today:
        raise ValueError("Page revision outside the current NSW financial year")
    tables = {}
    for match in re.finditer(r"<table\b[^>]*>(.*?)</table>", page, re.S):
        prefix = page[:match.start()].rstrip()
        heading = re.search(r"<h([34])\b[^>]*>((?:(?!</h[34]>).)*)</h\1>$", prefix, re.S)
        if not heading:
            raise ValueError("Missing fee table heading")
        name, table = clean(heading[2]), match[1]
        if name in tables:
            raise ValueError("Repeated table")
        tables[name] = table
    if set(tables) != set(SECTIONS.values()) or len(tables) != page.count("<table"):
        raise ValueError("Changed fee table coverage")
    rows, skipped = [], []
    for key, name in SECTIONS.items():
        table = tables[name]
        headings = [clean(v) for v in re.findall(r"<th\b[^>]*>(.*?)</th>", table, re.S)]
        first = "Type of fee" if key == "other" else "Application type"
        lines = re.findall(r"<tr\b[^>]*>.*?</tr>", table, re.S)
        if (headings != [first, "Application form", "Fee (GST free)"] or len(lines) < 2
                or len(lines) != table.count("<tr") or len(lines) != table.count("</tr>")):
            raise ValueError(f"Changed columns or truncated rows in {name}")
        records = []
        seen = Counter()
        for pos, raw in enumerate(lines[1:], 1):
            try:
                item = fee_row(raw, key)
            except ValueError as exc:
                skipped.append(dict(section=name, row=pos, reason=str(exc)))
                continue
            seen[item["application"].casefold()] += 1
            records.append((pos, item))
        for pos, row in records:
            if seen[row["application"].casefold()] > 1:
                skipped.append(dict(section=name, row=pos, reason="Duplicate application"))
            else:
                rows.append(row)
    return stamp, rows, skipped


def lookup(argv, today=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--section", choices=SECTIONS, help="Omit for all fee tables")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        page = nzfetch.fetch_text(URL, allowed_hosts={"www.nsw.gov.au"}, max_bytes=700_000, timeout=15)
        stamp, rows, skipped = parse(page, today or datetime.now(ZoneInfo("Australia/Sydney")).date())
        selected = [r for r in rows if not args.section or r["section"] == SECTIONS[args.section]]
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data=stamp)
        meta.update(total=len(rows)+len(skipped), returned=len(selected), paging_complete=True,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                    basis="GST free, AUD. " + PERIOD, date_basis="Page modification, NSW local date")
        if not selected:
            return error_envelope(6, "No readable fees for selected section", meta)
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except (ValueError, KeyError) as exc:
        return error_envelope(6, f"Cannot verify NSW fee schedule: {exc}", meta)


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, URL, "modified", m["latest_data"], "retrieved", m["retrieved_at"])
        print(LICENCE, m["basis"])
        print(m["returned"], "of", m["total"], "fees")
        if m["partial"]:
            print("Partial. Skipped", m["skipped"])
        for row in data["results"]:
            print(row["section"], row["application"], row["form"], row["fee_aud"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
