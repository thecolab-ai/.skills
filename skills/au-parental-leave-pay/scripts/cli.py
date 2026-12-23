#!/usr/bin/env python3
"""Read Services Australia Parental Leave Pay rates and family day schedules."""
import argparse
from datetime import datetime
from html.parser import HTMLParser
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
URL = "https://www.servicesaustralia.gov.au/how-much-parental-leave-pay-you-can-get?context=64479"
OWNER = "Services Australia"
CREDIT = "© Commonwealth of Australia, Services Australia. CC BY 4.0 for covered material"
BIRTH = "Child’s date of birth or adoption is from"
COLUMNS = {
    "payment": ("Financial year you take your days in", "Rate of payment"),
    "family": (BIRTH, "Your family can get up to"),
    "partner": (BIRTH, "Days reserved for your partner"),
}
NOTICE = ("AUD before tax. Rates follow each leave day’s financial year and may change across July. "
          "The birth or adoption date determines family maximums and partner reservations. "
          "Multiple births count for one child. Single parents can share by approval. "
          "Separate simultaneous leave limits and exemptions apply. Pre-birth balances may change "
          "after proof. No individual entitlement, eligibility or superannuation assessment.")
MONEY = r"(\$(?:[1-9][0-9]{2}|[1-9],[0-9]{3})\.[0-9]{2})"


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


class Section(HTMLParser):
    """Keep HTML boolean attributes and void elements for per-row checks."""
    VOID = set("area base br col embed hr img input link meta param source track wbr".split())

    def __init__(self):
        super().__init__()
        self.tree = ET.TreeBuilder()
        self.stack = []

    def handle_starttag(self, tag, attrs):
        # HTML keeps the first occurrence of a repeated attribute.
        self.tree.start(tag, {key: value or "" for key, value in reversed(attrs)})
        if tag in self.VOID:
            self.tree.end(tag)
        else:
            self.stack.append(tag)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in self.VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if not self.stack or self.stack.pop() != tag:
            raise ValueError("Unbalanced payment section")
        self.tree.end(tag)

    def handle_data(self, data):
        self.tree.data(data)


def text(element):
    return " ".join("".join(element.itertext()).split())


def unsafe_markup(element, allowed):
    return any(t.tag not in allowed or "hidden" in t.attrib or t.get("aria-hidden", "").strip().lower() == "true"
               or re.search(r"hidden|d-none|sr-only|withdrawn|superseded", t.get("class", ""), re.I)
               or re.search(r"line-through|opacity\s*:\s*0|display\s*:\s*none|visibility\s*:\s*(hidden|collapse)",
                            t.get("style", ""), re.I)
               for t in element.iter())


def read_table(table, kind, expected, current, skipped):
    if ([e.tag for e in table] != ["thead", "tbody"] or len(table[0]) != 1
            or table[0][0].tag != "tr" or any(c.tag != "th" for c in table[0][0])
            or tuple(text(c) for c in table[0][0]) != COLUMNS[kind]
            or unsafe_markup(table[0], ("thead", "tr", "th", "strong", "span"))
            or any({"colspan", "rowspan"} & e.attrib.keys() for e in table[0].iter())):
        raise ValueError(f"Unverified {kind} headings")
    body = table[1]
    if ((body.text or "").strip() or any((row.tail or "").strip() for row in body)
            or any(unsafe_markup(ET.Element(e.tag, e.attrib), (e.tag,)) for e in (table, body))):
        raise ValueError(f"Unverified {kind} table")
    labels = [text(row[0]) if len(row) else "" for row in body]
    rows = []
    for pos, (row, label) in enumerate(zip(body, labels), 1):
        if (row.tag != "tr" or len(row) != 2 or any(c.tag != "td" or (c.tail or "").strip() for c in row)
                or unsafe_markup(row, ("tr", "td", "span", "strong", "b", "p"))
                or any({"colspan", "rowspan"} & e.attrib.keys() for e in row.iter())
                or (row.text or "").strip() or label not in expected or labels.count(label) != 1):
            skipped.append(f"{kind} row {pos} changed, unexpected or duplicate")
            continue
        value = text(row[1])
        valid = False
        if kind == "payment":
            rate = re.fullmatch(MONEY + " a day or " + MONEY + " per 5 day week", value)
            if rate:
                cents = [int(re.sub("[^0-9]", "", v)) for v in rate.groups()]
                valid = (cents[0]*5 == cents[1] and (label != expected[-1] or rate.groups() == current))
        elif kind == "family":
            days = re.fullmatch(r"([1-9][0-9]{2}) days, or ([1-9][0-9]) weeks based on a 5 day work week", value)
            valid = days and int(days[1]) == 5*int(days[2])
        else:
            valid = re.fullmatch(r"[1-9][0-9]? days", value)
        if not valid:
            skipped.append(f"{kind} {label} unverified value")
            continue
        rows.append(dict(schedule=kind, basis=COLUMNS[kind][0], period=label, measure=COLUMNS[kind][1], value=value))
    return rows


def parse(page, today):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S).replace("&nbsp;", " ")
    if ("<!--" in page or "</html>" not in page or re.search(r"""\brel\s*=\s*['"]?\s*next\b|load more""", page, re.I)
            or page.count(f'<link rel="canonical" href="{URL}"') != 1):
        raise ValueError("Incomplete or unexpected parental leave page")
    stamp, = re.findall(r"Page last updated: (\d{1,2} \w+ \d{4})\.", page)
    modified, = re.findall(r'"dateModified": "([^"]+)"', page)
    updated = datetime.strptime(stamp, "%d %B %Y").date()
    year = today.year if today.month >= 7 else today.year - 1
    if (updated != datetime.strptime(modified, "%Y-%m-%dT%H:%M:%S%z").date()
            or not today.replace(year=year, month=7, day=1) <= updated <= today):
        raise ValueError("Conflicting, stale or future page dates")
    start = "<p>The rate and number of days your family"
    stop = '<h2><a id="super"'
    if page.count(start) != 1 or page.count(stop) != 1 or page.count("<table") != 3:
        raise ValueError("Changed schedule boundaries")
    section = page[page.index(start):page.index(stop)]
    parser = Section()
    parser.feed("<root>" + section + "</root>")
    parser.close()
    if parser.stack:
        raise ValueError("Incomplete payment section")
    root = parser.tree.close()
    tables = root.findall("table")
    if len(tables) != 3 or [text(e) for e in root.findall("h2")] != ["Rate of payment", "Number of days", "Days you share"]:
        raise ValueError("Changed payment schedules")
    for table in tables:
        root.remove(table)
    if unsafe_markup(root, ("root", "p", "a", "h2", "ul", "li", "strong", "span")):
        raise ValueError("Unverified payment conditions")
    notes = " ".join(text(e) for e in root.findall("p"))
    required = ("you can only get Parental Leave Pay for one child.", "Parental Leave Pay is a taxable payment.",
                "The rate isn’t based on when your child was born or adopted.",
                "Your child’s date of birth or adoption will determine how many days you can get.",
                "If you’re partnered, the date will also determine how many days your partner can get.",
                "If you submit a pre-birth claim", "proof of birth or adoption",
                "If you’re a single parent, you’ll get all Parental Leave Pay days.",
                "you can give approval to share Parental Leave Pay with another parent.",
                "If you have a partner, some of your Parental Leave Pay will be reserved for them to use.",
                "There’s a limit to how many Parental Leave Pay days you can take at the same time.",
                "exemptions that apply to this limit")
    if any(v not in notes for v in required):
        raise ValueError("Changed rate or sharing conditions")
    current, = re.findall("The current payment for Parental Leave Pay is " + MONEY
                          + r" a day before tax, or " + MONEY + r" per 5 day week\.", notes)
    expected = {"payment": [f"{y}-{(y+1)%100:02d}" for y in (year-1, year)]}
    for key in ("family", "partner"):
        expected[key] = [f"1 July {y}" for y in range(2024, 2027)]
    results, skipped = [], []
    for kind, table in zip(COLUMNS, tables):
        try:
            results.extend(read_table(table, kind, expected[kind], current, skipped))
        except ValueError as exc:
            skipped.append(str(exc))
    if not results:
        raise ValueError("No verifiable schedules")
    missing = [k + " " + period for k, labels in expected.items() for period in labels
               if not any(r["schedule"] == k and r["period"] == period for r in results)]
    meta = provenance(URL, OWNER, licence=CREDIT, latest_data=updated.isoformat())
    meta.update(date_basis="Page revision", currency="AUD", returned=len(results),
                total_expected=sum(map(len, expected.values())), paging_complete=True,
                skipped=skipped, skipped_count=len(skipped), missing=missing,
                partial=bool(skipped or missing), notice=NOTICE)
    return result_envelope(results, meta)


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        parser.parse_args(argv)
        day = datetime.now(ZoneInfo("Australia/Sydney")).date()
        page = nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=15, max_bytes=700_000)
        data = parse(page, day)
    except (ValueError, ET.ParseError, ZoneInfoNotFoundError, nzfetch.FetchError) as exc:
        code = 6
        if isinstance(exc, Invalid):
            code = 2
        elif isinstance(exc, ZoneInfoNotFoundError):
            code = 3
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        prefix = {4: "network error: ", 5: "network error: ", 6: "Cannot verify Parental Leave Pay: "}
        data = error_envelope(code, prefix.get(code, "") + str(exc), provenance(url, OWNER, licence=CREDIT),
                              retry_after=getattr(exc, "retry_after", None))

    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(CREDIT, m["source_url"])
        print("Page revised {latest_data} | retrieved {retrieved_at} | {returned} of {total_expected}".format(**m))
        print(m["notice"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped"], "Unknown", m["missing"])
        for row in data["results"]:
            print("{basis} {period} | {measure} | {value}".format(**row))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
