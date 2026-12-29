#!/usr/bin/env python3
"""Offline source and repository checks."""
from contextlib import redirect_stdout
from datetime import date, datetime
import io
import json
from unittest.mock import patch
import zipfile

import cli
from smoke_test import PAGE, ROOT, fixtures, invoke, workbook
from contract_test import audit_skill

DECEMBER = ('<a class="file type-xlsx" href="/download/20217/international-student-data-year-date-ytd/'
            '44565/december-2025-latest-data/xlsx">(December 2025 Latest data)</a>')
ANNUAL = PAGE.replace("</html>", DECEMBER + "</html>")


def check(expected, *args, page=PAGE, book=None):
    def fetch(url, **kwargs):
        if url == cli.URL:
            return page.encode(), "", url
        assert book is not None, url
        return book, "", url

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch), \
            patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime(2026, 12, 27)
        code, result = invoke(*args)
        assert code == expected, result
        return result


def annual_and_labels():
    monthly = workbook()
    for label, sector, starts in (("“Higher Education”", "Higher Education", 162902),
                                  (" VET ", "VET", 99335), ("Non–awārd", "Non-award", 22648),
                                  ("Grand Total", "Grand Total", 327270)):
        row, = check(0, "--sector", label, book=monthly)["results"]
        assert row["sector"] == sector and row["commencements"] == starts
    check(2, "--sector", " ’ ")
    annual = workbook(fixture="december.json")
    data = check(0, "--annual", page=ANNUAL, book=annual)
    assert data["results"] == [dict(sector="Grand Total", enrolments=1058040, commencements=479104)]
    meta = data["meta"]
    assert meta["period_start"] == "2025-01" and meta["period_end"] == meta["latest_data"] == "2025-12"
    assert meta["source_url"].endswith("/44565/december-2025-latest-data/xlsx")
    assert "2026-08" in meta["warning"]
    old = check(0, "--annual", "--year", "2024", "--sector", "vet", page=ANNUAL, book=annual)
    assert old["meta"]["period_end"] == "2024-12"
    assert old["results"] == [dict(sector="VET", enrolments=391556, commencements=216574)]
    check(2, "--annual", "--year", "2026", page=ANNUAL)
    check(6, "--annual", page=ANNUAL, book=monthly)
    for link in ("", DECEMBER * 2, "<template>" + DECEMBER + "</template>"):
        err = check(6, "--annual", page=ANNUAL.replace(DECEMBER, link))
        assert "December 2025" in err["error"]["message"]
    check(6, page="<script>" + PAGE + "</script>")
    check(6, "--sector", "all", page=PAGE.replace("<a class=", "<template><a class=")
          .replace("</a>", "</a></template>"))


def damaged_rows():
    for bad in (b'<c r="I20" t="n"><f>1</f>', b'<c r="I21" t="n">'):
        out = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(workbook())) as source, zipfile.ZipFile(out, "w") as target:
            for path in source.namelist():
                target.writestr(path, source.read(path).replace(b'<c r="I20" t="n">', bad))
        data = check(0, "--sector", "all", book=out.getvalue())
        assert len(data["results"]) == 5 and data["meta"]["skipped_count"] == 1
        assert "Schools" in data["meta"]["skipped"][0]
        check(6, "--sector", "schools", book=out.getvalue())
    data = check(0, "--sector", "all", book=workbook({"A20": "12"}))
    assert data["meta"]["skipped_count"] == 2 and data["meta"]["missing_sectors"] == ["Schools"]
    assert all("VET" in reason for reason in data["meta"]["skipped"])
    with redirect_stdout(io.StringIO()) as out:
        cli.display(data)
    assert "Skipped 2 rows" in out.getvalue() and "Missing sectors Schools" in out.getvalue()


def inconsistent_partial_totals():
    # A missing Grand Total must not disable validation against the monthly summary.
    check(6, "--sector", "higher", book=workbook({"I23": "", "I18": "507544"}))
    # Even incomplete sector sums cannot exceed the published totals.
    check(6, "--sector", "all", book=workbook({"Q20": "", "Q19": "199335"}))
    # The missing sector cannot account for 8,008 starts with only 1,000 enrolments.
    check(6, "--sector", "all", book=workbook({"Q20": "", "I19": "271397"}))
    annual = workbook({"O19": "", "H18": "463542"}, fixture="december.json")
    check(6, "--annual", "--sector", "VET", page=ANNUAL, book=annual)
    # A lost total alone does not invalidate independently consistent sector rows.
    data = check(0, "--sector", "all", book=workbook({"I23": ""}))
    assert len(data["results"]) == 5 and data["meta"]["skipped_count"] == 1


if __name__ == "__main__":
    report = audit_skill(ROOT)
    fixtures()
    assert cli.summary(PAGE, date(2027, 3, 25))[0] < date(2026, 10, 1)
    annual_and_labels()
    damaged_rows()
    inconsistent_partial_totals()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
