#!/usr/bin/env python3
"""Exercise ACT fleet totals and missing motive power."""
import argparse
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli


def exercise_fixtures():
    rows = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())

    def metadata(data):
        columns = []
        for field in ("date", "vehicle_body_type", "motive_power", "count"):
            stats = dict(count=str(len(data)), non_null=str(sum(field in r for r in data)))
            if field == "date" and data:
                stats["largest"] = "2026-12-01T00:00:00.000"
            columns.append(dict(fieldName=field, cachedContents=stats))
        return dict(id=cli.DATASET, licenseId="CC_40_BY", attribution="Access Canberra",
                    rowsUpdatedAt=1796137464, columns=columns)

    def run(code, *args, data=rows, error=None, today=datetime(2026, 12, 23), view=None):
        output = io.StringIO()
        with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli.time, "sleep"), \
                patch.object(cli.nzfetch, "fetch_json", side_effect=error or [view or metadata(data), data]), \
                redirect_stdout(output):
            clock.now.return_value = today
            assert cli.main([*args, "--json"]) == code, output.getvalue()
        result = json.loads(output.getvalue())
        assert result["meta"]["retrieved_at"].endswith("Z")
        if code:
            assert not result["results"] and result["error"]["code"] == code
        return result

    data = run(0, "--fuel", "electric")
    assert data["meta"]["groups"] == 3 and data["meta"]["matching_vehicles"] == 21173
    assert data["meta"]["snapshot"] == "2026-12-01"
    trailer, = run(0, "--month", "2024-05", "--type", "heavy trailer")["results"]
    assert trailer["motive_power"] is None and trailer["vehicles"] == 439
    assert sum(r["motive_power"] is None for r in run(0)["results"]) == 4
    for args in (("--month", "2026-11"), ("--month", "bad"), ("--type", "cars"), ("--fuel", "EV")):
        run(2, *args)
    assert "empty register" in run(6, data=rows[:0])["error"]["message"]
    for bad in (rows + rows[:1], [dict(rows[0], count="-1"), *rows[1:]], [{}]):
        run(6, data=bad)
    run(6, data=rows[:-1], view=metadata(rows))
    missing = [{k: v for k, v in rows[1].items() if k != "motive_power"}]
    invalid = metadata(missing)
    invalid["columns"][2]["cachedContents"]["non_null"] = False
    run(6, data=missing, view=invalid)
    old = run(0, today=datetime(2027, 3, 10))
    run(4, error=cli.nzfetch.Blocked("403"))
    run(5, error=cli.nzfetch.FetchError("timeout"))
    assert run(4, error=cli.nzfetch.RateLimited("429", retry_after="15"))["error"]["retry_after"] == "15"

    return old

if __name__ == "__main__":
    exercise_fixtures()
    try:
        result = cli.lookup(argparse.Namespace(month="2024-05", type=None, fuel="Electric"))
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] network error", exc)
    else:
        assert all(r["motive_power"] == "Electric" for r in result["results"])
        print("[PASS] live 2024-05 Electric", result["meta"]["matching_vehicles"])
