#!/usr/bin/env python3
"""Read VicRoads driver licence fees and car test tables."""
import argparse
import html
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "www.vicroads.vic.gov.au"
URLS = {"full": f"https://{HOST}/licences/licence-fees/driver-licence-fees",
        "learner": f"https://{HOST}/ls-and-ps/ls-ps-fees"}
OWNER = "VicRoads"
LICENCE = "© VicRoads. Personal or non-commercial use only. No charging third parties."
TITLES = ["New licences", "Renewals and reissues"]
SCHEME = "Free Licence Scheme for eligible drivers under 25"
EXPECTED = {
    "full": [["Full licence"], [SCHEME, "Full licence reissue* or renewal"],
             ["Licence replacement", "Variation or endorsement"]],
    "learner": [["Learner permit (Ls)", "Probationary P1", "Probationary P2"],
                ["Learner permit reissue", "Probationary P1 or P2 reissue** or renewal", SCHEME]],
}
TESTS = ["Car Learner Permit Test - online", "Car Learner Permit Test - in person",
         "Hazard Perception Test - online", "Hazard Perception Test - in person", "Car practical driving test"]
NOTE = ("Published AUD amounts only. Effective dates unknown. Discounts or additional fees may apply. "
        "Do not add a total to its components. Eligibility and personal charges unknown.")
TABLE = r"<table\b.*?</table>"


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def require(condition):
    if not condition:
        raise ValueError("incomplete or changed fee tables or conditions")


def table_rows(body, title, labels=None):
    rows = re.findall(r"<tr>(.*?)</tr>", body, re.S)
    headers = [clean(s) for s in re.findall(r"<th\b[^>]*>(.*?)</th>", rows[0], re.S)] if rows else []
    require(headers == (["Type", "Amount"] if labels else ["Test", "Requirements", "Amount"]))
    require(len(rows) == body.count("<tr") and "colspan" not in body)
    result = []
    remaining = 0
    tests = []
    for row in rows[1:]:
        cells = re.findall(r"<td([^>]*)>(.*?)</td>", row, re.S)
        values = [clean(c) for _, c in cells]
        require(values and all(values) and clean(row) == " ".join(values))
        requirement = None
        if labels:
            require(len(values) == 2 and "rowspan" not in row)
            label, amount = values
            require(len(result) < len(labels))
            expected = labels[len(result)]
            if expected == "Variation or endorsement":
                require(label.startswith(expected) and "synchromesh" in label)
            else:
                require(label == expected)
        else:
            if not remaining:
                require(len(values) == 3)
                label = values.pop(0)
                tests.append(label)
                remaining = 2 if label.endswith(" - online") else 3
                require(cells[0][0].strip() == f'rowspan="{remaining}"')
            require(len(values) == 2 and all("rowspan" not in a for a, _ in cells[-2:]))
            requirement, amount = values
            if label.endswith(" - online"):
                require(requirement == ("Online test - first attempt" if remaining == 2 else "Online test - further attempts"))
            else:
                require(requirement in {3: ("Practical test", "In-person test"),
                                        2: ("Appointment", "Appointment fee"), 1: ("Total",)}[remaining])
            remaining -= 1
        require(re.fullmatch(r"Free\*?|\$\d+\.\d{2}|\d+ years: \$\d+\.\d{2} \d+ years: \$\d+\.\d{2}", amount))
        if "Full licence" in label or "P1 or P2" in label:
            require(amount.count("years:") == 2)
        result.append(dict(section=title, item=label, requirement=requirement, amount=amount))
    require(len(result) == len(labels) if labels else tests == TESTS and remaining == 0)
    return result


def discount_note(page):
    paragraphs = (clean(p) for p in re.findall(r"<p\b[^>]*>(.*?)</p>", page, re.S))
    note, = (p for p in paragraphs if p.startswith("If you had no demerit points"))
    require("discount on your next renewal." in note and "all ages" in note
            and "car, motorcycle or heavy vehicle licences" in note)
    return note


def parse(page, kind, now):
    require("</html>" in page and 'rel="next"' not in page and page.count("<table") == 3)
    visible = clean(page)
    notes, stamps, tables = [], [], []
    for encoded in re.findall(r'data-cmp-data-layer="([^"]+)"', page):
        if "xdm:text" not in encoded:
            continue
        component, = json.loads(html.unescape(encoded)).values()
        body = component["xdm:text"]
        if not any(term in body for term in ("<table", "$", "A reissue is")):
            continue
        require(clean(body) in visible)
        tables.extend(re.findall(TABLE, body, re.S))
        if "<table" in body or "$" in body:
            stamp = component["repo:modifyDate"]
            modified = datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
            require(modified <= now)
            stamps.append(stamp)
        notes.append(clean(re.sub(TABLE, " ", body, flags=re.S)))
    require(len(tables) == 3 and [clean(t) for t in tables] == [clean(t) for t in re.findall(TABLE, page, re.S)])
    context = " ".join(notes)
    require("A reissue is" in context and "re-tested" in context)
    titles = TITLES + ["Fees for replacing or changing your licence" if kind == "full" else "Car licence tests"]
    rows = []
    for index, labels in enumerate(EXPECTED[kind]):
        require(titles[index] in clean(tables[index]) or titles[index] in context)
        rows.extend(table_rows(tables[index], titles[index], labels))
    if kind == "learner":
        require("issue fee is waived" in context and "cancel your test" in context and titles[2] in clean(tables[2]))
        rows.extend(table_rows(tables[2], titles[2]))
    else:
        require("practical driving test" in context and "pay a reissue fee" in context)
        fee, = re.findall(r"(\$\d+\.\d{2}) appointment fee to verify your licence", context)
        rows.append(dict(section="Interstate or overseas conversion", item="Verification appointment",
                         amount=fee, requirement=None))
        notes.append(discount_note(page))
    return stamps, notes, rows


def lookup(kind):
    url = URLS[kind]
    page = nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=18, max_bytes=1_000_000)
    now = datetime.now(timezone.utc)
    stamps, notes, rows = parse(page, kind, now)
    meta = provenance(url, OWNER, licence=LICENCE, latest_data=max(stamps))
    meta.update(total=len(rows), paging_complete=True, warning=NOTE, effective_date=None, currency="AUD",
                conditions=notes, fee_block_edits=stamps)
    if (now - datetime.fromisoformat(min(stamps).replace("Z", "+00:00"))).days > 400:
        meta["warning"] += " Stale fee block. Current charges unknown."
    return result_envelope(rows, meta)


def display(result):
    m = result["meta"]
    print(OWNER, "| all", m["total"], "rows |", m["warning"])
    for r in result["results"]:
        print(r["section"], r["item"], r["requirement"] or "—", r["amount"], sep=" | ")
    print(*m["conditions"], LICENCE, sep="\n")
    print("Fee block edits", *m["fee_block_edits"], "| retrieved", m["retrieved_at"], m["source_url"])


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("section", choices=URLS)
    parser.add_argument("--json", action="store_true")
    retry = None
    section = "full"
    try:
        section = parser.parse_args(argv).section
        data = lookup(section)
        if "--json" in argv:
            print(json.dumps(data, ensure_ascii=False))
        else:
            display(data)
        return 0
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code, message, retry = 4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}", exc.retry_after
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
        code, message = 6, f"cannot verify VicRoads fees: {exc}"
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(URLS[section], OWNER), retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
