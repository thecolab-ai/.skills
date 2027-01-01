#!/usr/bin/env python3
"""Exercise the eventing calendar and date warnings."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli


def run(*args):
    with redirect_stdout(io.StringIO()) as buf:
        code = cli.main([*args, "--json"])
    data = json.loads(buf.getvalue())
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return code, data


def fixtures():
    from datetime import datetime
    sample = (Path(__file__).resolve().parents[1] / "tests/fixtures/calendar.html").read_text()
    with patch.object(cli, "fetch_page", return_value=sample) as fetch, patch.object(cli, "datetime") as now:
        now.now.return_value = datetime(2027, 6, 1)
        code, data = run("--search", "donovan")
        assert code == 0 and data["meta"]["listed"] == 13 and "Historical" in data["meta"]["warning"]
        dec, jan = data["results"]
        assert dec["note"] == "Cancelled" and dec["schedule_url"].endswith(".pdf")
        assert jan["month_heading"] == "2027-01" and jan["note"] is None and jan["schedule_url"] is None
        for month in ("2026-10", "2026-11"):
            assert run("--month", month)[1]["results"][0]["date_warning"]
        assert run("--search", "Timberlands")[1]["results"][0]["levels"] is None
        for args in [("--search", "unknown"), ("--month", "2025-11"), ("--search", "")]:
            assert run(*args)[0] == 2
        for before, after in [("July", ""), ("</html>", ""), ("2027</td>", "2026</td>"),
                              ("</table>", '</table><a rel="next">'), ("<td>18", '<td rowspan="2">18')]:
            fetch.return_value = sample.replace(before, after)
            assert run()[0] == 6
        for exc, code in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="20"), 4),
                          (cli.nzfetch.Blocked("HTTP 403"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
            fetch.side_effect = exc
            assert run()[0] == code


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture dates, filters and failures")
    code, data = run()
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(1)
    else:
        assert data["meta"]["listed"] == len(data["results"])
        print("[PASS] live eventing table", data["meta"]["listed"])
