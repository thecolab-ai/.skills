#!/usr/bin/env python3
"""Offline checks with a shortened NCA report."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "tests/fixtures/report.html").read_text(encoding="utf-8")
NOW = datetime(2026, 12, 23, 10, 30, tzinfo=timezone.utc)


def invoke(code, *args, text=HTML, failure=None):
    out = io.StringIO()
    with patch.object(cli, "fetch_text", return_value=text, side_effect=failure), \
            patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out):
        clock.now.return_value = NOW
        assert cli.main(["--json", *args]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_fixture():
    blank = HTML.split("<tbody>")[0] + "<tbody></tbody>" + HTML.split("</tbody>")[1]
    empty = blank.replace("Showing 2", "Showing 0")
    result = invoke(0, "--location", "Beach", text=empty)
    assert result["results"] == [] and result["meta"]["sample_date"]
    with patch.object(cli, "lookup", return_value=result), redirect_stdout(io.StringIO()) as out:
        assert cli.main([]) == 0
    assert "No notices listed" in out.getvalue()
    for bad in (blank, empty.replace("<tbody>", "<tbody>Unavailable"), "<!--" + empty + "-->",
                empty.replace("</table>", "</table>Unable to load notices")):
        invoke(6, text=bad)
    for final, success in ((cli.URL + "/", True), (cli.URL + "/maintenance", False)):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(HTML.encode(), "text/html", final)):
            result = cli.lookup([])
            if success:
                assert len(result["results"]) == 2
            else:
                assert result["error"]["code"] == 6
    invoke(6, "--location", "Example Bay", text=HTML.replace(">OPEN<", "><"))
    data = invoke(0)
    assert data["meta"]["latest_data"] == "2026-12-17"
    assert data["meta"]["sample_date"] == "2026-12-14"
    assert data["meta"]["total"] == 2 and data["meta"]["paging_complete"]
    # The live page includes an unrelated table below the notices.
    extra = HTML.replace("</html>", "<table><tr><td>Other</td></tr></table></html>")
    assert invoke(0, text=extra)["results"] == data["results"]
    invoke(6, text=extra.replace("</table>", "", 1))
    bay, beach = data["results"]
    assert bay["beach_status"] == "OPEN" and bay["comments"] == "Example comment"
    assert beach["beach_status"] == "CLOSED" and beach["comments"] == "Sample restriction"
    blank = HTML.replace("Example comment", "")
    partial = invoke(0, text=blank)
    assert partial["results"][0]["comments"] is None and partial["results"][1] == beach
    other = invoke(0, "--location", "Sample Beach", text=blank)
    assert other["results"] == [beach] and other["meta"]["partial"]
    assert other["meta"]["unknown_comments"] == ["Example Bay"] and "Example Bay" in other["meta"]["notice"]
    skipped = invoke(0, text=HTML.replace(">OPEN<", "><"))
    assert skipped["meta"]["skipped_count"] == 1 and skipped["results"] == [beach]
    invoke(6, text=HTML.replace(">OPEN<", "><").replace(">CLOSED<", "><"))
    delayed = invoke(0, text=HTML.replace("17 December", "14 December"))
    assert "out of date" in delayed["meta"]["notice"]
    exception = HTML.replace("Example weekly results", "All areas are open except Sample Beach")
    assert invoke(0, text=exception)["results"][1] == beach
    with patch.object(cli, "ZoneInfo", side_effect=cli.ZoneInfoNotFoundError()):
        invoke(3)
    assert invoke(0, "--location", "sample BEACH")["results"] == [beach]
    nearby = HTML.replace("Sample Beach", "Example Bay East (Ferry Terminal)")
    assert invoke(0, "--location", "Example Bay", text=nearby)["results"] == [bay]
    both = invoke(0, "--location", "‘Exāmple’", text=nearby)
    assert len(both["results"]) == 2 and "Partial name" in both["meta"]["notice"]
    assert invoke(0, "--location", "Ferry–Terminal", text=nearby)["results"][0]["beach_status"] == "CLOSED"
    invoke(2, "--location", "amp", text=nearby)
    invoke(2, "--location", "‘ ’", failure=AssertionError("Blank location fetched"))
    damaged = nearby.replace("view-field-status-table-column", "unknown", 1)
    assert invoke(0, text=damaged)["meta"]["skipped"] == ["Example Bay"]
    invoke(6, "--location", "Example Bay", text=damaged)
    extra_row = HTML.split("<tbody>")[1].split("</tr>")[0] + "</tr>"
    repeated = HTML.replace("</tbody>", extra_row + "</tbody>").replace("Showing 2", "Showing 3")
    result = invoke(0, text=repeated)
    assert result["results"] == [beach] and result["meta"]["skipped"] == ["Example Bay"] * 2
    broken_duplicate = repeated.replace(">OPEN<", "><", 1)
    invoke(6, "--location", "Example Bay", text=broken_duplicate)
    assert invoke(0, text=broken_duplicate)["results"] == [beach]
    with_class = nearby.replace('<td headers="view-title', '<td class="site" headers="view-title', 1)
    assert invoke(0, "--location", "Example Bay", text=with_class)["results"] == [bay]
    unknown_title = nearby.replace('headers="view-title-table-column"', '', 1)
    invoke(6, "--location", "Example Bay", text=unknown_title)
    assert invoke(0, text=HTML.replace("<tr>", '<tr class="row">'))["results"] == [bay, beach]


def errors():
    invoke(2, "--location", "unknown")
    invoke(2, "--page", "2")
    for broken in ("", HTML[:-12], HTML + HTML, HTML.replace("Comments", "Changed"),
                   HTML.replace("17 December", "13 December"), HTML.replace("17 December", "24 December"),
                   HTML.replace("Monday", "Tuesday"), HTML.replace("Showing 2", "Showing 3"),
                   HTML + "<a rel = next>", HTML.replace("</table>", ""), HTML.replace("Sample Beach", "Exāmple Bay"),
                   HTML.replace("Sample Beach", "Example Bay"), HTML + '<a rel="next">Next</a>'):
        invoke(6, text=broken)
    invoke(4, failure=cli.nzfetch.Blocked("blocked"))
    invoke(5, failure=cli.nzfetch.FetchError("timeout"))
    limited = invoke(4, failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="60"))
    assert limited["error"]["retry_after"] == "60"


if __name__ == "__main__":
    assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hāwke’s Bay 2026–27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    report = audit_skill(ROOT)
    check_fixture()
    errors()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
