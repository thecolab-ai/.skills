#!/usr/bin/env python3
"""Read Services Australia's fortnightly Austudy basic rates and general personal income test."""
import argparse
from datetime import datetime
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
URL = f"https://{HOST}/how-much-austudy-you-can-get?context=22441"
INCOME = f"https://{HOST}/income-tests-for-austudy?context=22441"
OWNER = "Services Australia"
CREDIT = "© Commonwealth of Australia, Services Australia. CC BY 4.0 for covered material"
BASIC = ("Single, no children", "Single, with children", "A couple, no children", "A couple, with children")
PERSONAL = ("Single or in a couple, no children", "Member of a couple with children", "Single with children")
GUIDE = ("General guide only. Higher rates and different income limits can apply. "
         "Partner income and assets can affect payments. No individual estimate.")
INCOME_NOTE = (" Gross personal income before deductions, excluding child support payments. "
               "Income Bank credits can delay reductions. Extra payments may also reduce. "
               "No income table effective date stated.")
MONEY = r"\$[1-9][0-9]{2}(?:\.[0-9]{2})|\$[1-9],[0-9]{3}\.[0-9]{2}"


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def text(element):
    return " ".join("".join(element.itertext()).split())


def unsafe_markup(element, allowed):
    return any(t.tag not in allowed or "hidden" in t.attrib or t.get("aria-hidden", "").strip().lower() == "true"
               or re.search(r"hidden|d-none|sr-only|withdrawn|superseded", t.get("class", ""), re.I)
               or re.search(r"line-through|opacity\s*:\s*0|display\s*:\s*none|visibility\s*:\s*hidden", t.get("style", ""), re.I)
               for t in element.iter())


def section(page, income):
    if income:
        start = '<h2 id="a1">How your personal income affects your payment</h2>'
        stop = '<h3>If you’ve been on another payment</h3>'
    else:
        start = '<h2><a id="basicrates" data-lit-original-text></a>Basic rates</h2>'
        stop = '<h2><a id="otherrates" data-lit-original-text></a>Other rates</h2>'
    if page.count(start) != 1 or page.count(stop) != 1 or page.index(stop) < page.index(start):
        raise ValueError("Missing or repeated Austudy schedule")
    block = page.split(start)[1].split(stop)[0]
    if block.count("<table") != 1 or block.count("</table>") != 1:
        raise ValueError("Expected one general table")
    intro, table = block.split("<table")
    before = ET.fromstring("<intro>" + intro + "</intro>")
    if (before.text or "").strip() or any((c.tail or "").strip() for c in before):
        raise ValueError("Unexpected introductory text")
    if unsafe_markup(before, ("intro", "p", "a", "strong", "span")):
        raise ValueError("Unverified general conditions")
    return " ".join(text(p) for p in before), "<table" + table.split("</table>")[0] + "</table>"


def verify_columns(columns, intro, income):
    if columns[0] != "Your situation":
        raise ValueError("Missing situation column")
    if not income:
        heading = re.fullmatch(r"Your maximum fortnightly payment from (\d{1,2} [A-Za-z]+ \d{4})",
                               columns[1] if len(columns) == 2 else "")
        if (not heading
                or intro != ("This table shows the basic Austudy payment rates. These are the rates that apply "
                             "to most people. This table is a guide only.")):
            raise ValueError("Changed basic rate table")
        return None, datetime.strptime(heading[1], "%d %B %Y").date()
    _, lower, upper, cutoff = columns
    prefix = "Amount your payment reduces by if you earn "
    band = re.fullmatch(prefix + r"between (\$[1-9][0-9]{2})-(\$[1-9][0-9]{2}) per fortnight", lower)
    if (not band or int(band[1][1:]) >= int(band[2][1:])
            or upper != prefix + "more than " + band[2] + " per fortnight"
            or cutoff != "Maximum income before your payment reduces to $0"
            or intro != (
                "We’ll check your personal income when you claim and each fortnight when you report. "
                "Personal income is your gross income. This is the income you get before any deductions, like tax. "
                "It doesn’t include child support payments. "
                f"We’ll start to reduce your payment if your income is over {band[1]} a fortnight. "
                "Your Income Bank helps you keep more of your payment. "
                f"You’ll get credits if your income is less than {band[1]} a fortnight. "
                "Then you can use the credits in the fortnights when your income is higher. "
                "Once your Income Bank is depleted, your Austudy payment will start to reduce. "
                "Any extra payments you get from us like Energy Supplement and Rent Assistance may also reduce. "
                "You can use the Payment Finder to estimate how extra income may affect your main Austudy "
                "payment and other extra payments.")):
        raise ValueError("Unverified income test bands or conditions")
    return (band[1], band[2]), None


def parse(page, income):
    intro, table = section(page, income)
    match = re.fullmatch(r"(<table\b[^>]*>\s*<thead>.*?</thead>)\s*<tbody>(.*?)</tbody>\s*</table>", table, re.S)
    if not match:
        raise ValueError("Unrecognised table structure")
    head = ET.fromstring(match[1] + "</table>")
    columns = [text(c) for c in head.findall("./thead/tr/th")]
    if (not columns or unsafe_markup(head, ("table", "thead", "tr", "th", "strong", "span"))
            or re.search(r"\b(?:row|col)span\s*=", match[1], re.I)):
        raise ValueError("Changed table headings")
    bands, effective = verify_columns(columns, intro, income)
    expected = PERSONAL if income else BASIC
    pattern = r"<tr\b[^>]*>.*?</tr>"
    if re.sub(pattern, "", match[2], flags=re.S).strip():
        raise ValueError("Unrecognised table rows")
    entries = []
    for raw in re.findall(pattern, match[2], re.S):
        try:
            row = ET.fromstring(raw)
            situation = text(row[0]).removesuffix(",").strip()
            valid = (len(row) == len(columns) and all(c.tag == "td" for c in row)
                     and not unsafe_markup(row, ("tr", "td", "strong", "b", "span", "p"))
                     and not re.search(r"\b(?:row|col)span\s*=", raw, re.I)
                     and not (row.text or "").strip() and not any((c.tail or "").strip() for c in row)
                     and "\ufffd" not in raw)
            entries.append((situation, [text(c) for c in row[1:]], valid))
        except (IndexError, ValueError, ET.ParseError):
            entries.append(("", [], False))
    labels = [v[0] for v in entries]
    rows, skipped = [], []
    for pos, (situation, values, valid) in enumerate(entries, 1):
        if (not valid or situation not in expected or labels.count(situation) != 1
                or not re.fullmatch(MONEY, values[-1])):
            skipped.append(f"Row {pos} changed, duplicate or unverified")
            continue
        if income:
            lower, upper = bands
            if (not re.fullmatch(r"[1-9][0-9] cents for each dollar over " + re.escape(lower), values[0])
                    or not re.fullmatch(r"\$[0-9]{1,3}\.[0-9]{2} plus [1-9][0-9] cents for each dollar over "
                                        + re.escape(upper), values[1])
                    or int(values[-1][1:].replace(",", "").split(".")[0]) <= int(upper[1:])):
                skipped.append(f"Row {pos} unverified income reductions or cutoff")
                continue
            rows.append(dict(situation=situation, reductions=[dict(band=columns[i+1], rule=values[i]) for i in (0, 1)],
                             maximum_income_before_zero_aud=values[-1]))
        else:
            rows.append(dict(situation=situation, maximum_aud=values[0]))
    if not rows:
        raise ValueError("No verifiable Austudy rows")
    missing = [k for k in expected if k not in {r["situation"] for r in rows}]
    return rows, skipped, missing, effective


def lookup(args, url):
    today = datetime.now(ZoneInfo("Australia/Sydney")).date()
    page = nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=15, max_bytes=700_000)
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S).replace("&nbsp;", " ")
    if ("<!--" in page or "</html>" not in page or re.search(r"""rel=['"]next|load more""", page, re.I)
            or page.count(f'<link rel="canonical" href="{url}"') != 1):
        raise ValueError("Incomplete or unexpected Austudy page")
    stamp, = re.findall(r"Page last updated: (\d{1,2} \w+ \d{4})\.", page)
    modified, = re.findall(r'"dateModified": "([^"]+)"', page)
    updated = datetime.strptime(stamp, "%d %B %Y").date()
    if updated != datetime.strptime(modified, "%Y-%m-%dT%H:%M:%S%z").date() or updated > today:
        raise ValueError("Conflicting or future page dates")
    rows, skipped, missing, effective = parse(page, args.income)
    notice = GUIDE + (INCOME_NOTE if args.income else "")
    if effective and effective > today:
        notice += " Future schedule, not yet in effect. Current rates unknown."
    elif (effective or updated).year < today.year:
        notice += " Possibly stale. Previous-year information, current amounts unconfirmed."
    meta = provenance(url, OWNER, licence=CREDIT)
    meta["latest_data"] = effective.isoformat() if effective else None
    meta.update(schedule="personal income" if args.income else "basic rates", page_updated=updated.isoformat(),
                returned=len(rows), total_expected=len(PERSONAL if args.income else BASIC),
                partial=bool(skipped or missing), skipped=skipped, skipped_count=len(skipped), missing=missing,
                currency="AUD", period="fortnight", paging_complete=True,
                notice=notice)
    return result_envelope(rows, meta)


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--income", action="store_true", help="General personal income test")
    parser.add_argument("--json", action="store_true")
    url = INCOME if "--income" in argv else URL
    try:
        args = parser.parse_args(argv)
        data = lookup(args, url)
    except (ValueError, ET.ParseError, ZoneInfoNotFoundError, nzfetch.FetchError) as exc:
        code = 6
        if isinstance(exc, Invalid):
            code = 2
        elif isinstance(exc, ZoneInfoNotFoundError):
            code = 3
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        prefix = {4: "network error: ", 5: "network error: ", 6: "Cannot verify Austudy: "}
        data = error_envelope(code, prefix.get(code, "") + str(exc), provenance(url, OWNER, licence=CREDIT),
                              retry_after=getattr(exc, "retry_after", None))

    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(CREDIT, m["source_url"])
        print("Austudy", m["schedule"], "| AUD per fortnight | effective", m["latest_data"] or "unknown")
        print("Page updated {page_updated} | retrieved {retrieved_at} | {returned} of {total_expected}".format(**m))
        print(m["notice"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped"], "Unknown", m["missing"])
        for row in data["results"]:
            if "maximum_aud" in row:
                print(row["situation"], "| maximum", row["maximum_aud"])
            else:
                print(row["situation"], "| maximum income before payment reduces to $0", row["maximum_income_before_zero_aud"])
                for reduction in row["reductions"]:
                    print(" ", reduction["band"], "|", reduction["rule"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
