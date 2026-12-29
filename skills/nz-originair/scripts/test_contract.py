#!/usr/bin/env python3
"""Check timetable filters, labels, dates, partial tables and retrieval errors."""
from contextlib import redirect_stdout
from datetime import date
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, check_fixture
from contract_test import audit_skill


def invoke(code=0, *args, page=SAMPLE):
    output = io.StringIO()
    with redirect_stdout(output), patch.object(cli.nzfetch, "fetch_text", side_effect=[page]):
        result = cli.main([*args, "--json"])
    data = json.loads(output.getvalue())
    assert result == code and "status" not in data, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.URL
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def checks():
    check_fixture()
    data = invoke(0, "--from", "BLENHEIM", "--to", "wellington", "--day", "tuesday")
    row, = data["results"]
    assert row["times"] == ["9:17 AM", "4:17 PM"] and "mid January 2024" in row["period"]
    assert data["meta"]["total"] == 26 and data["meta"]["returned"] == 1 and data["meta"]["paging_complete"]
    assert cli.parse(SAMPLE, date(2023, 12, 31))[0][-1]["season_warning"] is None
    assert invoke(0, "--from", "Westport")["results"][0]["period"] == "FROM 2 December"
    for args in (("--from", "unknown"), ("--to", ""), ("--day", "Mon"), ("--day", "Saturday"),
                 ("--from", "Nelson", "--to", "Nelson")):
        invoke(2, *args)
    invoke(6, page="")
    for old, new in (("9.17 AM", "9.77 AM"), ("4:17 PM", ""), ("Time", "Arrival"),
                     ("FROM 2 December", ""), ("December 2023", "December 2020"), ("guide only", ""),
                     ("</html>", ""), ("</html>", '<a rel="next">Next</a></html>'),
                     ("</html>", '<a aria-label="Next page" href="?page=2">&gt;</a></html>'),
                     ("Westport - Wellington", "Wellington - Westport"), ("</td>", ""), ("</table>", "")):
        assert old in SAMPLE
        invoke(6, "--from", "Nelson", page=SAMPLE.replace(old, new, 1))
    invoke(4, page=cli.nzfetch.Blocked("403"))
    invoke(5, page=cli.nzfetch.FetchError("timeout"))
    data = invoke(4, page=cli.nzfetch.RateLimited("429", retry_after="60"))
    assert data["error"]["retry_after"] == "60"


if __name__ == "__main__":
    from nztime import NZ
    assert cli.NZ is NZ
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].append("route pairs, grouped weekdays, season limits, incomplete timetable, network errors")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
