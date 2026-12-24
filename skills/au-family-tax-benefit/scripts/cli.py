#!/usr/bin/env python3
"""Read Services Australia's fortnightly Family Tax Benefit rates."""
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
URL = f"https://{HOST}/family-tax-benefit-part-payment-rates?context=22151"
PART_B = f"https://{HOST}/family-tax-benefit-part-b-payment-rates?context=22151"
OWNER = "Services Australia"
CREDIT = "© Commonwealth of Australia, Services Australia. CC BY 4.0 for covered material"
BASE = "for each child per fortnight"
LABELS = {
    "A": ["for a child 0 to 12 years", "for a child 13 to 15 years",
          "for a child 16 to 19 years who meets the study requirements"],
    "B": ["when the youngest child is 0 to 4 years of age", "when the youngest child is 5 to 18 years of age"],
}
INTRO = {
    "A": "The maximum rate for FTB Part A depends on the age of the child you get it for.",
    "B": "The maximum rate for FTB Part B depends on the age of your youngest child.",
}
BASIS = {"A": BASE, "B": "per family each fortnight"}
LEAVE = "You cannot get FTB Part B during any period when you or your partner get Parental Leave Pay."
MINIMUM = "The base rate isn’t the minimum rate of FTB Part A."
NOTICE = {
    "A": MINIMUM + " Income, care, maintenance, immunisation and school health rules can affect payments.",
    "B": LEAVE + " Income, care and return-to-work rules can affect payments.",
}
MONEY = r"\$[1-9][0-9]{1,2}\.[0-9]{2}"


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def text(element):
    return " ".join("".join(element.itertext()).split())


def unsafe_markup(element, allowed):
    return any(t.tag not in allowed or "hidden" in t.attrib or t.get("aria-hidden") == "true"
               or re.search(r"line-through|display\s*:\s*none|visibility\s*:\s*hidden", t.get("style", ""), re.I)
               for t in element.iter())


def rates(page, part):
    rows, skipped = [], []
    expected = LABELS[part].copy()
    if part == "A":
        expected.insert(0, BASE)
        base = re.findall(r"<p>The base rate for FTB Part A is (.*?)</p>", page, re.S)
        try:
            fragment, = base
            element = ET.fromstring("<p>" + fragment + "</p>")
            price, = re.findall(r"^(" + MONEY + ") " + BASE + r"\.$", text(element))
            if "\ufffd" in fragment or unsafe_markup(element, ("p", "span", "b", "strong")) or "<p>" + MINIMUM not in page:
                raise ValueError
            rows.append(dict(rate="base", amount_aud=price, condition=BASE))
        except (ValueError, ET.ParseError):
            skipped.append("Part A base rate or minimum-rate warning unverified")
    elif "<p>" + LEAVE + "</p>" not in page:
        raise ValueError("Missing parental leave condition")

    heading = f"<p>{INTRO[part]}</p><p>The maximum rate {BASIS[part]} is:</p>"
    body, = re.findall(re.escape(heading) + r"\s*<ul>(.*?)</ul>\s*<h[23]>", page, re.S)
    item = r"<li\b[^>]*>.*?</li>"
    if re.sub(item, "", body, flags=re.S).strip():
        raise ValueError("Unrecognised maximum rate conditions")
    entries = []
    for raw in re.findall(item, body, re.S):
        try:
            element = ET.fromstring(raw)
            price, _, condition = text(element).removesuffix(".").partition(" ")
            safe = "\ufffd" not in raw and not unsafe_markup(element, ("li", "strong", "span", "b", "a"))
        except ET.ParseError:
            price, condition, safe = "", "", False
        entries.append((price, condition, safe))
    labels = [label for _, label, _ in entries]
    for i, (price, label, safe) in enumerate(entries, 1):
        if not safe or not re.fullmatch(MONEY, price) or label not in LABELS[part] or labels.count(label) != 1:
            skipped.append(f"Part {part} maximum row {i} (invalid, withdrawn or duplicate)")
            continue
        rows.append(dict(rate="maximum", amount_aud=price, condition=label))
    missing = [k for k in expected if k not in {r["condition"] for r in rows}]
    if not rows:
        raise ValueError("No verifiable fortnightly rates")
    return rows, skipped, missing


def lookup(args, url):
    today = datetime.now(ZoneInfo("Australia/Sydney")).date()
    page = nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=15, max_bytes=700_000)
    if "</html>" not in page or re.search(r"""rel=['"]next|load more""", page, re.I):
        raise ValueError("Incomplete Family Tax Benefit page")
    stamp, = re.findall(r"Page last updated: (\d{1,2} \w+ \d{4})\.", page)
    modified, = re.findall(r'"dateModified": "([^"]+)"', page)
    updated = datetime.strptime(stamp, "%d %B %Y").date()
    year = today.year if today.month >= 7 else today.year-1
    if (updated != datetime.strptime(modified, "%Y-%m-%dT%H:%M:%S%z").date()
            or not datetime(year, 7, 1).date() <= updated <= today):
        raise ValueError("Page dates disagree or are outside the current financial year to date")
    rows, skipped, missing = rates(page.replace("&nbsp;", " "), args.part)
    meta = provenance(url, OWNER, licence=CREDIT, latest_data=updated.isoformat())
    meta.update(part=args.part, basis=BASIS[args.part], returned=len(rows), total_expected=len(rows)+len(missing),
                partial=bool(skipped or missing), skipped=skipped, skipped_count=len(skipped), missing=missing,
                currency="AUD", paging_complete=True, notice=NOTICE[args.part])
    return result_envelope(rows, meta)


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--part", type=str.upper, choices=("A", "B"), default="A")
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        url = PART_B if args.part == "B" else URL
        data = lookup(args, url)
    except (ValueError, ET.ParseError, ZoneInfoNotFoundError, nzfetch.FetchError) as exc:
        code = 6
        if isinstance(exc, Invalid):
            code = 2
        elif isinstance(exc, ZoneInfoNotFoundError):
            code = 3
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        prefix = {4: "network error: ", 5: "network error: ", 6: "Cannot verify Family Tax Benefit rates: "}
        data = error_envelope(code, prefix.get(code, "") + str(exc), provenance(url, OWNER, licence=CREDIT),
                              retry_after=getattr(exc, "retry_after", None))

    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(CREDIT, m["source_url"])
        print("FTB Part {part} | page updated {latest_data} | retrieved {retrieved_at} | {returned} of {total_expected}".format(**m))
        print("AUD", m["basis"], "|", m["notice"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped"], "Unknown", m["missing"])
        for row in data["results"]:
            print("{rate} | {amount_aud} | {condition}".format(**row))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
