#!/usr/bin/env python3
"""Read NSW liquor licence application fees by form or description."""
import argparse
from collections import Counter
from datetime import date, datetime
from html import unescape
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

URL = ("https://www.nsw.gov.au/business-and-economy/liquor-and-gaming/liquor-licensing/"
       "apply-manage/fees/fee-schedule")
OWNER = "NSW Government"
CREDIT = "© State of New South Wales. For current information go to www.nsw.gov.au. CC BY 4.0, reformatted."
SECTIONS = {
    "new": ("New licences and licence removals", ["Licence type", "Form ID"]),
    "limited": ("Limited licences", ["Licence type", "Form ID"]),
    "transfers": ("Liquor licence transfers", ["Description", "Form ID", "Licence type"]),
    "extended": ("Extended trading authorisations", ["Description", "Form ID", "Authorisation type"]),
    "conditions": ("Change licence conditions", ["Description", "Form ID", "Application type"]),
    "amend": ("Amending your licence", ["Application", "Form ID"]),
    "manager": ("Approved manager", ["Application", "Form ID"]),
    "exemptions": ("Exceptions and exemptions", ["Exception or exemption", "Form ID"]),
    "authorisations": ("Other authorisations", ["", "Authorisations", "Form ID"]),
    "other": ("Other applications/miscellaneous", ["Description", "Application", "Form ID"]),
}
FORM = r"(?:APP[0-9]{3,4}|AM[0-9]{4}[A-Z]?)\*?"
MONEY = r"\$(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]{2})?\*?"


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(raw):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", raw)).split())


def damaged(raw):
    return "\ufffd" in unescape(raw) or re.search(r"<(?:s|del|strike)\b|line-through", raw, re.I)


def table_rows(body, width):
    """Expand only leading label spans. Never carry a dollar amount forward."""
    rows = re.findall(r"<tr>(.*?)</tr>", body, re.S)
    if not rows or len(rows) != body.count("<tr") or len(rows) != body.count("</tr>"):
        raise ValueError("incomplete fee rows")
    carried, remaining = [], 0
    for pos, raw in enumerate(rows, 1):
        cells = re.findall(r'<td(?: rowspan="([0-9]+)")?>(.*?)</td>', raw, re.S)
        spans = [i for i, (n, _) in enumerate(cells) if n]
        values = [value for _, value in cells]
        if remaining:
            if spans or len(values) >= width:
                raise ValueError("overlapping groups in fee table")
            values = carried + values
            remaining -= 1
        elif spans:
            lengths = {int(n) for n, _ in cells if n}
            if (spans not in ([0], [0, 1]) or len(lengths) != 1 or min(lengths) < 2
                    or width != 6):
                raise ValueError("unverified merged headings")
            remaining = lengths.pop() - 1
            carried = values[:len(spans)]
        if len(cells) != raw.count("<td") or len(cells) != raw.count("</td>"):
            values = []
        yield pos, values
    if remaining:
        raise ValueError("truncated group in fee table")


def fees(table, key, skipped):
    title, labels = SECTIONS[key]
    header, body = table.split("<tbody>")
    prices = ["Licensing Fee" if key == "conditions" else "Licensing fee",
              "Processing fee" if key == "limited" else "Processing fee #", "Total application fee"]
    headings = [clean(s) for s in re.findall(r"<th>(.*?)</th>", header, re.S)]
    if damaged(header) or headings != labels + prices or "</tbody>" not in body:
        raise ValueError(f"unverified {key} fee columns")
    prepared = []
    for pos, raw in table_rows(body, len(headings)):
        fields = ["\n".join(filter(None, map(clean, re.split(r"<br\s*/?>|</p>|</li>", s)))) for s in raw]
        names = tuple(fields[:len(labels)])
        prepared.append((pos, names, fields[len(labels):], any(damaged(s) for s in raw)))
    counts = Counter(names for _, names, _, _ in prepared)
    preceding = None
    for pos, names, amounts, broken in prepared:
        context = dict(zip([n or "Group" for n in labels], names))
        form = context.get("Form ID", "")
        late = any(s.endswith("Late fee") for s in names)
        valid_form = (form in ("", "-") if late else
                      bool(re.fullmatch(FORM + r"(?:(?: / | )" + FORM + r")*", " ".join(form.split()))))
        exception = context.get("Authorisation type") == "In any other case"
        qualification = preceding if exception and form == "AM0020M" else None
        preceding = None
        if (broken or (exception and not qualification) or not valid_form or counts[names] > 1 or len(amounts) != 3
                or any(not v or "$" in v for k, v in context.items() if k != "Form ID")
                or not all(re.fullmatch(MONEY, v) or (key == "other" and i and v == "Same as application fee")
                           for i, v in enumerate(amounts))):
            skipped.append(f"{key} row {pos}: {' | '.join(names)[:140] or 'unlabelled'}")
            continue
        if late:
            context["Form ID"] = None
        if form == "AM0020M" and not exception:
            preceding = context.get("Authorisation type")
        if qualification:
            context["Preceding case excluded"] = qualification
        yield dict(category=key, section=title, application=context, fees=dict(zip(prices, amounts)))


def parse(page, today):
    if (not page.rstrip().endswith("</html>") or re.search(r"""rel=['"]next""", page, re.I)
            or re.findall(r'<link rel="canonical" href="([^"]+)"', page) != [URL]):
        raise ValueError("unexpected, incomplete or paged schedule")
    stamp, = re.findall(r'"dateModified":\s*"([^"]+)"', page)
    main, = re.findall(r"<main\b[^>]*>(.*?)</main>", page, re.S)
    parts = re.split(r"(<table\b.*?</table>)", main, flags=re.S)
    if main.count("<table") != len(SECTIONS) or len(parts) != 2 * len(SECTIONS) + 1:
        raise ValueError("missing or unexpected fee table")
    effective, = re.findall(r"The liquor fee schedule is effective at (\d+ \w+ 20\d\d)\.", clean(parts[0]))
    day = datetime.strptime(effective, "%d %B %Y").date()
    if day > today or date.fromisoformat(stamp) > today:
        raise ValueError("future schedule or page date")
    symbols, = re.findall(r"<h4>Meaning of symbols</h4><p>(.*?)</p>", parts[0], re.S)
    notes = [clean(s) for s in re.split(r"<br\s*/?>", symbols)]
    if (len(notes) != 3 or not all(s.startswith(mark) and word in s
                                    for s, mark, word in zip(notes, "+#*", ("GST", "non-refundable", "CPI")))):
        raise ValueError("missing fee conditions")
    rows, skipped = [], []
    for key, before, table in zip(SECTIONS, parts[:-1:2], parts[1::2], strict=True):
        title, = re.findall(r'<div class="nsw-accordion__title[^"]*">([^<]+)</div>', before)
        if damaged(before) or clean(title) != SECTIONS[key][0]:
            raise ValueError("unverified application heading or conditions")
        rows.extend(fees(table, key, skipped))
    if not rows:
        raise ValueError("no readable fees")
    warning = "Application schedule only. Fees subject to change. Annual charges and individual eligibility unknown."
    if (today - day).days > 365:
        warning += " Effective date over a year old. Current fees unknown."
    return rows, dict(latest_data=day.isoformat(), page_modified=stamp, terms=notes, warning=warning,
                      partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("category", choices=SECTIONS, nargs="?", help="omit for the full schedule")
    parser.add_argument("--match", help="part of a form ID or application description")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = (args.match or "").casefold().strip()
        if args.match is not None and not term:
            raise Invalid("Enter a non-blank search")
        page = nzfetch.fetch_text(URL, allowed_hosts={"www.nsw.gov.au"}, timeout=15, max_bytes=500000)
        results, details = parse(page, datetime.now(ZoneInfo("Australia/Sydney")).date())
        rows = [r for r in results if (not args.category or r["category"] == args.category)
                and term in " ".join(v for v in r["application"].values() if v).casefold()]
        meta = provenance(URL, OWNER, licence=CREDIT)
        meta.update(**details, currency="AUD", timezone="Australia/Sydney", paging_complete=True,
                    total=len(results) + details["skipped_count"], returned=len(rows))
        if not rows:
            return error_envelope(6 if details["partial"] else 2, "No verified matching fees.", meta)
        return result_envelope(rows, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except ZoneInfoNotFoundError:
        code, message = 3, "Missing Australia/Sydney time zone"
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        code, message = 6, f"Cannot verify liquor fees: {exc}"
    return error_envelope(code, message, provenance(URL, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], *m.get("skipped", []), file=sys.stderr)
    else:
        print(OWNER, URL, CREDIT)
        print("{returned}/{total} | AUD | effective {latest_data} NSW | retrieved {retrieved_at}".format(**m))
        print(m["warning"], *m["terms"], sep="\n")
        if m["partial"]:
            print("Partial, skipped", m["skipped_count"], *m["skipped"])
        for row in data["results"]:
            print(row["section"], *(f"{name} {value or 'unknown'}" for name, value in
                                    {**row["application"], **row["fees"]}.items()), sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
