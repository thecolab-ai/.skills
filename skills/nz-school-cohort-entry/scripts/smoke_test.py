#!/usr/bin/env python3
"""Check split Word runs, term ranges and the current year's table."""
from datetime import date
import io
from pathlib import Path
import zipfile

import cli

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
PAGE = (FIXTURES / "index.html").read_text()
XML = (FIXTURES / "document.xml").read_text()


def document(xml):
    content = io.BytesIO()
    with zipfile.ZipFile(content, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("word/document.xml", xml)
    return content.getvalue()


def fixture():
    url, stamp = cli.download(PAGE, 2027, date(2026, 12, 1))
    assert stamp == "2026-08-19" and url.endswith("example.docx")
    rows, skipped = cli.schedule(document(XML), 2027)
    assert not skipped and len(rows) == 4
    assert rows[0]["start_earliest"] == "2027-01-29" and rows[0]["start_latest"] == "2027-02-04"
    assert rows[1]["mid_term_date"] == "2027-06-01" and rows[3]["term"] == 4


def main():
    fixture()
    print("[PASS] fixture")
    year = cli.datetime.now(cli.NZ).year
    d = cli.run([str(year)])
    if "error" in d:
        skip = d["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", d["error"]["message"])
        return 0 if skip else 1
    assert not d["meta"]["partial"] and [r["term"] for r in d["results"]] == [1, 2, 3, 4]
    print("[PASS] four cohort terms for", year)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
