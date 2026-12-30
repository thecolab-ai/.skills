#!/usr/bin/env python3
"""Canonical Python CLI for nz-resident-withholding-tax."""
from __future__ import annotations

import argparse
import html
import json
import re
import unicodedata
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit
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
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", s)).split())


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def joint_accounts(page):
    # Keep the published conditions separate from the worked rate examples.
    block = re.search(r"<h2>Investment income across joint accounts</h2>(.*?)<h2>", page, re.S)
    if not block:
        return []
    paragraphs = [text(p) for p in re.findall(r"<p>(.*?)</p>", block[1], re.S)]
    notes = []
    for paragraph in paragraphs:
        if plain(paragraph).startswith(("income reported for joint investments", "if a resident and a non resident")):
            notes.append(paragraph)
        elif plain(paragraph).startswith("if you have a joint account"):
            notes.append(paragraph.split(". ", 1)[0].rstrip(".") + ".")
    return notes


def band_table(title, markup, skipped):
    table = ET.fromstring(markup.replace("&nbsp;", " "))
    if ([e.tag for e in table] != ["caption", "thead", "tbody", "tbody"]
            or (table[0].text or "").strip() != title or len(table[1]) or len(table[2]) != 1
            or [e.text for e in table[2].findall("tr/th")] != HEADERS or len(table[3]) != 5):
        raise ValueError("Unexpected IRD table layout, heading or band count")
    rows = []
    ranges = []
    invalid = set()
    for i, tr in enumerate(table[3]):
        band = text("".join(tr[0].itertext())) if len(tr) else ""
        rate = (tr[1].text or "").strip() if len(tr) == 2 else ""
        rows.append(dict(taxable_income_nzd=band, rwt=rate))
        amount = r"\$([1-9]\d{0,2}(?:,\d{3})*)"
        pattern = ("Up to " + amount if i == 0 else amount + " and over" if i == 4
                   else amount + " to " + amount)
        match = re.fullmatch(pattern, band)
        if (tr.tag != "tr" or len(tr) != 2 or any(e.tag != "td" or len(e) for e in tr)
                or not re.fullmatch(r"[1-9]\d?(?:\.\d+)?%", rate)):
            invalid.add(i)
        if not match:
            invalid.add(i)
            continue
        bounds = [int(s.replace(",", "")) for s in match.groups()]
        if bounds[-1] < bounds[0]:
            invalid.add(i)
            continue
        # A damaged rate does not erase the published endpoints. Check
        # for overlap even when an intervening label could not be read.
        for j, upper in ranges:
            if bounds[0] <= upper or (j == i - 1 and bounds[0] != upper + 1):
                invalid.update((j, i))
        ranges.append((i, bounds[-1]))
    if len(invalid) == len(rows):
        raise ValueError(f"No reliable RWT bands for {title}")
    for i in sorted(invalid):
        skipped.append(f"{title}, row {i + 1} ({rows[i]['taxable_income_nzd']})")
    rows = [row for i, row in enumerate(rows) if i not in invalid]
    return dict(period=title, bands=rows)


def parse(page, today):
    visible = text(page)
    if re.search(r"service unavailable|temporarily unavailable|under maintenance|could not load", visible, re.I):
        raise ValueError("IRD schedule unavailable")
    if ("</html>" not in page or page.count("<table") != 2 or
            re.search(r"""\brel\s*=\s*(?:["'][^"'<>]*\s|["']?)next\b|(?:[?&]|&amp;)page=\d""", page, re.I)):
        raise ValueError("Incomplete or changed IRD RWT page")
    stamp, = re.findall(r'<span class="ir-latest-date-value">([^<]+)</span>', page)
    updated = datetime.strptime(stamp, "%d %b %Y").date()
    if updated > today:
        raise ValueError(f"Future RWT update {updated}")
    schedules = re.findall(r'<h3>([^<]+)</h3>\s*(<table class="table-ird">.*?</table>)', page, re.S)
    if len(schedules) != 2 or not schedules[0][0].startswith("From ") or not schedules[1][0].startswith("Up to "):
        raise ValueError("Missing or changed RWT periods")
    start = datetime.strptime(schedules[0][0][5:], "%d %B %Y").date()
    end = datetime.strptime(schedules[1][0][6:], "%d %B %Y").date()
    if start != end + timedelta(days=1):
        raise ValueError("Non-adjacent RWT periods")
    skipped = []
    tables = [band_table(*schedule, skipped) for schedule in schedules]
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
    if (any(plain(phrase) not in plain(note) for note, phrase in checks)
            or [s.count("%") for s in rates] != [1, 17, 6, 1]
            or any("%" in re.sub(r"(?<![.\d])[1-9]\d?(?:\.\d+)?%", "", s) for s in rates)):
        raise ValueError("Changed withholding rates or exceptions")
    notice = NOTICE
    if (today - updated).days > 365:
        notice += f" Page last updated {updated}. Current applicability unconfirmed."
    if start > today:
        notice += f" The table starting {start} is upcoming and not yet effective."
    if skipped:
        notice += f" Skipped {len(skipped)} invalid or conflicting bands: " + ", ".join(skipped)
    return updated.isoformat(), notice, skipped, [
        dict(section="All others", conditions=[no_number, others], tables=tables),
        dict(section="Companies and exceptions", conditions=[no_number, companies]),
        dict(section="Dividend payments", conditions=dividends),
    ]


def fetch_page(url):
    body, _, final_url = nzfetch.fetch_bytes(url, timeout=15, max_bytes=1_000_000, allowed_hosts={"www.ird.govt.nz"})
    final = urlsplit(final_url)
    expected = urlsplit(url)
    if (final.scheme != "https" or final.netloc.lower() not in (expected.netloc, expected.netloc + ":443")
            or final.path.removesuffix("/") != expected.path or final.query):
        raise ValueError("Unexpected redirect away from the requested page")
    return body.decode("utf-8", "replace")


def lookup(argv):
    parser = ArgumentParser(description="IRD resident withholding tax rates and thresholds", allow_abbrev=False)
    parser.add_argument("--json", action="store_true")
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
    try:
        parser.parse_args(argv)
        page = fetch_page(SOURCE_URL)
        meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
        updated, notice, skipped, rows = parse(page, datetime.now(NZ).date())
        meta.update(latest_data=updated, timezone="Pacific/Auckland", total=len(rows), returned=len(rows),
                    paging_complete=not skipped, notice=notice)
        if skipped:
            meta.update(skipped_count=len(skipped), skipped_rows=skipped)
        notes = joint_accounts(page)
        if notes:
            meta["joint_accounts"] = notes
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
        print(meta["notice"])
        if meta.get("joint_accounts"):
            print("\nJoint accounts")
            for note in meta["joint_accounts"]:
                print(note)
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
