#!/usr/bin/env python3
"""Read NSW registration charges, indicative tax bands and inspection fees."""
import argparse
import html
import json
import re
import sys
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "State of New South Wales"
BASE = ("https://www.nsw.gov.au/driving-boating-and-transport/driving-nsw/"
        "vehicle-registration/fees-concessions-and-forms/")
REGO = BASE + "vehicle-registration-fees"
CHECKS = BASE + "vehicle-safety-check-and-inspection-fees"
CREDIT = "© State of New South Wales. For current information go to www.nsw.gov.au."
SLIP = ["Inspection type", "Total fee (inc. GST)"]
TABLES = {
    "cars": (1, ["Tare weight (kg)", "Private use fee", "Business use fee"], 12),
    "motorcycles": (2, ["Registration type", "Vehicle tax amount"], 1),
    "campers": (3, ["Weight range (kg)", "Private use", "With 40% discount"], 14),
    "trailers": (4, ["Tare weight (kg)", "Private use", "Business use"], 14),
    "transfer": (5, ["Transaction type", "Amount"], 2),
    "pink": (0, SLIP, 4),
    "blue": (1, SLIP, 4),
    "viiu": (2, ["VIIU fee type", "Booking fee", "Inspection fee", "Total payable"], 3),
}
INSPECTIONS = {
    "pink": "Vehicle safety check (pink slip)",
    "blue": "Safety and identity check (blue slip)",
    "viiu": "Vehicle Identification and Inspection Unit (VIIU)",
}
class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def read_table(table, columns, count, section):
    rows = [[clean(c) for c in re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", tr, re.S)]
            for tr in re.findall(r"<tr>(.*?)</tr>", table, re.S)]
    if not rows or rows[0] != columns or len(rows) != count + 1 or table.count("<tr") != len(rows):
        raise ValueError("unexpected fee table")
    output = []
    for i, row in enumerate(rows[1:]):
        if not row or not row[0] or len(row) != len(columns):
            raise ValueError("missing fee cell")
        for j, value in enumerate(row[1:], 1):
            if section == "viiu" and j == 2 and i > 0 and value == "N/A":
                continue
            money = r"\$\d{1,3}(?:,\d{3})*"
            if section == "cars" and j == 2 and i >= 8:
                money += r"\+" + money
            if section == "annual":
                money += " annually"
            if not re.fullmatch(money, value):
                raise ValueError("unexpected amount or units")
        output.append(dict(zip(columns, row)))
    if len({r[columns[0]] for r in output}) != count:
        raise ValueError("duplicate fee row")
    return output


def extract(text, pattern):
    match, = re.findall(pattern, text)
    return match


def parse(doc, section, meta):
    if "</html>" not in doc or "\ufffd" in doc or 'rel="next"' in doc:
        raise ValueError("incomplete or changed page")
    text = clean(re.sub("<script.*?</script>", "", doc, flags=re.S))
    today = datetime.now(ZoneInfo("Australia/Sydney")).date()
    stamp = extract(doc, r'<meta property="article:modified_time" content="([^"]+)"')
    age = (today - date.fromisoformat(stamp)).days
    if age < 0:
        raise ValueError("future page date")
    idx, columns, count = TABLES[section]
    tables = re.findall(r"<table\b[^>]*>.*?</table>", doc, re.S)
    inspect = section in INSPECTIONS
    if len(tables) != (3 if inspect else 16) or len(tables) != doc.count("<table"):
        raise ValueError("missing or new table")
    rows = read_table(tables[idx], columns, count, section)
    notes = []
    if inspect:
        if f'title="{INSPECTIONS[section]}"' not in tables[idx]:
            raise ValueError("inspection title changed")
        notes.append(extract(text, r"This page includes maximum fees for the most common inspections effective [^.]+\."))
        effective = datetime.strptime(notes[0].split("effective ")[1][:-1], "%d %B %Y").date()
        if today < effective:
            raise ValueError("future inspection fees")
        meta["effective"] = effective.isoformat()
        if section == "viiu":
            notes.append(extract(text, r"There is no fee for re-inspections [^.]+\."))
    elif section == "transfer":
        if ('title="Transferring registration fees"' not in tables[idx] or "within 14 days" not in tables[idx]
                or "after 14 days" not in tables[idx]):
            raise ValueError("registration transfer terms changed")
        notes.append(extract(text, r"Additional vehicle tax, registration charges [^.]+\."))
    else:
        meta["registration_fee"] = read_table(tables[0], ["Registration fee", "Amount"], 1, "annual")[0]["Amount"]
        notes.extend(["Indicative taxes only. No discounts applied by this lookup.",
                      extract(text, r"The cost of registration typically includes [^.]+\."),
                      extract(text, r"Vehicle tax is calculated .*?5kg being rounded up\."),
                      extract(text, r"From \d+ \w+ \d{4} to \d+ \w+ \d{4}, the NSW government .*?motorcycles\.")])
        if section == "cars":
            notes.append(extract(text, r"Additional vehicle tax applies to business cars [^.]+\."))
            if "3,565kg" not in notes[-1] or "3561 to 3810" not in tables[idx]:
                raise ValueError("check additional tax threshold")
            notes.append("Cars, station wagons and trucks. Surcharge shown from 3561 kg despite wording above.")
        elif section in ("trailers", "campers"):
            notes.append(extract(text, r"Vehicle tax on private caravans .*?not eligible for the reduction\."))
            if "1151 to 1500" not in tables[idx] or "1500 to 2500" not in tables[idx]:
                raise ValueError("check trailer bands")
            notes.append("Both bands include 1500 kg as printed. Do not select one.")
            notes.append("Private caravan and camper trailer table." if section == "campers" else
                         "Trailer and caravan table including motorhomes and campervans.")
    meta.update(latest_data=stamp, date_basis="page modified", currency="AUD", attribution=CREDIT,
                section=INSPECTIONS.get(section, section), notes=notes, total=len(rows), paging_complete=True,
                warning="Page over a year old. Verify before quoting." if age >= 365 else None)
    return result_envelope(rows, meta)


def display(result):
    m = result["meta"]
    print(m["section"], "| AUD | page modified", m["latest_data"], "|", m["total"], "rows")
    if m["warning"]:
        print(m["warning"])
    if "registration_fee" in m:
        print("Separate registration fee", m["registration_fee"])
    for note in m["notes"]:
        print(note)
    for row in result["results"]:
        print(" | ".join(f"{key} {value}" for key, value in row.items()))
    print(CREDIT, "| retrieved", m["retrieved_at"], m["source_url"])


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("section", choices=TABLES)
    parser.add_argument("--json", action="store_true")
    url = CHECKS if any(a in INSPECTIONS for a in argv) else REGO
    meta = provenance(url, OWNER, licence="CC BY 4.0 with exceptions")
    retry = None
    try:
        args = parser.parse_args(argv)
        doc = nzfetch.fetch_text(url, allowed_hosts={"www.nsw.gov.au"}, timeout=12, max_bytes=1_000_000)
        meta = provenance(url, OWNER, licence="CC BY 4.0 with exceptions")
        result = parse(doc, args.section, meta)
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        if isinstance(exc, nzfetch.UnexpectedReply):
            code = 6
        message, retry = f"NSW vehicle fee page request failed: {exc}", exc.retry_after
    except (ValueError, KeyError, TypeError, OverflowError) as exc:
        code, message = 6, f"invalid NSW vehicle fee page: {exc}"
    else:
        if "--json" in argv:
            print(json.dumps(result, ensure_ascii=False))
        else:
            display(result)
        return 0
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, meta, retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
