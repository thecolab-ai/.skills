#!/usr/bin/env python3
"""Offline checks on trimmed copies of the real page and workbook."""
import io
import re
import zipfile
from datetime import date
from unittest import mock

import cli
import support
from harness import FIXTURES, check, offline, text

LIVE_PROBES = ((("prices",), 3), (("prices", "--fuel", "diesel", "--from", "2026-07-01", "--to", "2026-07-31"), 31))

PAGE = (FIXTURES / "index.html").read_bytes()
BOOK = (FIXTURES / "monitoring.xlsx").read_bytes()
PAGES = {"/quarterly-monitoring-reports/": PAGE, "21-December-2026.xlsx": BOOK}


def edited(old: str, new: str, part: str = "xl/worksheets/sheet1.xml") -> dict:
    """The same workbook with one piece of XML changed."""
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(BOOK)) as source, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as target:
        for name in source.namelist():
            data = source.read(name).decode()
            if name == part:
                assert re.search(old, data), old
                data = re.sub(old, new, data, count=1)
            target.writestr(name, data)
    return {**PAGES, "21-December-2026.xlsx": out.getvalue()}


def run() -> None:
    future = edited(">21/12/2026<", ">21/12/2099<", "xl/sharedStrings.xml")
    with mock.patch.object(support, "today", lambda: date(2026, 12, 30)):
        code, data = offline(future, "prices")
    check("future prices are not current", code == 0 and data["meta"]["latest_data"] == "2026-12-20" and not data["meta"]["complete"])
    from pathlib import Path
    guide = (Path(__file__).resolve().parents[1] / "SKILL.md").read_text(encoding="utf-8")
    check("licence link and exception", "https://www.comcom.govt.nz/using-our-website/copyright/" in guide and "third-party" in guide)
    with mock.patch.object(support, "today", lambda: date(2026, 12, 30)):
        checks()


def checks() -> None:
    code, data = offline(PAGES, "prices")
    check("newest day by default", code == 0 and [r["fuel"] for r in data["results"]] == ["91", "95", "Diesel"] and
          {r["date"] for r in data["results"]} == {"2026-12-21"}, data)
    check("published figures", data["results"][2]["refined_cost_cents_per_litre"] == 200.6 and data["results"][2]["retail_price_cents_per_litre"] == 267.4, data)
    meta = data["meta"]
    check("provenance", meta["source_url"].endswith("21-December-2026.xlsx") and meta["latest_data"] == "2026-12-21" and meta["complete"], meta)
    check("notice and report", "20 January 2027" in meta["publication_notice"] and meta["explanatory_report"].endswith("22-December-2026.pdf"), meta)

    code, data = offline(PAGES, "prices", "--fuel", "Diesel", "--date", "2026-02-01")
    check("day before month in dates", code == 0 and len(data["results"]) == 1 and data["results"][0]["date"] == "2026-02-01", data)
    code, data = offline(PAGES, "prices", "--date", "2026-12-25")
    check("a day not yet published is refused", code == 2 and "2026-12-21" in data["error"]["message"], data)
    code, data = offline(PAGES, "prices", "--date", "2025-12-25")
    check("a day before the series is refused", code == 2 and "start on 2026-02-01" in data["error"]["message"], data)
    code, data = offline(PAGES, "prices", "--fuel", "91", "--from", "2026-12-20", "--to", "2026-12-31")
    check("a period past the data is partial", code == 0 and len(data["results"]) == 2 and not data["meta"]["complete"], data)
    code, data = offline(PAGES, "prices", "--fuel", "91", "--from", "2026-02-01", "--to", "2026-12-21")
    check("missing days are counted", code == 0 and not data["meta"]["complete"] and "no figure for" in str(data["meta"]["warnings"]), data["meta"])
    code, data = offline(PAGES, "prices", "--from", "2026-12-20", "--limit", "2")
    check("a cut list says so", data["meta"]["returned"] == 2 and data["meta"]["total"] == 6 and not data["meta"]["complete"], data["meta"])
    for bad in (("--fuel", "98"), ("--date", "21/12/2026"), ("--from", "2026-12-21", "--to", "2026-12-20"), ("--date", "2026-12-21", "--from", "2026-12-20"), ("--fuel", "")):
        code, data = offline(PAGES, "prices", *bad)
        check(f"refuses {' '.join(bad)}", code == 2 and data["results"] == [], data)

    odd = edited(r">([\d.]+)</((?:x:)?v)></((?:x:)?c)></((?:x:)?row)></((?:x:)?sheetData)>", r"></\2></\3></\4></\5>")
    code, data = offline(odd, "prices", "--fuel", "diesel")
    check("one blank price keeps the other figure", code == 0 and data["results"][0]["retail_price_cents_per_litre"] is None and not data["meta"]["complete"], data)
    odd = edited(">21/12/2026<", ">soon<", "xl/sharedStrings.xml")
    code, data = offline(odd, "prices")
    check("unreadable dates are counted and the rest returned", code == 0 and data["meta"]["skipped_records"] == 3 and data["meta"]["latest_data"] == "2026-12-20", data)
    code, data = offline(edited("REFINED_COSTS", "COSTS", "xl/sharedStrings.xml"), "prices")
    check("a renamed column is an error", code == 6 and "REFINED_COSTS" in data["error"]["message"], data)
    code, data = offline({**PAGES, "21-December-2026.xlsx": b"<html>sorry</html>"}, "prices")
    check("a page instead of a workbook is an error", code == 6, data)
    code, data = offline({"/quarterly-monitoring-reports/": PAGE.replace(b".xlsx", b".zip")}, "prices")
    check("no workbook on the page is an error with its notice", code == 6 and "20 January 2027" in data["error"]["message"], data)
    code, data = offline({"/quarterly-monitoring-reports/": support.SkillError(4, "network error: blocked", "60")}, "prices")
    check("a block is reported", code == 4 and data["error"]["type"] == "blocked" and data["error"]["retry_after"] == "60", data)
    with mock.patch.object(support, "today", lambda: date(2027, 3, 1)):
        code, data = offline(PAGES, "prices")
    check("an old series is flagged", code == 0 and "STALE" in str(data["meta"]["warnings"]), data["meta"])
    check("plain text names the source", "Commerce Commission" in text(PAGES, "prices") and "warning" not in text(PAGES, "prices"))


if __name__ == "__main__":
    run()
