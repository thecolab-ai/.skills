#!/usr/bin/env python3
"""Read Services Australia's fortnightly Austudy rates and personal income test."""
import argparse
from datetime import datetime
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

HOST = "www.servicesaustralia.gov.au"
URL = f"https://{HOST}/how-much-austudy-you-can-get?context=22441"
INCOME = f"https://{HOST}/income-tests-for-austudy?context=22441"
OWNER = "Services Australia"
CREDIT = "© Commonwealth of Australia, Services Australia. CC BY 4.0 for covered material"
BASIC = ("Single, no children", "Single, with children", "A couple, no children", "A couple, with children")
PERSONAL = ("Single or in a couple, no children", "Member of a couple with children", "Single with children")
HIGHER = ("Single, no children", "A couple, no children")
AFTER_PAYMENT = ("Single, no children", "Member of a couple with no children")
HIGHER_INTRO = ("We use different rates for Austudy if either of the following apply: "
                "you’ve been getting another income support payment long term before starting Austudy "
                "English isn’t your first language and you’re studying an English language course. "
                "This table shows the Austudy higher rate for current students or apprenticeships.")
AFTER_INTRO = ("The amount of income you can earn may be higher if both of these apply: "
               "you’ve been getting an income support payment that isn’t a student payment "
               "for at least 26 of the last 39 weeks you don’t have a dependent child. "
               "You must also have started either of the following after turning 22: "
               "a course with a duration of at least 12 months an Australian Apprenticeship. "
               "This table shows how your income before tax affects your payment.")
HIGHER_NOTE = (" For students or apprentices without dependent children, higher rates may apply "
               "if they received long-term income support before starting Austudy or if they study "
               "an English language course and English is not their first language. Further conditions apply. "
               "No higher rate start date stated.")
AFTER_NOTE = (" Separate income table for people without a dependent child who received non-student "
              "income support for at least 26 of the last 39 weeks and started a course lasting at "
              "least 12 months or an Australian Apprenticeship after turning 22.")
GUIDE = ("General guide only. Higher rates and different income limits can apply. "
         "Partner income and assets can affect payments. No individual estimate.")
INCOME_NOTE = (" Gross personal income before deductions, excluding child support payments. "
               "Income Bank credits can delay reductions. Extra payments may also reduce. "
               "No income table effective date stated.")
MONEY = r"\$[1-9][0-9]{2}(?:\.[0-9]{2})|\$[1-9],[0-9]{3}\.[0-9]{2}"


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class PageLinks(HTMLParser):
    """Check link relations regardless of quoting, token order or whitespace."""

    def __init__(self):
        super().__init__()
        self.canonicals = []

    def handle_starttag(self, tag, attrs):
        if tag not in ("link", "a", "area"):
            return
        attributes = dict(attrs)
        relations = (attributes.get("rel") or "").lower().split()
        if "next" in relations:
            raise ValueError("Unexpected pagination")
        if tag == "link" and "canonical" in relations:
            self.canonicals.append(attributes.get("href"))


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


def section(page, income, alternate=False):
    if income:
        headings = ('<h2 id="a1">How your personal income affects your payment</h2>',
                    "<h3>If you’ve been on another payment</h3>", "<h3>If your payment reduces to $0</h3>")
    else:
        headings = ('<h2><a id="basicrates" data-lit-original-text></a>Basic rates</h2>',
                    '<h2><a id="otherrates" data-lit-original-text></a>Other rates</h2>',
                    "<h3>When you’ve been on long term income support</h3>")
    start, stop = headings[1:] if alternate else headings[:2]
    page = page.replace("you've", "you’ve").replace("you‘ve", "you’ve")
    if page.count(start) != 1 or page.count(stop) != 1 or page.index(stop) < page.index(start):
        raise ValueError("Missing or repeated Austudy schedule")
    block = page.split(start)[1].split(stop)[0]
    if block.count("<table") != 1 or block.count("</table>") != 1:
        raise ValueError("Expected one schedule table")
    intro, table = block.split("<table")
    before = ET.fromstring("<intro>" + intro + "</intro>")
    for group in (before, *before.iter("ul")):
        if (group.text or "").strip() or any((c.tail or "").strip() for c in group):
            raise ValueError("Unexpected introductory text")
    if unsafe_markup(before, ("intro", "p", "a", "strong", "span", "ul", "li")):
        raise ValueError("Unverified general conditions")
    paragraphs = [text(item) for block in before for item in (block if block.tag == "ul" else [block])]
    return " ".join(paragraphs), "<table" + table.split("</table>")[0] + "</table>"


def verify_columns(columns, intro, income, alternate=False):
    if columns[0] != "Your situation":
        raise ValueError("Missing situation column")
    if alternate:
        if plain(intro) != plain(AFTER_INTRO if income else HIGHER_INTRO):
            raise ValueError("Changed alternative schedule conditions")
        if not income:
            if columns[1:] != ["Your maximum fortnightly payment"]:
                raise ValueError("Changed higher rate units")
            return None, None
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
    band = re.fullmatch(prefix + r"between (\$[1-9][0-9]{2})\s*[-‐‑‒–—―−]\s*(\$[1-9][0-9]{2}) per fortnight", lower)
    if (not band or int(band[1][1:]) >= int(band[2][1:])
            or upper != prefix + "more than " + band[2] + " per fortnight"
            or cutoff != "Maximum income before your payment reduces to $0"
            or (not alternate and plain(intro) != plain(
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
                "payment and other extra payments."))):
        raise ValueError("Unverified income test bands or conditions")
    return (band[1], band[2]), None


def schedule(page, income, alternate):
    intro, table = section(page, income, alternate)
    match = re.fullmatch(r"(<table\b[^>]*>\s*<thead>.*?</thead>)\s*<tbody>(.*?)</tbody>\s*</table>", table, re.S)
    if not match:
        raise ValueError("Unrecognised table structure")
    head = ET.fromstring(match[1] + "</table>")
    columns = [text(c) for c in head.findall("./thead/tr/th")]
    if (not columns or unsafe_markup(head, ("table", "thead", "tr", "th", "strong", "span"))
            or re.search(r"\b(?:row|col)span\s*=", match[1], re.I)):
        raise ValueError("Changed table headings")
    bands, effective = verify_columns(columns, intro, income, alternate)
    return columns, bands, effective, match[2]


def parse(page, income, alternate=False):
    page = visible_html(page)
    columns, bands, effective, body = schedule(page, income, alternate)
    if income and alternate and schedule(page, True, False)[1] != bands:
        raise ValueError("Different income bands under the general conditions")
    expected = (AFTER_PAYMENT if income else HIGHER) if alternate else (PERSONAL if income else BASIC)
    names = {plain(k): k for k in expected}
    pattern = r"<tr\b[^>]*>.*?</tr>"
    if re.sub(pattern, "", body, flags=re.S).strip():
        raise ValueError("Unrecognised table rows")
    entries = []
    for raw in re.findall(pattern, body, re.S):
        try:
            row = ET.fromstring(raw)
            situation = text(row[0]).removesuffix(",").strip()
            situation = names.get(plain(situation), situation)
            valid = (len(row) == len(columns) and all(c.tag == "td" for c in row)
                     and not unsafe_markup(row, ("tr", "td", "strong", "b", "span", "p"))
                     and not re.search(r"\b(?:row|col)span\s*=", raw, re.I)
                     and not (row.text or "").strip() and not any((c.tail or "").strip() for c in row)
                     and "\ufffd" not in raw)
            entries.append((situation, [text(c) for c in row[1:]], valid))
        except (IndexError, ValueError, ET.ParseError):
            first = re.search(r"<td\b[^>]*>(.*?)</td>", raw, re.S)
            label = html.unescape(re.sub(r"<[^>]*>", "", first[1])).strip() if first else ""
            entries.append((names.get(plain(label), label), [], False))
    labels = [v[0] for v in entries]
    rows, skipped = [], []
    for pos, (situation, values, valid) in enumerate(entries, 1):
        name = f"Row {pos} ({situation[:80] or 'unknown situation'})"
        if (not valid or situation not in expected or labels.count(situation) != 1
                or not re.fullmatch(MONEY, values[-1])):
            skipped.append(f"{name} changed, duplicate or unverified")
            continue
        if income:
            lower, upper = bands
            if (not re.fullmatch(r"[1-9][0-9] cents for each dollar over " + re.escape(lower), values[0])
                    or not re.fullmatch(r"\$[0-9]{1,3}\.[0-9]{2} plus [1-9][0-9] cents for each dollar over "
                                        + re.escape(upper), values[1])
                    or int(values[-1][1:].replace(",", "").split(".")[0]) <= int(upper[1:])):
                skipped.append(f"{name} unverified income reductions or cutoff")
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
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=700_000)
    if final != url:
        raise ValueError("Redirected to a different page")
    page = raw.decode("utf-8", "replace")
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S).replace("&nbsp;", " ")
    links = PageLinks()
    links.feed(page)
    links.close()
    if ("<!--" in page or "</html>" not in page or re.search(r"load more", page, re.I)
            or links.canonicals != [url]):
        raise ValueError("Incomplete or unexpected Austudy page")
    stamp, = re.findall(r"Page last updated: (\d{1,2} \w+ \d{4})\.", page)
    modified, = re.findall(r'"dateModified": "([^"]+)"', page)
    updated = datetime.strptime(stamp, "%d %B %Y").date()
    if updated != datetime.strptime(modified, "%Y-%m-%dT%H:%M:%S%z").date() or updated > today:
        raise ValueError("Conflicting or future page dates")
    rows, skipped, missing, effective = parse(page, args.income, args.higher or args.after_payment)
    notice = GUIDE + (INCOME_NOTE if args.income else "")
    label = "personal income" if args.income else "basic rates"
    if args.higher:
        label = "higher rates"
        notice += HIGHER_NOTE
    if args.after_payment:
        label = "personal income after another payment"
        notice += AFTER_NOTE
    if effective and effective > today:
        notice += " Future schedule, not yet in effect. Current rates unknown."
    elif (effective or updated).year < today.year:
        notice += " Possibly stale. Previous-year information, current amounts unconfirmed."
    meta = provenance(url, OWNER, licence=CREDIT)
    meta["latest_data"] = effective.isoformat() if effective else None
    meta.update(schedule=label, page_updated=updated.isoformat(),
                returned=len(rows), total_expected=len(rows) + len(missing),
                partial=bool(skipped or missing), skipped=skipped, skipped_count=len(skipped), missing=missing,
                currency="AUD", period="fortnight", paging_complete=True,
                notice=notice)
    return result_envelope(rows, meta)


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--income", action="store_true", help="General personal income test")
    parser.add_argument("--higher", action="store_true", help="Higher fortnightly rates under Other rates")
    parser.add_argument("--after-payment", action="store_true", help="With --income, use the separate table after another payment")
    parser.add_argument("--json", action="store_true")
    url = INCOME if "--income" in argv else URL
    try:
        args = parser.parse_args(argv)
        if (args.higher and args.income) or (args.after_payment and not args.income):
            raise Invalid("Use --higher alone or --income with optional --after-payment")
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
            print("Partial. Skipped", m["skipped_count"], m["skipped"], "Unknown", m["missing"])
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
