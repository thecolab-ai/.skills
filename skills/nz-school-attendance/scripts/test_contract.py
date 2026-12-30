#!/usr/bin/env python3
"""Offline attendance release and CSV tests."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import CSV, PAGE, main as smoke


def invoke(code, args=(), page=PAGE, body=CSV, catalogue=cli.URL, final=cli.URL + "/download"):
    out = io.StringIO()
    replies = [v if isinstance(v, Exception) else (v.encode(), "", url)
               for v, url in ((page, catalogue), (body, final))]
    with redirect_stdout(out), patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies), patch.object(
            cli.time, "sleep") as pause, patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime(2026, 12, 1, tzinfo=cli.NZ)
        assert cli.main([*args, "--json"]) == code, out.getvalue()
        if not code:
            pause.assert_called_once_with(5)
    doc = json.loads(out.getvalue())
    assert doc["meta"]["source_url"] == cli.URL and doc["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert doc["error"]["code"] == code and not doc["results"]
    return doc


def check():
    data = invoke(0, ["--year", "2026", "--term", "3", "--region", "northland REGION"])
    out = io.StringIO()
    with patch.object(cli, "run", return_value=invoke(0)), redirect_stdout(out):
        assert smoke() == 0
    assert "[PASS] fixture" in out.getvalue() and "[PASS] live" in out.getvalue()
    assert data["meta"]["returned"] == 1 and data["meta"]["total"] == 2
    assert data["results"][0]["measures"][1]["value"] == 12166
    assert invoke(0, ["--region", "Nōrthland-Region"])["results"] == data["results"]
    assert cli.fold("Manawatū-Whanganui") == cli.fold("manawatu whanganui")
    regional = CSV.replace("Northland,Northland Region", "Manawatū-Whanganui,Manawatu-Wanganui Region")
    for query in ("Manawatū–Whanganui Region", "Manawatu Wanganui", "MANAWATU-WANGANUI REGION"):
        row, = invoke(0, ["--region", query], body=regional)["results"]
        assert row["region"] == "Manawatū-Whanganui" and row["region_code"] == "Manawatu-Wanganui Region"
    assert invoke(0, ["--region", "NZ"])["results"][0]["region_code"] == "Total New Zealand"
    for args in (["--year", "2025"], ["--year", "2023", "--term", "3"], ["--term", "0"],
                 ["--page", "2"], ["--region", "Unknown"]):
        invoke(2, args)
    for old, new in (("24 data", "36 data"), ("November 2026", "January 2027"),
                     ("Term 3", "Term 4"), ("Regional Council", "National"), ("</html>", "")):
        invoke(6, page=PAGE.replace(old, new))
    for raw in ("", CSV[:-100], CSV.replace("Year", "Date"), CSV.replace("percentage", "number"),
                CSV.replace("2026,3", "2025,2", 1), CSV.replace("Total Students", "Other")):
        invoke(6, body=raw)
    for old, new in (("percentage", "number"), ("2026,3,", "2026,9,"),
                     ("Northland Region", "Elsewhere"), ("Total Students", "Unknown"),
                     ("Northland,Northland Region", "broken"), ("Total Students", "Total �"),
                     ("Total Students", '"Total Students')):
        damaged = CSV.replace(old, new, 1)
        partial = invoke(0, body=damaged)
        meta = partial["meta"]
        assert meta["partial"] and meta["skipped_count"] == meta["unknown_count"] == 1
        assert meta["skipped"][0]["row"] == (7 if old == "percentage" else 2)
        assert partial["results"][1]["measures"][0]["value"] == 825923
        assert sum(r["value"] is None for r in partial["results"][0]["measures"]) == 1
        invoke(6, ["--region", "Missing"], body=damaged)
    clash = CSV.replace("Northland,Northland Region", "New Zealand,Total New Zealand", 1)
    data = invoke(0, body=clash)
    assert sorted(s["row"] for s in data["meta"]["skipped"]) == [2, 15]
    assert data["meta"]["unknown_count"] == 2 and all(r["measures"][0]["value"] is None for r in data["results"])
    # A whole missing region or an extra metric is a coverage change.
    invoke(6, body=CSV.replace("Northland Region", "�"))
    added = [row.replace("Total Students", "New Measure") for row in CSV.splitlines() if "Total Students" in row]
    invoke(6, page=PAGE.replace("24 data", "26 data"), body="\n".join([CSV.rstrip(), *added]))
    repeated = invoke(0, page=PAGE.replace("24 data", "25 data"),
                      body=CSV.rstrip() + "\n" + CSV.splitlines()[1])
    assert repeated["meta"]["unknown_count"] == 1 and repeated["meta"]["skipped_count"] == 2
    for value in ("", "TBC", "102", "-1"):
        data = invoke(0, body=CSV.replace(",52.3,", "," + value + ","))
        assert data["meta"]["partial"] and data["meta"]["unknown_count"] == 1
        assert data["results"][1]["measures"][5]["value"] is None
    masked = invoke(0, body=CSV.replace("52.3,percentage,% of students,", "0,percentage,% of students,suppressed"))
    assert masked["results"][1]["measures"][5]["unknown_reason"] == "suppressed"
    assert masked["results"][1]["measures"][5]["value"] is None
    invoke(4, page=cli.nzfetch.Blocked("challenge"))
    limited = invoke(4, body=cli.nzfetch.RateLimited("HTTP 429", retry_after="25"))
    assert limited["error"]["retry_after"] == "25"
    invoke(5, body=cli.nzfetch.FetchError("timeout"))

    invoke(6, catalogue=cli.URL.rsplit("/", 1)[0])
    invoke(6, catalogue=cli.URL + "/")
    invoke(6, final=cli.URL)
    header = CSV.splitlines()[0]
    invoke(6, body=header)
    zero = PAGE.replace("24 data points", "0 data points")
    empty = invoke(0, page=zero, body=header)
    assert empty["results"] == [] and empty["meta"]["partial"]
    assert "Attendance unknown" in empty["meta"]["notice"]
    invoke(6, page=zero)
    invoke(6, page=zero, body="")
    invoke(6, ["--year", "2025", "--term", "4"], page=zero, body=header)


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("Türkiye") == "turkiye" and not cli.plain(" ’ ")
    report = audit_skill(Path(__file__).resolve().parents[1])
    check()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
