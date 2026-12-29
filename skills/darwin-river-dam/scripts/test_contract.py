#!/usr/bin/env python3
"""Cover stale, absent, conflicting and malformed chart readings."""
from contextlib import redirect_stderr, redirect_stdout
from datetime import timedelta
import io
import json
from unittest.mock import patch

import cli
from contract_test import run_contract_test
from smoke_test import NOW, PAGE, SKILL, fixture


def invoke(*args, page=PAGE, failure=None, now=NOW, code=0, final=cli.SOURCE):
    with patch.object(cli, "datetime") as clock, patch.object(
            cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", final), side_effect=failure), redirect_stdout(io.StringIO()) as out:
        clock.now.return_value = now
        assert cli.main([*args, "--json"]) == code
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.SOURCE and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def checks():
    fixture()
    invoke(final=cli.SOURCE + "/")
    invoke(code=6, final=cli.SOURCE + "/other")
    for link in ('<link rel="next" href="?p=2">', '<a rel="nofollow next" href="?p=2">More</a>',
                 '<a href="?page=2">2</a>'):
        invoke(page=PAGE.replace("</html>", link + "</html>"), code=6)
    d = invoke()
    assert d["results"][0]["capacity_percent"] == 102.5
    assert d["meta"]["latest_data"] == "2026-03-07" and d["meta"]["total_readings"] == 7
    assert d["meta"]["paging_complete"] and d["meta"]["listed_dates"] == 5
    older = NOW + timedelta(days=4)
    assert "over two days old" in invoke(now=older)["meta"]["note"]
    row, = invoke("--date", "2026-03-03", now=older)["results"]
    assert row["capacity_percent"] is None and row["conflicting"]
    assert row["published_percentages"] == ["93.20", "93.21"]
    same, = invoke("--date", "2026-03-02")["results"]
    assert same["capacity_percent"] == 93 and not same["conflicting"]
    damaged = PAGE.replace('"93.21"', 'null')
    partial_day, = invoke("--date", "2026-03-03", page=damaged)["results"]
    assert partial_day["capacity_percent"] is None and partial_day["incomplete"]
    assert partial_day["published_percentages"] == ["93.20"] and not partial_day["conflicting"]
    assert invoke(page=damaged)["results"][0]["capacity_percent"] == 102.5
    partial_year, = invoke(page=damaged.replace("2026-03-03", "2025-03-07"))["meta"]["previous_years"]
    assert partial_year["incomplete"] and partial_year["capacity_percent"] is None
    for day in ("2026-03-04", "2026-02-29", "bad"):
        invoke("--date", day, code=2)
    absent = invoke("--date", "2009-12-31", code=2)
    assert "absent from the published chart" in absent["error"]["message"]
    assert absent["meta"]["alerts"] and absent["meta"]["earliest_data"] == "2026-03-02"
    historical = PAGE.replace("2026-03-03", "2025-03-07").replace("2026-03-02", "2024-03-07")
    last_year, before = invoke(page=historical)["meta"]["previous_years"]
    assert last_year["date"] == "2025-03-07" and last_year["capacity_percent"] is None
    assert last_year["published_percentages"] == ["93.20", "93.21"]
    assert before["date"] == "2024-03-07" and before["capacity_percent"] == 93
    assert d["meta"]["previous_years"] == []
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(historical.encode(), "text/html", cli.SOURCE)), \
            patch.object(cli, "datetime") as clock, redirect_stdout(io.StringIO()) as out, \
            redirect_stderr(io.StringIO()) as err:
        clock.now.return_value = NOW
        assert cli.main([]) == 0
        assert "2025-03-07 · unknown" in out.getvalue() and "2024-03-07 · 93.00%" in out.getvalue()
        assert cli.main(["--date", "2009-12-31"]) == 2
        assert "Example notice" in err.getvalue() and "absent from the published chart" in err.getvalue()
    for bad in (PAGE.replace("102.50", "NaN"), PAGE.replace('damid":1', 'damid":2', 1),
                PAGE.replace('damid":1', 'damid":true', 1),
                PAGE.replace("2026-03-07", "2026-03-08"), PAGE.replace("2026-03-07", "bad")):
        partial = invoke(page=bad)
        assert partial["results"][0]["date"] == "2026-03-06"
        assert partial["meta"]["skipped_count"] == 1 and "Levels #1" in partial["meta"]["note"]
        assert partial["meta"]["total_readings"] == 6
        invoke("--date", "2026-03-07", page=bad, code=6)
    partial = invoke(page=PAGE.replace('"93.00"', "null"))
    assert partial["meta"]["skipped_count"] == 2
    assert "previousLevels #4 (2026-03-02)" in partial["meta"]["skipped"]
    reordered = invoke("--date", "2026-03-02", page=PAGE.replace("2026-03-05", "2026-03-02"))
    assert reordered["results"][0]["conflicting"]
    for page in ("", PAGE[:-20], PAGE.replace("previousLevels", "history"), PAGE.replace("%", "m"),
                 PAGE.replace("PWCDamLevels", "other"), PAGE.replace('"level"', '"unknown"'),
                 PAGE.replace('damid":1', 'damid":2')):
        invoke(page=page, code=6)
    invoke(failure=cli.nzfetch.Blocked("403"), code=4)
    invoke(failure=cli.nzfetch.FetchError("timeout"), code=5)
    limited = invoke(failure=cli.nzfetch.RateLimited("429", retry_after="15"), code=4)
    assert limited["error"]["retry_after"] == "15"


if __name__ == "__main__":
    checks()
    raise SystemExit(run_contract_test(SKILL))
