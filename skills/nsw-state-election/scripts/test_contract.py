#!/usr/bin/env python3
"""Offline NSW election and CLI checks."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
import smoke_test
from contract_test import audit_skill



INDEX = """<html>Saturday 25 March 2023<table class="contest-areas">
<tr><th>LA DoP</th></tr>
<tr><td>Balmain<span><sup>*</sup></span></td><td>LA FP</td>
<td><a href="/SG2301/LA/balmain/dop/dop">LA DoP</a></td><td>LA TCP</td><td>LA PREF</td></tr>
</table></html>"""


def invoke(pages, expected=0, district="balmain"):
    out = io.StringIO()
    with redirect_stdout(out), patch.object(cli, "fetch", side_effect=pages):
        code = cli.main([district, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"].startswith(cli.ROOT) and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_index():
    smoke_test.check_fixture()
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"", "text/html", cli.MAINTENANCE)):
        outage = cli.run(["Balmain"])
        assert outage["error"]["code"] == 5 and cli.MAINTENANCE in outage["error"]["message"]
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"", "text/html", cli.ROOT)):
        assert cli.run(["Balmain"])["error"]["code"] == 6
    sample = smoke_test.SAMPLE.read_text()
    row = invoke([INDEX, sample])["results"][0]
    assert row["recount_marked"] and row["candidates"][0]["final_votes"] is None
    assert row["page_changed"] == "2023-04-13T09:02:00"
    invoke([INDEX], 2, "Absent")
    invoke([INDEX.replace("/SG2301", "//other.invalid")], 6)
    unread = "<tr><td>Absent</td>"
    invoke([INDEX.replace("</table>", unread + "</table>")], 6, "Absent")
    invoke([INDEX.replace("</html>", "<a class='next' href='?page=2'>&gt;</a></html>")], 6, "Absent")
    for old, new in (("Balmain", "Other"), ("<td>EXCLUDED", "<td>"),
                     ("ELECTED<br>", ""), ("51.80%", "52.80%"), ("20,240", "20,242"),
                     ("25 March 2023", "26 March 2023"), ("7,299", "7,200"),
                     ("Progressive", "Changed"), ("13/04/2023", "13/02/2023"), ("</html>", "")):
        assert old in sample
        invoke([INDEX, sample.replace(old, new)], 6)
    invoke([""], 6)
    invoke([cli.nzfetch.Blocked("403")], 4)
    invoke([INDEX, cli.nzfetch.FetchError("unavailable")], 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="45")
    assert invoke([INDEX, limited], 4)["error"]["retry_after"] == "45"


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert not cli.plain(" ’ ")
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_index()
        report["checks"].append("Election totals, recount indicator, exclusions and errors")
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
