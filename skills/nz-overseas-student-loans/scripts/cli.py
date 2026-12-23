#!/usr/bin/env python3
"""Canonical Python CLI for nz-overseas-student-loans."""
from __future__ import annotations

import argparse
import json
import re
import xml.etree.ElementTree as ET
from datetime import datetime
from html import unescape
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

SOURCE_URL = "https://www.ird.govt.nz/student-loans/living-overseas-with-a-student-loan/repaying-my-student-loan-when-i-live-overseas"
PUBLISHER = "Inland Revenue"
LICENCE = "Crown copyright, CC BY 4.0"


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


HEADINGS = ["Loan balance", "Amount to pay by 30 September", "Total amount to pay by 31 March"]
NOTICE = ("General NZD table only. Assessment dates may differ and a suspension may apply. "
          "Band labels share endpoints. Do not select a band from today's balance or add the columns.")


def text(fragment):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def parse(page, today):
    stamp, = re.findall(r'<span class="ir-latest-date-value">([^<]+)</span>', page)
    updated = datetime.strptime(stamp, "%d %b %Y").date()
    if not 0 <= (today - updated).days <= 365:
        raise ValueError(f"Stale or future IRD update {updated}")
    if page.count("<table") != 1 or 'rel="next"' in page:
        raise ValueError("Expected one overseas student loan table")
    sections = re.findall(
        r"<h2>Due dates and minimum repayments based on your student loan balance</h2>(.*?)"
        r"<h4>Student loan repayment amounts and their due dates for overseas-based customers.</h4>\s*"
        r'(<table class="table-ird">.*?</table>)', page, re.S)
    if len(sections) != 1:
        raise ValueError("Missing or ambiguous overseas repayment section")
    context, markup = sections[0]
    conditions = [text(s) for s in re.findall(r"<(?:p|li)>(.*?)</(?:p|li)>", context, re.S) if "<a " not in s]
    checks = ["assessment notice", "first become overseas-based", "Fees Free", "31 March each year",
              "may go up", "will not go down"]
    if len(conditions) != len(checks) or not all(a in b for a, b in zip(checks, conditions)):
        raise ValueError("Missing or changed IRD assessment conditions")
    table = ET.fromstring(markup.replace("&nbsp;", " "))
    headings = [(c.text or "").strip() for c in table.findall("./thead/tr/th")]
    if ([e.tag for e in table] != ["thead", "tbody"] or headings != HEADINGS
            or len(table[0]) != 1 or len(table[1]) != 6):
        raise ValueError("Changed repayment headers or band count")
    rows = []
    previous = None
    for i, row in enumerate(table[1]):
        if row.tag != "tr" or len(row) != 3 or any(
                c.tag != "td" or len(c) or c.get("headers") != f"table_heading_{j}" for j, c in enumerate(row)):
            raise ValueError("Changed repayment cells")
        band, september, march = [(c.text or "").strip() for c in row]
        money = r"\$[1-9]\d{0,2}(?:,\d{3})*"
        if i == 0:
            if (not re.fullmatch("less than " + money, band)
                    or september != "Half your total loan balance."
                    or march != "The remaining half of your total loan balance as at 1 April the previous year."):
                raise ValueError("Changed low balance rule")
        else:
            if not all(re.fullmatch(money, v) for v in (september, march)):
                raise ValueError("Invalid repayment amount")
            if i == 5:
                if band != "over " + previous:
                    raise ValueError("Unexpected final band")
            else:
                lower, _, upper = band.partition(" to ")
                if (lower != previous or not re.fullmatch(money, upper)
                        or int(upper[1:].replace(",", "")) <= int(previous[1:].replace(",", ""))):
                    raise ValueError("Invalid or discontinuous balance range")
        previous = band.split()[-1]
        rows.append(dict(loan_balance=band, by_30_september=september, total_by_31_march=march))
    return updated.isoformat(), conditions, rows


def lookup(argv):
    parser = ArgumentParser(description="IRD overseas student loan repayment table", allow_abbrev=False)
    parser.add_argument("--json", action="store_true")
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
    try:
        parser.parse_args(argv)
        page = nzfetch.fetch_text(SOURCE_URL, timeout=12, max_bytes=1_000_000, allowed_hosts={"www.ird.govt.nz"})
        meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
        updated, conditions, rows = parse(page, datetime.now(NZ).date())
        meta.update(latest_data=updated, timezone="Pacific/Auckland", currency="NZD",
                    total=len(rows), returned=len(rows), paging_complete=True, headings=HEADINGS,
                    conditions=conditions, notice=NOTICE)
        return result_envelope(rows, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, ET.ParseError) as exc:
        return error_envelope(6, str(exc), meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"Overseas student loans | {meta['total']} bands | NZD | Pacific/Auckland")
        print(NOTICE)
        print(" | ".join(HEADINGS))
        for row in data["results"]:
            print(" | ".join(row.values()))
        for note in meta["conditions"]:
            print("-", note)
        print(f"{PUBLISHER} ({LICENCE}) updated {meta['latest_data']}")
        print(f"{SOURCE_URL} retrieved {meta['retrieved_at']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
