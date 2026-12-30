#!/usr/bin/env python3
"""Offline repository and Dunedin Ice Stadium contracts."""
import json
import io
from contextlib import redirect_stdout
import sys
from pathlib import Path

from smoke_test import fixtures

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


import cli
from datetime import date
from unittest.mock import patch
from smoke_test import run
sample = Path(__file__).resolve().parents[1] / "tests/fixtures/panels.html"
blocks = cli.panels(sample.read_text())
assert cli.hours(blocks, date(2027, 1, 4), "Tuesday")[1] == 16
assert "past" in cli.hours(blocks, date(2027, 1, 27), None)[2][-1]

def check_rows():
    from datetime import datetime
    panel = ('<div data-testid="richTextElement"><p>We Provide</p></div>'
             '<div data-testid="richTextElement"><p>Helmets are free. Hire skates included. '
             'Skating aids cost $2. Cafe open.</p></div>')
    page = sample.read_text().replace("</html>", panel + "</html>")
    with patch.object(cli, "fetch_page", return_value=page) as fetch, patch.object(cli, "datetime", wraps=datetime) as dt:
        dt.now.return_value = datetime(2026, 12, 24)
        fetch.return_value = page.replace("</html>", '<a REL = "nofollow next" href="?page=2">More</a></html>')
        assert run()[0] == 6
        fetch.return_value = page.replace(panel, "<!--" + panel + "-->")
        assert not run("--prices")[1]["meta"]["equipment"]
        fetch.return_value = page.replace("10:00am", "10:0am", 1)
        assert run("--day", "Monday")[1]["meta"]["skipped"] == ["21 Dec - 27 Dec Monday"]
        fetch.return_value = page
        assert run("--day", "Tues.")[1]["meta"]["returned"] == 2
        assert run("--day", "“Frīdāy–Night Disco”")[1]["results"] == run("--day", "disco")[1]["results"]
        assert run("--prices")[1]["meta"]["equipment"] == [
            "Helmets are free.", "Hire skates included.", "Skating aids cost $2."]
        for price in ("", "18"):
            fetch.return_value = page.replace("$18", price)
            code, data = run("--prices")
            assert code == 0 and len(data["results"]) == 8 and data["meta"]["skipped"] == ["Adult"]
            assert data["meta"]["skipped_count"] == 1 and data["meta"]["listed"] == 9
            assert data["results"][3]["price"] == "$12pp"
        with redirect_stdout(io.StringIO()) as out:
            assert cli.main(["--prices"]) == 0
        assert "Skipped 1: Adult" in out.getvalue() and "Hire skates included." in out.getvalue()
        fetch.return_value = page.replace("10:00am", "4:00pm", 1)
        code, data = run("--day", "mon")
        assert code == 0 and len(data["results"]) == 1
        assert data["meta"]["skipped"] == ["21 Dec - 27 Dec Monday"]
        assert data["meta"]["listed"] == 16 and data["meta"]["skipped_count"] == 1
        fetch.return_value = fetch.return_value.replace("<p>CLOSED</p><p>11:00am", "<p>?</p><p>11:00am", 1)
        assert run("--day", "mon")[0] == 6


def check_empty():
    page = sample.read_text()
    start = page.index("Public Skate Hours") + len("Public Skate Hours")
    end = page.index('<div data-testid="richTextElement"><p>Upcoming Stick')
    empty = page[:start] + "</p></div>" + page[end:]
    for bad in (empty, empty.replace("Hours</p>", "Hours</p>Error"), page.replace("Monday", "Other")):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(bad.encode(), "", cli.URL)):
            assert run()[0] == 6
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "", cli.URL + "other")):
        assert run("--prices")[0] == 6


if __name__ == "__main__":
    check_rows()
    check_empty()
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
