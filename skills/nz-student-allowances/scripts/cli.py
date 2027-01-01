#!/usr/bin/env python3
"""Read StudyLink's 1 April 2026 weekly rates, preserving household qualifiers."""
import argparse
from decimal import Decimal
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "www.studylink.govt.nz"
URL = f"https://{HOST}/about-studylink/news/2026/changes-to-payments-from-1-april-2026.html"
OWNER = "Ministry of Social Development"
NOTICE = ("Dated adjustment only. Later rates, eligibility, individual amounts and personal payment dates unknown. "
          "Keep all income bands, 'each' and 'up to' qualifiers. Loan living costs are borrowing.")
GROUPS = {
    "single": ("Single student with no dependent children", 5),
    "single-parent": ("Single student with dependent children", 1),
    "couple-earning": ("Couple with income between $569.40 and $1185.75 combined per week", 6),
    "couple-under": ("Couple with no dependent children, income under $569.40 per week", 3),
    "couple-under-children": ("Couple with dependent children, income under $569.40 per week", 4),
}


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def amount(value):
    if not re.fullmatch(r"\$[1-9]\d*\.\d{2}", value):
        raise ValueError("Invalid weekly NZD rate")
    return value[1:]


def table(markup):
    rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", markup, re.S)
    if len(rows) != markup.count("<tr") or re.search(r"rowspan|colspan", markup):
        raise ValueError("Changed rate table structure")
    for row in rows:
        cells = [clean(cell) for cell in re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", row, re.S)]
        # A stray annotation makes this row unsafe to quote.
        yield cells if clean(row) == " ".join(x for x in cells if x) else cells[:1]


def payment_weeks(intro):
    sections = re.findall(r"<h2\b[^>]*>(.*?)</h2>(.*?)(?=<h2\b|$)", intro, re.S)
    bodies = [body for title, body in sections if plain(clean(title)) == "when youll get the increase"]
    if len(bodies) != 1:
        return []
    weeks = [clean(x) for x in re.findall(r"<li\b[^>]*>(.*?)</li>", bodies[0], re.S)]
    dates = ("30 March", "6 April", "13 April")
    if len(weeks) != 3 or any("\ufffd" in text or not text.startswith(f"In the week of {date}, ")
                              for text, date in zip(weeks, dates)):
        return []
    # A truncated second bullet can still have the right date but omit early payment.
    if not re.search(r"\bTuesday\b.*\b3 April\b.*\bEaster\b", weeks[1]):
        return []
    return weeks


def parse(page, meta=None):
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.I | re.S)
    if ("</html>" not in page or "18 March 2026" not in page
            or re.search(r'rel="next"|>Load more<', page, re.I)):
        raise ValueError("Missing or incomplete 18 March 2026 announcement")
    main, = re.findall(r"<main\b[^>]*>(.*?)</main>", page, re.S)
    intro, rates = main.split("New rates from 1 April 2026</h2>")
    headings = [clean(h) for h in re.findall(r"<h2\b[^>]*>(.*?)</h2>", rates, re.S)]
    if headings != ["Student Allowance", "Student Loan"] or rates.count("<table") != 2:
        raise ValueError("Unrecognised rate sections")
    allowances, loan = re.findall(r"<table\b[^>]*>(.*?)</table>", rates, re.S)
    header, *rows = table(allowances)
    if header != ["Category", 'Net weekly allowance (after tax at "M")', "Gross weekly allowance"]:
        raise ValueError("Unexpected allowance units or columns")
    results, skipped = [], []
    for key, (title, count) in GROUPS.items():
        if not rows or rows.pop(0) != [title, "", ""]:
            raise ValueError("Changed household or income band")
        if len(rows) < count:
            raise ValueError("Missing allowance rates")
        group, rows = rows[:count], rows[count:]
        categories = [plain(row[0]) for row in group if row]
        for position, row in enumerate(group, 1):
            category = row[0] if row and row[0] else f"{title}, row {position}"
            try:
                if len(row) != 3 or not plain(row[0]) or "\ufffd" in category or categories.count(plain(category)) > 1:
                    raise ValueError("Ambiguous allowance row")
                net, gross = amount(row[1]), amount(row[2])
                if Decimal(net) > Decimal(gross):
                    raise ValueError("Net exceeds gross")
                results.append(dict(group=key, household=title, category=category, net_at_m=net, gross=gross))
            except ValueError as exc:
                skipped.append(dict(group=key, position=position, category=category, reason=str(exc)))
    if rows:
        raise ValueError("Extra allowance rows")
    loan_row, = table(loan)
    label = "Student Loan living cost component"
    try:
        if len(loan_row) != 2 or loan_row[0] != label or not loan_row[1].endswith(" maximum a week"):
            raise ValueError("Unverified loan amount or period")
        results.append(dict(group="loan", category=label, maximum=amount(loan_row[1].removesuffix(" maximum a week"))))
    except ValueError as exc:
        skipped.append(dict(group="loan", position=1, category=label, reason=str(exc)))
    if meta is not None:
        meta.update(partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                    payment_transition=payment_weeks(intro))
    return results


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--group", type=lambda value: plain(value).replace(" ", "-"),
                        choices=[*GROUPS, "loan"])
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        raw, _, final = nzfetch.fetch_bytes(URL, allowed_hosts=[HOST], timeout=15, max_bytes=1500000)
        if final != URL:
            raise ValueError("Redirect changed the requested page")
        page = raw.decode("utf-8")
        meta = provenance(URL, OWNER, licence="© Crown via MSD, CC BY 4.0. Filtered and reformatted.",
                          latest_data="2026-04-01")
        rows = parse(page, meta)
        selected = [r for r in rows if not args.group or r["group"] == args.group]
        meta.update(published="2026-03-18", effective_from="2026-04-01", timezone="Pacific/Auckland",
                    unit="NZD per week", net_basis="After tax at M",
                    listed=len(rows) + meta["skipped_count"], returned=len(selected),
                    total=len(selected), paging_complete=True, notice=NOTICE)
        if not selected:
            return error_envelope(6, "No verified rates in the requested group", meta)
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Could not verify StudyLink rates ({exc})", provenance(URL, OWNER))


def main(argv):
    data = run(argv)
    meta = data["meta"]
    if meta.get("partial") and "--json" not in argv:
        print("Skipped", meta["skipped_count"], "rates:", meta["skipped"], file=sys.stderr)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, meta["retrieved_at"], file=sys.stderr)
    else:
        print("StudyLink published", meta["published"], "from", meta["effective_from"], "NZD per week",
              meta["total"], "of", meta["listed"], "rows")
        print(NOTICE)
        for row in data["results"]:
            if row["group"] == "loan":
                print(row["category"], "maximum", row["maximum"])
            else:
                print("Student Allowance", row["household"], "|", row["category"],
                      "| net after tax at M", row["net_at_m"], "| gross", row["gross"])
        if meta["payment_transition"]:
            print("StudyLink payment transition (2026)", *meta["payment_transition"], sep="\n")
        print(OWNER, meta["licence"], URL, "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
