#!/usr/bin/env python3
"""Offline council parking checks."""
from contextlib import redirect_stdout
from datetime import date, datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, COUNTS, DAY, check_fixture
from contract_test import audit_skill


def invoke(kind="lots", expected=0, page=SAMPLE, failure=None, today=DAY, redirect="", counts=COUNTS):
    response = (page.encode(), "text/html", cli.URL + redirect)
    output = io.StringIO()
    with redirect_stdout(output), patch.object(cli.nzfetch, "fetch_bytes", return_value=response, side_effect=failure), \
            patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli, "EXPECTED", counts):
        clock.now.return_value = datetime.combine(today, datetime.min.time())
        code = cli.main([kind, "--json"])
    data = json.loads(output.getvalue())
    assert code == expected and "status" not in data, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.URL
    if expected:
        assert data["error"]["code"] == code and not data["results"]
    return data


def checks():
    invoke(expected=6, page=SAMPLE.replace("</html>", '<link rel = "alternate NEXT" href="?start=10"></html>'))
    invoke(expected=0, page=SAMPLE.replace("</html>", '<link rel="next-door" href="?start=10"></html>'))
    check_fixture()
    invoke(redirect="/")
    invoke(expected=6, redirect="/archive")
    assert "over a year" in str(invoke(page=SAMPLE.replace("Nov 2024", "Nov 2023"))["meta"]["notes"])
    data = invoke(today=date(2025, 6, 30))
    assert data["meta"]["total"] == 3 and data["meta"]["fee_year"] == "2024/25"
    assert data["meta"]["paging_complete"] and data["results"][0]["table"] == "hours"
    assert invoke("buildings")["results"][1]["fields"]["Saturday"] is None
    labels = SAMPLE.replace("Mon-Fri", "Mon–Fri").replace("Wall Street", "“Wāll–Street”")
    wall = invoke("buildings", page=labels)["results"][1]["fields"]
    assert wall["Car park building"] == "“Wāll–Street”" and wall["Mon-Fri"].endswith("$4.50")
    payment = ("<p>All of our car park buildings except for the library use recognition.</p>"
               "<p>You can pay for parking using:</p><ul><li>Card</li><li>App (library and lots only)</li></ul>"
               "<h2>Off-street car parks</h2><p>Our off-street car parks use <a>Pay By Plate</a>.</p>")
    page = SAMPLE.replace("<html>", "<html>" + payment)
    for kind in ("buildings", "lots"):
        notes = " ".join(invoke(kind, page=page)["meta"]["notes"])
        assert "Card App (library and lots only)" in notes
        assert ("Pay By Plate" in notes) == (kind == "lots")
        assert ("except for the library" in notes) == (kind == "buildings")
    # A damaged payment list must never consume the next list on the page.
    damaged = page.replace("</ul>", "<p>Other services</p><ul><li>Unrelated</li></ul>")
    for kind in ("buildings", "lots"):
        result = invoke(kind, page=damaged)
        assert "Unrelated" not in str(result["meta"]["notes"])
        assert "payment" in str(result["meta"]["notes"]).lower()
        assert result["results"] == invoke(kind)["results"]
    for broken in ("", "TBC", "</td><td>", "<td>"):
        result = invoke(page=SAMPLE.replace("$1.00", broken))
        meta = result["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["returned"] == 2 and meta["total"] == 3
        assert meta["skipped"][0]["name"] == "Demo (hourly)" and meta["skipped"][0]["table"] == "fees"
        assert result["results"][1]["fields"]["Off-street car parks"] == "Demo (per day)"
    hours = '<tr><td>O’Neill</td><td>Road</td><td>Unknown</td><td>One hour</td></tr>'
    partial = invoke(page=SAMPLE.replace("<tr><td>Demo</td>", hours + "<tr><td>Demo</td>"),
                     counts={"lots": (2, 2)})
    assert partial["meta"]["skipped"][0]["name"] == "O’Neill" and len(partial["results"]) == 3
    invoke("street", expected=2)
    invoke(expected=6, today=date(2025, 7, 1))
    invoke("buildings", expected=6, page=SAMPLE.replace("Long stay parks", "Other terms"))
    invoke("buildings", expected=6, page=SAMPLE.replace("Wall Street", "Another"))
    for bad in ("", SAMPLE[:-15], SAMPLE.replace("Nov 2024", "Nov 2025"),
                SAMPLE.replace("2024/25", "2024/26"), SAMPLE.replace("Mon-Fri", "Monday"),
                SAMPLE.replace("Free", "TBC"), SAMPLE.replace("Demo (per day)", "Demo (hourly)"),
                SAMPLE.replace("Three hours", ""), SAMPLE.replace("public holidays", ""), SAMPLE.replace("</tr>", ""),
                SAMPLE.replace("</html>", '<a rel="next">Next</a></html>')):
        invoke(expected=6, page=bad)
    invoke(expected=4, failure=cli.nzfetch.Blocked("403"))
    invoke(expected=5, failure=cli.nzfetch.FetchError("timeout"))
    limited = invoke(expected=4, failure=cli.nzfetch.RateLimited("429", retry_after="60"))
    assert limited["error"]["retry_after"] == "60"


if __name__ == "__main__":
    import cli
    from nztime import NZ
    assert cli.NZ is NZ
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].append("fees, date rollover, missing cells, notes and network failures")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
