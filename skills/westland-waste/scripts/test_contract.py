#!/usr/bin/env python3
"""Offline Westland waste checks."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, PRICES, NOW, check_fixture
from contract_test import audit_skill


def invoke(*args, expected=0, page=SAMPLE, now=NOW):
    output = io.StringIO()
    with redirect_stdout(output), patch.object(cli.nzfetch, "fetch_text", side_effect=[page]), \
            patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = now
        code = cli.main([*args, "--json"])
    data = json.loads(output.getvalue())
    assert code == expected and "status" not in data, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] in (cli.HOURS, cli.FEES)
    if expected:
        assert data["error"]["code"] == code and not data["results"]
    return data


def checks():
    check_fixture()
    assert invoke("hours")["meta"]["total"] == 8
    assert "temporary" in invoke("hours", "--site", "fox")["results"][0]["address"]
    assert invoke("fees", page=PRICES)["meta"]["latest_data"] == "2025-07-01/2026-06-30"
    invoke("hours", "--site", "missing", expected=2)
    invoke("fees", "--site", "Hokitika", expected=2)
    invoke("hours", expected=6, page="")
    invoke("fees", expected=6, page=PRICES, now=datetime(2026, 7, 1))
    for old, new in (("Summer Hours", "Winter Hours"), ("Haast Landfill", "Other"), ("Sundays:", "daily"),
                     ("</html>", ""), ("</html>", '<a rel="next">more</a></html>'),
                     ("</html>", "<a class='next' href='/2'>&rarr;</a></html>"), ("temporary", ""),
                     ("public holidays", "holidays"), ("4.30pm", "4.90pm"), ("What is not accepted?", "")):
        invoke("hours", expected=6, page=SAMPLE.replace(old, new))
    for old, new in (("GST", "other"), ("$10.10", ""), ("$1.10", "10+"), ("Hokitika test glass", ""),
                     ("General Waste", "Other"), ("<tr>", "<th>"), ("Conversion Factors", "")):
        invoke("fees", expected=6, page=PRICES.replace(old, new))
    invoke("hours", expected=4, page=cli.nzfetch.Blocked("403"))
    invoke("hours", expected=5, page=cli.nzfetch.FetchError("timeout"))
    data = invoke("fees", expected=4, page=cli.nzfetch.RateLimited("429", retry_after="60"))
    assert data["error"]["retry_after"] == "60"


if __name__ == "__main__":
    from nztime import NZ
    assert cli.NZ is NZ
    assert cli.plain("Hawke’s  Bay – Türkiye") == cli.plain("Hawkes Bay-Turkiye") == "hawkes bay turkiye"
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].append("regular and seasonal hours, site notes, charge headings, dates and errors")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
