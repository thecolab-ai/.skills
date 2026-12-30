#!/usr/bin/env python3
"""Offline repository and ESNZ eventing contracts."""
import io
import json
import re
import sys
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import fixtures, run

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def check_empty():
    page = (Path(__file__).resolve().parents[1] / "tests/fixtures/calendar.html").read_text()
    empty = re.sub(r"<tr><td>\d.*?</tr>", "", page)
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", cli.TABLE + "old/")):
        assert run()[0] == 6
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", cli.TABLE.rstrip("/"))):
        assert run()[0] == 0
    mixed = re.sub(r"<tr><td>31</td>.*?</tr>", "", page, count=1)
    with patch.object(cli, "fetch_page", return_value=mixed):
        code, data = run()
        assert code == 0 and len(data["results"]) == 12 and "No verifiable rows for 2026-05" in data["meta"]["warning"]
        assert run("--month", "2026-05")[0] == 0
    with patch.object(cli, "fetch_page", return_value=empty):
        code, result = run()
        assert code == 0 and not result["results"]
        with redirect_stdout(io.StringIO()) as out:
            assert cli.main([]) == 0 and "No events listed" in out.getvalue()
    hidden = page.replace("<table>", "Unavailable<!--<table>").replace("</table>", "</table>-->")
    for bad in (hidden, page.replace("<tr><td>31", "<other><td>31"), empty.replace("</tbody>", "unavailable</tbody>"),
                empty.replace("</table>", "</table><a rel='next'>Next</a>")):
        with patch.object(cli, "fetch_page", return_value=bad):
            assert run()[0] == 6


def check_event_rows():
    page = (Path(__file__).resolve().parents[1] / "tests/fixtures/calendar.html").read_text()
    pdf = "https://www.nzequestrian.org.nz/wp-content/uploads/Calendar.pdf"
    extra = f'<p>printable PDF version, please click <a href="{pdf}">here</a></p>'
    variants = page.replace("<table>", extra + "<table>").replace("QEII", "QE II Park", 1)
    variants = variants.replace("Timberlands Event", "Young &amp; Junior Rider").replace("Horsefeeds", "Horse Feeds")
    with patch.object(cli, "fetch_page", return_value=variants):
        code, data = run("--search", "QEII")
        assert code == 0 and data["meta"]["printable_url"] == pdf
        assert [r["venue_label"] for r in data["results"]] == ["QE II Park", "QEII"]
        assert run("--search", "Dunstan Horsefeeds")[0] == 0
        assert run("--search", "Horse Fe")[0] == 0
        with redirect_stdout(io.StringIO()) as out:
            assert cli.main(["--search", "QEII"]) == 0
        assert pdf in out.getvalue() and "QE II Park" in out.getvalue()
        assert run("--search", "Young and Junior Rider")[0] == 0
    with patch.object(cli, "fetch_page", return_value=variants.replace("www.nzequestrian", "elsewhere")):
        assert run()[1]["meta"]["printable_url"] is None
    for before, after, name in [
        ("<tr><td>18", '<tr style="text-decoration:line-through"><td>18', "Canterbury"),
        ("<td>WEC</td>", "", "Waikato"), ("<td>18", '<td colspan="2">18', "Canterbury"),
        ("Cancelled", "<del>Cancelled</del>", "Southland"), (">31-1<", ">TBC<", "Northland"),
        ("Schedule-final.docx.pdf", "../other", "Donovan Park")
    ]:
        with patch.object(cli, "fetch_page", return_value=page.replace(before, after, 1)):
            code, data = run()
            assert code == 0 and len(data["results"]) == 12
            assert data["meta"]["listed"] == 13 and data["meta"]["skipped"] == 1
            assert name in data["meta"]["warning"] and "Skipped 1" in data["meta"]["warning"]
            assert run("--search", "missing")[0] == 6
            if name == "Northland":
                assert run("--month", "2026-11")[0] == 6


def check_structure():
    page = (Path(__file__).resolve().parents[1] / "tests/fixtures/calendar.html").read_text()
    extra = "<tr><td>June</td><td>Revised</td><td></td><td></td><td></td><td></td></tr>"
    with patch.object(cli, "fetch_page", return_value=page.replace("<tr><td>31", extra + "<tr><td>31", 1)):
        assert run()[0] == 6
    with patch.object(cli, "fetch_page", return_value=page.replace("</html>", "<a rel = next>Next</a></html>")):
        assert run()[0] == 6


if __name__ == "__main__":
    check_structure()
    check_event_rows()
    check_empty()
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("Türkiye") == "turkiye" and not cli.plain(" ’ ")
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
