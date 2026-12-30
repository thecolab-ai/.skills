#!/usr/bin/env python3
"""Read the NZ driver licence fee tables in Work and Income's MAP guide."""
import argparse
from collections import Counter
from datetime import date, datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

ROOT = "https://map.workandincome.govt.nz/map/income-support/extra-help/recoverable-assistance-payment/"
FEES = ROOT + "maximum-amount-payable-01.html"
TESTS = ROOT + "new-driver-licences-01.html"
OWNER = "Ministry of Social Development"
LICENCE = "© Crown, Ministry of Social Development, CC BY 4.0"
HEADINGS = {
    "new": "Current fees for new driver licences are:",
    "resit": "Current re-sit fees for new driver licences are:",
    "reschedule": "Current fee for rescheduling a driver licence test is:",
}
STAGES = ("Learner licence costs", "Restricted licence costs", "Full licence costs")
LIMIT = "The maximum amount of any Recoverable Assistance Payment for driver licence fees must not be more than the actual fee payable."
NOTE = ("Work and Income guide only. Page modification dates are not effective dates. "
        "No determination of actual charges, rescheduling conditions or assistance eligibility.")


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def option(value):
    """Compare fixed option names without accents, quotes, spaces or hyphens."""
    return "".join(c for c in unicodedata.normalize("NFKD", value).casefold()
                   if not unicodedata.combining(c) and not c.isspace()
                   and c not in "\"'‘’“”‐‑‒–—―−-")


def text(markup):
    if re.search(r"<(?:del|s|strike|template)\b|<[^>]+(?:\shidden\b|line-through|display\s*:\s*none"
                 r"""|visibility\s*:\s*hidden|aria-hidden\s*=\s*['"]?true)""", markup, re.I):
        raise ValueError("Hidden or withdrawn fee information")
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def modified(page, today):
    values = re.findall(r'<meta name="DC[.]Date[.]modified" content="([^"]+)"', page)
    if len(values) != 1 or not page.strip().endswith("</html>"):
        raise ValueError("Missing or incomplete dated MAP page")
    stamp = date.fromisoformat(values[0])
    if stamp > today:
        raise ValueError("MAP page date is in the future")
    return stamp.isoformat()


def grid(table):
    """Expand vertical spans in either the stage or the class column."""
    rows = re.findall(r"<tr>(.*?)</tr>", table, re.S)
    if not rows or len(rows) != table.count("<tr") or len(rows) != table.count("</tr>"):
        raise ValueError("Missing or broken fee row")
    if table.count("<td") != sum(row.count("<td") for row in rows):
        raise ValueError("Fee cell outside a row")
    pending = {}
    expanded = []
    for row in rows:
        cells = re.findall(r"<td\b([^>]*)>(.*?)</td>", row, re.S)
        if len(cells) != row.count("<td") or len(cells) != row.count("</td>"):
            raise ValueError("Unbalanced fee cells")
        values = []
        for col in range(3):
            if col in pending:
                value, span = pending.pop(col)
            elif cells:
                attrs, content = cells.pop(0)
                attr = re.fullmatch(r' (?:rowspan="([1-9])" )?valign="top"', attrs)
                if not attr and expanded and col == 2 and not re.search(r"(?:row|col)span", attrs, re.I):
                    # A standalone cost cell with unfamiliar markup cannot shift later rows.
                    values.append(None)
                    continue
                if not attr:
                    raise ValueError("Unexpected fee cell layout")
                span = int(attr[1] or "1")
                try:
                    value = text(content)
                except ValueError:
                    value = None  # Withdrawn cell, including all rows it spans.
            elif col == 2 and expanded:
                value, span = None, 1
            else:
                raise ValueError("Incomplete fee row")
            values.append(value)
            if span > 1:
                if col == 2:
                    raise ValueError("Shared price cell")
                pending[col] = (value, span - 1)
        if cells:
            raise ValueError("Extra fee column")
        expanded.append(values)
    if pending or expanded[0] not in (["", "Licence Class", "Cost"], ["", "Licence class", "Cost"]):
        raise ValueError("Broken spans or changed licence fee columns")
    return expanded[1:]


def parse_fees(page):
    body = re.search(r"<h1>Maximum amount payable</h1>(.*?)<h2>For more information see:", page, re.S)
    tables = re.findall(r"<table>(.*?)</table>", page, re.S)
    if not body or len(tables) != len(HEADINGS) or page.count("<table") != len(tables):
        raise ValueError("Expected new, re-sit and rescheduling tables")
    expected = {
        "new": [(stage, label) for stage, groups in zip(STAGES, (
            ("Class 1", "Classes 2, 3 or 5", "Class 4", "Class 6"),
            ("Class 1", "Class 6"),
            ("Class 1", "Classes 2, 3, 4 or 5", "Class 6"),
        )) for label in groups],
        "resit": [(stage, "Class 1") for stage in STAGES],
        "reschedule": [("All licence types", "All class types")],
    }
    output, skipped = [], []
    # Validate the surrounding conditions separately from individual cell values.
    if body[1].count("<td") != sum(table.count("<td") for table in tables):
        raise ValueError("Fee cell outside a table")
    surrounding = re.sub(r"<td\b[^>]*>.*?</td>", "", body[1], flags=re.S).replace("<table>", " [table] ")
    if text(surrounding) != " ".join([LIMIT, *(h + " [table]" for h in HEADINGS.values())]):
        raise ValueError("Fee headings, order or surrounding conditions changed")
    for kind, table in zip(HEADINGS, tables):
        rows = grid(table)
        if len(rows) != len(expected[kind]):
            raise ValueError(f"Changed {kind} rows")
        # Count overlapping class claims before dropping any mislabelled row.
        claims = Counter()
        labelled = []
        for stage, group, price in rows:
            # The first re-sit label is printed as "Leaner". Preserve that wording in output.
            label = STAGES[0] if kind == "resit" and stage == "Leaner licence costs" else stage
            classes = list(range(1, 7)) if group == "All class types" else [
                int(c) for c in re.findall(r"\b[1-6]\b", group or "")]
            claims.update((label, c) for c in classes)
            labelled.append((stage, label, group, price, classes))
        for (stage, label, group, price, classes), pair in zip(labelled, expected[kind]):
            if ((label, group) != pair or any(claims[label, c] > 1 for c in classes)
                    or not re.fullmatch(r"\$[1-9]\d*\.\d{2}", price or "")):
                skipped.append(f"{kind} | expected {pair[0]} | {pair[1]}")
                continue
            output.append(dict(fee=kind, stage=stage, class_label=group, classes=classes, cost_nzd=price[1:]))
    return output, skipped


def parse_conditions(page):
    body = re.search(r"<h1>New Driver Licences</h1>.*?cover the costs of the:</p>(.*?)</ul>\s*<p>(.*?)</p>", page, re.S)
    if not body:
        raise ValueError("No re-sit conditions")
    rules = [text(x) for x in re.findall(r"<li>(.*?)</li>", body[1], re.S)]
    note = text(body[2])
    if (len(rules) != 2 or " ".join(rules) != text(body[1]) or "initial test" not in rules[0]
            or "re-sit" not in rules[1] or "Class 1" not in note or "re-sit fee" not in note):
        raise ValueError("Unrecognised re-sit fee terms")
    return [" ".join(rules), note]


def read_page(url):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={"map.workandincome.govt.nz"}, timeout=10, max_bytes=500_000,
        expect_json=False)
    expected, target = urlsplit(url), urlsplit(final)
    if (target.scheme != "https" or target.netloc.lower().removesuffix(":443") != expected.netloc
            or target.path.removesuffix("/") != expected.path.removesuffix("/") or target.query):
        raise ValueError("Redirect changed the requested page")
    return body.decode("utf-8")


def read(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--fee", type=option, choices=HEADINGS)
    parser.add_argument("--stage", type=option, choices=("learner", "restricted", "full"),
                        help="Licence stage, including any all-stage fee")
    parser.add_argument("--class", dest="number", type=int, choices=range(1, 7))
    parser.add_argument("--json", action="store_true")
    url = FEES

    try:
        args = parser.parse_args(argv)
        today = datetime.now(NZ).date()
        page = read_page(url)
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=modified(page, today))
        rows, skipped = parse_fees(page)
        url = TESTS
        page = read_page(url)
        context = provenance(url, OWNER, licence=LICENCE, latest_data=modified(page, today))
        context["rules"] = parse_conditions(page)
        selected = [r for r in rows if (not args.fee or args.fee == r["fee"])
                    and (not args.number or args.number in r["classes"])
                    and (not args.stage or r["fee"] == "reschedule"
                         or r["stage"].replace("Leaner", "Learner").lower().startswith(args.stage))]
        meta.update(currency="NZD", time_zone="Pacific/Auckland", total=len(rows)+len(skipped), returned=len(selected),
                    skipped_count=len(skipped), skipped=skipped, partial=bool(skipped),
                    paging_complete=True, payment_limit=LIMIT, test_conditions=context, note=NOTE)
        if skipped and not selected:
            return error_envelope(6, "Incomplete schedule. No matching fee could be verified.", meta)
        if (today - date.fromisoformat(meta["latest_data"])).days > 180:
            meta["note"] += " Stale fee page. Current charges unknown."
        if (today - date.fromisoformat(context["latest_data"])).days > 730:
            meta["note"] += " Stale guidance. Current conditions unknown."
        if not selected:
            meta["note"] += " No listed fee for this combination. Cost unknown."
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              provenance(url, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify MSD licence schedule: {exc}", provenance(url, OWNER))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = read(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        context = m["test_conditions"]
        print(f"NZ driver licence fees | NZD | {m['returned']} of {m['total']} rows | {LICENCE}")
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        for row in data["results"]:
            print(row["fee"], row["stage"], row["class_label"], "$" + row["cost_nzd"], sep=" | ")
        print(m["note"], m["payment_limit"], *context["rules"], sep="\n")
        for p in (m, context):
            print(f"{p['source_url']} | modified {p['latest_data']} | retrieved {p['retrieved_at']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
