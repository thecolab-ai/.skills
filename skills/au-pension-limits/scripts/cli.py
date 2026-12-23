#!/usr/bin/env python3
"""Read Services Australia's Age Pension asset limits and income cut-offs."""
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
URL = f"https://{HOST}/assets-test-for-age-pension?context=22526"
INCOME = f"https://{HOST}/income-test-for-age-pension?context=22526"
OWNER = "Services Australia"
CREDIT = "© Commonwealth of Australia, Services Australia. CC BY 4.0 for covered material"
ASSETS = ["Single", "A couple, combined", "A couple, separated due to illness, combined",
          "A couple, one partner eligible, combined"]
INCOMES = ["Single", "A couple living together", "A couple living apart due to ill health",
           "A transitional rate pensioner - single", "Transitional rate pensioners - couple living together",
           "Transitional rate pensioners - couple living apart due to ill health"]
COLUMNS = {"assets": ["Homeowner", "Non-homeowner"], "income": ["Fortnightly income cut off point"]}
HEADINGS = {
    "full": "What the limits are for a full pension",
    "part": "What the limits are for a part pension",
    "transitional": "What the limits are for a transitional rate of pension",
    "income": "What the cut-off points are",
}
BASIS = "If you’re a member of a couple, the limit is for both your and your partner’s assets combined, not each of you."
RENT = "If you get Rent Assistance with your pension, your cut off point is higher."
INCOME_NOTE = ("If your income in a fortnight goes over the cut-off point, we’ll pay you $0 for that fortnight. "
               "Your cut off point may be higher if you get Rent Assistance or Work Bonus. "
               "Your cut off point may be lower if you don’t live in Australia.")
NOTICES = {
    "income": INCOME_NOTE,
    "full": "Over the full pension limit the pension reduces.",
    "part": "Over the part pension cut-off the pension cancels.",
    "transitional": "Over the transitional pension cut-off the pension cancels.",
}


def notice(results):
    schedules = {r["schedule"] for r in results}
    notes = [message for key, message in NOTICES.items() if key in schedules]
    affected = [k for k in ("part", "transitional") if k in schedules]
    if affected:
        notes.append("Rent Assistance raises the " + " and ".join(affected) + " cut-off shown here.")
    return " ".join(notes)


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


def plain(fragment):
    if re.search(r"<(?:s|strike|del)\b|line-through|\bhidden\b|display\s*:\s*none", fragment, re.I):
        raise ValueError("Withdrawn heading or condition")
    fragment = fragment.replace("</p>", " ")
    return " ".join(re.sub(r"<[^>]*>", "", fragment).split())


def section(page, key, adjustment):
    chunks = re.split(r"(?=<h2\b)", page)
    section, = [s for s in chunks if HEADINGS[key] in s and "</h2>" in s and s.startswith("<h2") and plain(s.split("</h2>", 1)[0]) == HEADINGS[key]]
    match = re.fullmatch(r"(.*?</h2>.*?)<table\b([^>]*>.*?</table>)(.*)", section, re.S)
    if not match:
        raise ValueError("Missing or incomplete limits table")
    intro, body, after = match.groups()
    if "<table" in after:
        raise ValueError("Ambiguous limits table")
    context = plain(intro.split("</h2>", 1)[1])
    effective = None
    if key == "income":
        if context != INCOME_NOTE or not re.match(r'\s*<div class="lit-children(?:\s|")', after):
            raise ValueError("Changed income conditions")
    elif key == "full":
        if plain(after) or context != "When your assets are more than the limit for your situation, your pension will reduce. " + BASIS:
            raise ValueError("Changed full pension limits")
    else:
        expected = ("part pensions cancel when your assets are over the cut off point for your situation."
                    if key == "part" else "transitional rate pensions cancel when your assets are over your cut off point.")
        qualification = RENT
        if key == "part":
            qualification += " You can find the rates by checking the Payment Finder."
        if (context != "From " + adjustment.strftime("%d %B %Y").lstrip("0") + ", " + expected + " " + BASIS
                or plain(after) != qualification):
            raise ValueError("Changed asset cut-off date or conditions")
        effective = adjustment.isoformat()
    return "<table" + body, effective


def limits(table, key, effective):
    kind = "income" if key == "income" else "assets"
    columns = COLUMNS[kind]
    labels = INCOMES if kind == "income" else ASSETS
    header, body = table.split("<tbody>")
    head = ET.fromstring(header + "</table>")
    if (unsafe_markup(head, ("table", "thead", "tr", "th", "strong", "span"))
            or [text(e) for e in head.findall("./thead/tr/th")] != ["Your situation", *columns]
            or not body.endswith("</tbody></table>")):
        raise ValueError("Changed columns")
    pattern = r"<tr\b[^>]*>.*?</tr>"
    body = body.removesuffix("</tbody></table>")
    if re.sub(pattern, "", body, flags=re.S).strip():
        raise ValueError("Unknown table structure")
    entries = []
    for raw in re.findall(pattern, body, re.S):
        try:
            row = ET.fromstring(raw)
            label = text(row[0])
            allowed = ("td", "span", "b", "strong", "p")
            ok = (len(row) == len(columns)+1 and all(c.tag == "td" for c in row)
                  and not unsafe_markup(ET.Element("tr", row.attrib), ("tr",))
                  and not unsafe_markup(row[0], allowed)
                  and not re.search(r"\b(?:row|col)span\s*=", raw, re.I))
            entries.append((label, [text(c) if not unsafe_markup(c, allowed) else "" for c in row[1:]], ok))
        except (ET.ParseError, IndexError):
            entries.append(("", [], False))
    keys = [k for k, _, _ in entries]
    skipped, results = [], []
    for i, (label, amounts, good) in enumerate(entries, 1):
        if not good or label not in labels or keys.count(label) != 1:
            skipped.append(f"{key} row {i} invalid or duplicate")
            continue
        for column, amount in zip(columns, amounts):
            money = r"\$(?:[1-9],[0-9]{3}|[1-9][0-9]{2}),[0-9]{3}"
            if kind == "income":
                money = r"\$[1-9],[0-9]{3}\.[0-9]{2}" + (" combined" if "couple" in label else "")
            if not re.fullmatch(money, amount):
                skipped.append(f"{key} {label} {column}")
                continue
            results.append(dict(schedule=key, situation=label, column=column, limit_aud=amount, effective=effective))
    skipped.extend(f"{key} missing {label}" for label in labels if label not in keys)
    return results, skipped


def lookup(args, url):
    today = datetime.now(ZoneInfo("Australia/Sydney")).date()
    page = nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=15, max_bytes=700_000)
    if "</html>" not in page or re.search(r"""rel=['"]next|load more""", page, re.I):
        raise ValueError("Incomplete Age Pension page")
    stamp, = re.findall(r"Page last updated: (\d{1,2} \w+ \d{4})\.", page)
    modified, = re.findall(r'"dateModified": "([^"]+)"', page)
    updated = datetime.strptime(stamp, "%d %B %Y").date()
    adjustment = max(d for d in (date(today.year-1, 9, 20), date(today.year, 3, 20), date(today.year, 7, 1),
                                 date(today.year, 9, 20)) if d <= today)
    if (updated != datetime.strptime(modified, "%Y-%m-%dT%H:%M:%S%z").date()
            or not adjustment <= updated <= today):
        raise ValueError("Conflicting, stale or future page dates")
    page = page.replace("&nbsp;", " ")
    results, skipped = [], []
    income = args.test == "income"
    for key in (["income"] if income else ["full", "part", "transitional"]):
        try:
            table, effective = section(page, key, adjustment)
            rows, errors = limits(table, key, effective)
            results.extend(rows)
            skipped.extend(errors)
        except (ValueError, ET.ParseError):
            skipped.append(key + " table, date or conditions unverified")
    if not results:
        raise ValueError("No verifiable limits for the selected test")
    meta = provenance(url, OWNER, licence=CREDIT, latest_data=updated.isoformat())
    meta.update(test=args.test, returned=len(results), total_expected=len(INCOMES) if income else len(ASSETS)*2*3,
                partial=bool(skipped), skipped=skipped, skipped_count=len(skipped), currency="AUD",
                paging_complete=True, notice=notice(results))
    return result_envelope(results, meta)


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--test", choices=tuple(COLUMNS), default="assets")
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        url = INCOME if args.test == "income" else URL
        data = lookup(args, url)
    except (ValueError, ET.ParseError, ZoneInfoNotFoundError, nzfetch.FetchError) as exc:
        code = 6
        if isinstance(exc, Invalid):
            code = 2
        elif isinstance(exc, ZoneInfoNotFoundError):
            code = 3
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        prefix = {4: "network error: ", 5: "network error: ", 6: "Cannot verify Age Pension limits: "}
        data = error_envelope(code, prefix.get(code, "") + str(exc), provenance(url, OWNER, licence=CREDIT),
                              retry_after=getattr(exc, "retry_after", None))

    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(CREDIT, m["source_url"])
        print("Age Pension {test} | page updated {latest_data} | retrieved {retrieved_at} | "
              "{returned} of {total_expected} limits in AUD".format(**m))
        print(m["notice"])
        if m["partial"]:
            print("Partial. Unknown", m["skipped"])
        for row in data["results"]:
            print("{schedule} | {situation} | {column} | {limit_aud}".format(**row),
                  "from " + row["effective"] if row["effective"] else "")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
