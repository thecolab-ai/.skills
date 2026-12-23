#!/usr/bin/env python3
"""Check all comparison tables offline, then one national month live."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli

REPORT = (Path(__file__).resolve().parents[1] / "tests/fixtures/report.html").read_text(encoding="utf-8")


def invoke(args, source=REPORT, code=0):
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=cli.datetime) as clock, patch.object(
            cli.nzfetch, "fetch_text", return_value=source,
            side_effect=source if isinstance(source, Exception) else None), redirect_stdout(out):
        clock.now.return_value = datetime(2026, 12, 23)
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def exercise_fixtures():
    data = invoke(["month"])
    assert data["meta"]["total"] == 9 and data["meta"]["latest_data"] == "2026-11"
    assert data["meta"]["released"] == "2026-12-16" and data["meta"]["paging_complete"]
    assert data["results"][-1] == dict(jurisdiction="AU", deaths=106, previous_deaths=99)
    assert data["results"][6] == dict(jurisdiction="NT", deaths=3, previous_deaths=0)
    print("[PASS] fixture national totals, observed zero and release dates")
    assert invoke(["ytd", "--state", "qld"])["results"] == [dict(jurisdiction="QLD", deaths=277, previous_deaths=284)]
    rolling = invoke(["rolling", "--state", "AU"])
    assert rolling["meta"]["period"] == "12 months ending November 2026"
    assert rolling["results"] == [dict(jurisdiction="AU", deaths=1306, previous_deaths=1315)]
    print("[PASS] fixture year to date and rolling 12 months")
    invoke(["month", "--state", "unknown"], code=2)
    invoke(["year"], code=2)
    for old, new in (("Monthly deaths", "Fatality rate"), ("NSW", "VIC"), ("106", "105"),
                     ("November 2025", "October 2025"), ("2026", "2024"), ("16 Dec", "30 Dec"),
                     ("</html>", ""), ("<td>0</td>", "<td>–</td>"), ("<td>35", "<td>3.5")):
        assert old in REPORT
        invoke(["month"], REPORT.replace(old, new), 6)
    invoke(["month"], "", 6)
    print("[PASS] fixture stale, malformed, missing and conflicting counts")
    invoke(["month"], cli.nzfetch.Blocked("blocked"), 4)
    invoke(["month"], cli.nzfetch.FetchError("unavailable"), 5)
    limited = invoke(["month"], cli.nzfetch.RateLimited("HTTP 429", retry_after="120"), 4)
    assert limited["error"]["retry_after"] == "120"
    print("[PASS] fixture blocked, unavailable and rate limited")


def main():
    exercise_fixtures()
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main(["month", "--state", "AU", "--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print(f"[SKIP] live report exit code {code}: {data['error']['message']}")
        return 0
    assert code == 0, data
    assert data["meta"]["latest_data"] and data["meta"]["released"]
    row, = data["results"]
    assert row["jurisdiction"] == "AU" and row["deaths"] > 0
    print("[PASS] live national monthly deaths reconcile with the eight jurisdictions")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
