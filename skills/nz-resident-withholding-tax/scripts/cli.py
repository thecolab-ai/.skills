#!/usr/bin/env python3
"""Canonical Python CLI for nz-resident-withholding-tax."""
from __future__ import annotations

import argparse
import json
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from html import unescape
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

SOURCE_URL = "https://www.ird.govt.nz/income-tax/withholding-taxes/resident-withholding-tax-rwt/using-the-right-rwt-tax-rate"
PUBLISHER = "Inland Revenue"
LICENCE = "Crown copyright, CC BY 4.0"


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


NOTICE = ("NZ tax residents. Interest bands use total taxable income in NZD. "
          "The earlier table has no published start date. No personal rate selection.")
HEADERS = ["Your total taxable income", "Resident withholding tax (RWT) rate"]


def text(s):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", s)).split())


def band_table(title, markup):
    table = ET.fromstring(markup.replace("&nbsp;", " "))
    if ([e.tag for e in table] != ["caption", "thead", "tbody", "tbody"]
            or (table[0].text or "").strip() != title or len(table[1]) or len(table[2]) != 1
            or [e.text for e in table[2].findall("tr/th")] != HEADERS or len(table[3]) != 5):
        raise ValueError("Unexpected IRD table layout, heading or band count")
    rows = []
    previous = None
    for i, tr in enumerate(table[3]):
        if tr.tag != "tr" or len(tr) != 2 or any(e.tag != "td" or len(e) for e in tr):
            raise ValueError("Invalid income band row")
        band, rate = [(e.text or "").strip() for e in tr]
        amount = r"\$([1-9]\d{0,2}(?:,\d{3})*)"
        pattern = ("Up to " + amount if i == 0 else amount + " and over" if i == 4
                   else amount + " to " + amount)
        match = re.fullmatch(pattern, band)
        if not match or not re.fullmatch(r"[1-9]\d?(?:\.\d+)?%", rate):
            raise ValueError("Invalid income or RWT units")
        bounds = [int(s.replace(",", "")) for s in match.groups()]
        if (previous is not None and bounds[0] != previous + 1) or bounds[-1] < bounds[0]:
            raise ValueError("Discontinuous IRD income bands")
        previous = bounds[-1]
        rows.append(dict(taxable_income_nzd=band, rwt=rate))
    return dict(period=title, bands=rows)


def parse(page, today):
    if "</html>" not in page or page.count("<table") != 2 or 'rel="next"' in page:
        raise ValueError("Incomplete or changed IRD RWT page")
    stamp, = re.findall(r'<span class="ir-latest-date-value">([^<]+)</span>', page)
    updated = datetime.strptime(stamp, "%d %b %Y").date()
    if not 0 <= (today - updated).days <= 365:
        raise ValueError(f"Stale or future RWT update {updated}")
    schedules = re.findall(r'<h3>([^<]+)</h3>\s*(<table class="table-ird">.*?</table>)', page, re.S)
    if len(schedules) != 2 or not schedules[0][0].startswith("From ") or not schedules[1][0].startswith("Up to "):
        raise ValueError("Missing or changed RWT periods")
    start = datetime.strptime(schedules[0][0][5:], "%d %B %Y").date()
    end = datetime.strptime(schedules[1][0][6:], "%d %B %Y").date()
    if start != end + timedelta(days=1) or start > today:
        raise ValueError("Non-adjacent or future RWT periods")
    tables = [band_table(*schedule) for schedule in schedules]
    parts = re.findall(r"<h2>When you open an account</h2>(.*?)<h3>Companies</h3>(.*?)"
                       r"<h3>All others</h3>(.*?)<h3>From ", page, re.S)
    dividend = re.findall(r"<h2>Dividend Payments</h2>\s*<p>(.*?)</p>\s*"
                          r"<h2>Imputation credits</h2>\s*<p>(.*?)</p>", page, re.S)
    if len(parts) != 1 or len(dividend) != 1:
        raise ValueError("Missing interest or dividend conditions")
    no_number, companies, others = (text(s) for s in parts[0])
    dividends = [text(s) for s in dividend[0]]
    checks = [(no_number, "not given your IRD number"), (companies, "company status"),
              (companies, "testamentary trust"), (companies, "Māori authorities"),
              (companies, "do not choose a RWT rate"), (others, "do not choose a RWT rate"),
              (dividends[0], "RWT rate for dividend payments"), (dividends[1], "may offset the RWT")]
    rates = [no_number, companies, others, dividends[0]]
    if (any(phrase not in note for note, phrase in checks)
            or [s.count("%") for s in rates] != [1, 17, 6, 1]
            or any("%" in re.sub(r"(?<![.\d])[1-9]\d?(?:\.\d+)?%", "", s) for s in rates)):
        raise ValueError("Changed withholding rates or exceptions")
    return updated.isoformat(), [
        dict(section="All others", conditions=[no_number, others], tables=tables),
        dict(section="Companies and exceptions", conditions=[no_number, companies]),
        dict(section="Dividend payments", conditions=dividends),
    ]


def lookup(argv):
    parser = ArgumentParser(description="IRD resident withholding tax rates and thresholds", allow_abbrev=False)
    parser.add_argument("--json", action="store_true")
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
    try:
        parser.parse_args(argv)
        page = nzfetch.fetch_text(SOURCE_URL, timeout=15, max_bytes=1_000_000, allowed_hosts={"www.ird.govt.nz"})
        meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
        updated, rows = parse(page, datetime.now(NZ).date())
        meta.update(latest_data=updated, timezone="Pacific/Auckland", total=len(rows), returned=len(rows),
                    paging_complete=True, notice=NOTICE)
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
        print(f"{PUBLISHER} | {LICENCE} | updated {meta['latest_data']} NZ | {meta['total']} sections")
        print(NOTICE)
        for row in data["results"]:
            print("\n" + row["section"])
            for line in row["conditions"]:
                print(line)
            for table in row.get("tables", []):
                print(table["period"])
                for band in table["bands"]:
                    print("  ", band["taxable_income_nzd"], band["rwt"])
        print(f"{SOURCE_URL} retrieved {meta['retrieved_at']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
