#!/usr/bin/env python3
"""Read Services Australia's JobSeeker Payment maximums or fortnightly income cut-offs."""
import argparse
from datetime import date, datetime
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.servicesaustralia.gov.au"
URL = f"https://{HOST}/how-much-jobseeker-payment-you-can-get?context=51411"
OWNER = "Services Australia"
CREDIT = "© Commonwealth of Australia, Services Australia. CC BY 4.0 for covered material"
INCOME_URL = f"https://{HOST}/income-test-for-jobseeker-payment?context=51411"
LIMIT = "Maximum income before your payment reduces to $0"
CREDIT_NOTE = "If you have working credits, we use these first. This may help you keep some payment."
ALLOWANCE = "Your maximum income may be higher if you get the Pharmaceutical Allowance or Rent Assistance."
TAX = "JobSeeker Payment is a taxable Centrelink payment."
UPDATE = "We update rates on 20 March and 20 September each year."
CAPACITY = "Single, assessed as having a partial capacity to work of less than 15 hours a week"
CARER = "Single, principal carer of a dependent child younger than 16"
PARTNER = "You have a partner who doesn’t get a pension"
# Validate labels independently of order. Never detach an income qualifier from its situation.
LABELS = {
    "payment": ["Single, no children", "Single, with a dependent child or children",
                "Single, 55 or older, after 9 continuous months on an income support payment",
                CAPACITY, "Partnered",
                "Single principal carer granted an exemption from mutual obligation requirements for any of the "
                "following: foster caring | non-parent relative caring under a court order | home schooling | "
                "distance education | large family."],
    "single": ["Single, no children.", "Single, 55 or older, on a payment from us for at least 9 months continuously.",
               CAPACITY + ".", CARER + ".", CARER + ", no mutual obligation requirements.",
               "Single, with a dependent child younger than 16, but not the principal carer."],
    "partnered": [PARTNER + ".", PARTNER + " and your income is less than $150.",
                  "You have a partner who gets a pension."],
}
QUALIFIERS = dict(zip(LABELS["partnered"], ["your income", "your partner’s income", "combined income"]))


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def cell_text(cell):
    if any(t.tag not in ("th", "td", "a", "strong", "em", "b", "i", "p", "ul", "li") for t in cell.iter()):
        return ""
    if cell.find("ul") is not None:
        if [t.tag for t in cell] != ["p", "ul"] or any(t.tag != "li" for t in cell[1]):
            return ""
        # Free text before, between or after list items can change eligibility.
        for parent in (cell, cell[1]):
            if (parent.text or "").strip() or any((t.tail or "").strip() for t in parent):
                return ""
        return cell_text(cell[0]) + " " + " | ".join(cell_text(item) for item in cell[1])
    return " ".join("".join(cell.itertext()).split())


def table(fragment, key, heading):
    root = ET.fromstring(fragment)
    if ([e.tag for e in root] != ["thead", "tbody"] or len(root[0]) != 1
            or [e.tag for e in root[0][0]] != ["th", "th"]
            or [cell_text(c) for c in root[0][0]] != ["Your situation", heading]
            or any("rowspan" in t.attrib or "colspan" in t.attrib for t in root.iter())):
        raise ValueError("Unexpected JobSeeker columns")
    labels = [cell_text(row[0]) if len(row) else "" for row in root[1]]
    rows, skipped = [], []
    for i, (row, label) in enumerate(zip(root[1], labels), 1):
        values = cell_text(row[1]).split(" - ") if len(row) == 2 else []
        expected = [QUALIFIERS[label]] if label in QUALIFIERS else []
        if (row.tag != "tr" or [c.tag for c in row] != ["td", "td"]
                or label not in LABELS[key] or labels.count(label) != 1 or values[1:] != expected
                or not re.fullmatch(r"\$(?:[1-9]\d\d|[1-9],\d{3})\.\d{2}", values[0])
                or key != "payment" and "," not in values[0]):
            skipped.append(f"{key} row {i}")
            continue
        rows.append(dict(table=key, situation=label, amount_aud=values[0],
                         income_basis=QUALIFIERS.get(label, "your income") if key != "payment" else None))
    missing = [s for s in LABELS[key] if s not in {r["situation"] for r in rows}]
    return rows, skipped, missing


def parse(page, today, income):
    if "</html>" not in page or re.search(r"""rel=['"]next|load more|\ufffd""", page, re.I):
        raise ValueError("Incomplete or unexpected JobSeeker page")
    stamp, = re.findall(r"Page last updated: (\d{1,2} \w+ \d{4})\.", page)
    modified, = re.findall(r'"dateModified": "([^"]+)"', page)
    updated = datetime.strptime(stamp, "%d %B %Y").date()
    adjustment = max(d for d in (date(today.year-1, 9, 20), date(today.year, 3, 20),
                                 date(today.year, 9, 20)) if d <= today)
    if updated != datetime.strptime(modified, "%Y-%m-%dT%H:%M:%S%z").date() or not adjustment <= updated <= today:
        raise ValueError("Page date inconsistent or older than the latest scheduled adjustment")
    sections = {}
    if income:
        _, body = page.split(LIMIT + "</h2>")
        intro, single, partnered = body.split("<h3>Maximum income per fortnight if you’re ")
        text = " ".join(re.sub("<[^>]+>", "", intro).split())
        if CREDIT_NOTE not in text or ALLOWANCE not in text:
            raise ValueError("Changed income conditions")
        sections.update(single=single, partnered=partnered)
        heading = LIMIT
    else:
        if TAX not in page or UPDATE not in page:
            raise ValueError("Missing tax or adjustment information")
        sections["payment"] = page
        heading = "Your maximum fortnightly payment from " + adjustment.strftime("%d %B %Y")
    rows, skipped, missing = [], [], {}
    for key, section in sections.items():
        try:
            if income and not section.startswith(key + "</h3>"):
                raise ValueError("Changed income heading")
            fragment, = re.findall(r"<table .*?</table>", section, re.S)
            good, bad, unknown = table(fragment, key, heading)
            rows.extend(good)
            skipped.extend(bad)
        except (ValueError, ET.ParseError):
            skipped.append(key + " table")
            unknown = LABELS[key]
        if unknown:
            missing[key] = unknown
    if not rows:
        raise ValueError("No verifiable JobSeeker data for the current rate period")
    return rows, dict(latest_data=updated.isoformat(), effective_from=None if income else adjustment.isoformat(),
                      heading=heading, period="Per fortnight", currency="AUD", paging_complete=True,
                      returned=len(rows), total_expected=sum(len(LABELS[k]) for k in sections),
                      skipped=skipped, skipped_count=len(skipped), missing_situations=missing,
                      partial=bool(skipped or missing), notice=CREDIT_NOTE + " " + ALLOWANCE if income
                      else "Guide only. " + TAX)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--income", action="store_true", help="show income cut-offs instead of payment maximums")
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        url = INCOME_URL if args.income else URL
        page = nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=15, max_bytes=700_000)
        rows, details = parse(page, datetime.now(ZoneInfo("Australia/Sydney")).date(), args.income)
        meta = provenance(url, OWNER, licence=CREDIT)
        meta.update(details)
        return result_envelope(rows, meta)
    except (ValueError, ET.ParseError, ZoneInfoNotFoundError, nzfetch.FetchError) as exc:
        code = 6
        if isinstance(exc, Invalid):
            code = 2
        elif isinstance(exc, ZoneInfoNotFoundError):
            code = 3
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        prefix = {4: "network error: ", 5: "network error: ", 6: "Cannot verify JobSeeker tables: "}
        return error_envelope(code, prefix.get(code, "") + str(exc), provenance(url, OWNER, licence=CREDIT),
                              retry_after=getattr(exc, "retry_after", None))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(CREDIT, m["source_url"])
        print("Page updated {latest_data} | retrieved {retrieved_at} | {returned} of {total_expected} rows".format(**m))
        print(m["heading"], "AUD per fortnight.", m["notice"])
        if m["partial"]:
            print("PARTIAL. Skipped", m["skipped"], "Unknown situations", m["missing_situations"])
        for row in data["results"]:
            print(" | ".join(filter(None, (row["situation"], row["amount_aud"], row["income_basis"]))))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
