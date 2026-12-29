#!/usr/bin/env python3
"""Verify annual ACT crash counts against reduced and live records."""
import argparse
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli


def exercise_fixtures():
    rows = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    view = dict(id=cli.ID, licenseId="CC_40_BY", attribution=cli.OWNER, rowsUpdatedAt=1797950345,
                description="within the ACT from 2015 to 2025 via AFP Crash Report Form",
                columns=[dict(fieldName=k) for k in rows[0]])
    stats = [dict(n="3", located="2", typed="3")]

    def run(code, *args, data=rows, info=view, error=None):
        output = io.StringIO()
        with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli.time, "sleep"), \
                patch.object(cli, "fetch_json", side_effect=error or [info, stats, data]), \
                redirect_stdout(output):
            clock.now.return_value = datetime(2026, 12, 23, tzinfo=timezone.utc)
            assert cli.main([*args, "--json"]) == code, output.getvalue()
        result = json.loads(output.getvalue())
        assert result["meta"]["retrieved_at"].endswith("Z")
        if code:
            assert not result["results"] and result["error"]["code"] == code
        return result

    run(6, "2025", error=[view, [dict(stats[0], next=2)], rows])
    run(6, "2025", info=dict(view, nextPage=2))
    run(6, "2025", error=[view, [dict(stats[0], n=len(rows) + 0.5)], rows])
    old = run(0, "2025", info=dict(view, rowsUpdatedAt=1700000000))
    data = run(0, "2025")
    assert data["meta"]["year_missing_suburb"] == 1 and data["meta"]["partial"]
    assert data["results"][0]["crashes"] == 3 and data["results"][0]["by_type"][0]["crashes"] == 2
    assert run(0, "2025", "--suburb", "Belconnen")["results"][0]["by_severity"] == {"Property damage only": 2}
    for args in (["2026"], ["year"], ["2025", "--suburb", "unknown"]):
        run(2, *args)
    for bad in ([], rows[:2], [dict(row, crash_severity="new") for row in rows],
                [dict(rows[0], crash_date="2024-01-01T00:00:00.000"), *rows[1:]]):
        run(6, "2025", data=bad)
    for odd in ({}, dict(rows[0], crash_severity="new")):
        partial = run(0, "2025", data=[odd, *rows[1:]])
        assert partial["meta"]["skipped"] == 1 and partial["results"][0]["crashes"] == 2

    run(6, "2025", info=dict(view, columns=[]))
    run(4, "2025", error=cli.nzfetch.Blocked("403"))
    run(5, "2025", error=cli.nzfetch.FetchError("timeout"))
    assert run(4, "2025", error=cli.nzfetch.RateLimited("429", retry_after="15"))["error"]["retry_after"] == "15"

    return old


def main():
    exercise_fixtures()
    print("[PASS] fixture: crash counts, filtering, partial rows and outages")
    try:
        result = cli.lookup(argparse.Namespace(year="2025", suburb="City"))
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] network error", exc)
    else:
        row, = result["results"]
        assert sum(row["by_severity"].values()) == row["crashes"] > 0
        assert sum(row["by_road_condition"].values()) == row["crashes"]
        print("[PASS] live 2025 City", row["crashes"])


if __name__ == "__main__":
    main()
