#!/usr/bin/env python3
"""Verify recorded penalties including missing and zero amounts."""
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
    dates = dict(smallest="2021-07-01T00:00:00.000", largest="2026-12-19T00:00:00.000")
    view = dict(id=cli.ID, licenseId="CC_40_BY", attribution="Access Canberra", rowsUpdatedAt=1797948654,
                columns=[dict(fieldName="date", cachedContents=dates)])
    stats = [dict(n="5", amounts="4", tickets="5")]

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

    run(6, "2026-11", error=[view, [dict(stats[0], next=2)], rows])
    run(6, "2026-11", info=dict(view, nextPage=2))
    run(6, "2026-11", error=[view, [dict(stats[0], n=len(rows) + 0.5)], rows])
    old = run(0, "2026-11", info=dict(view, rowsUpdatedAt=1700000000))
    data = run(0, "2026-11", "--location", "Garran")
    assert data["meta"]["infringements"] == 3 and data["meta"]["penalty_aud"] is None
    assert data["results"][0]["penalty_aud"] is None and data["results"][1]["penalty_aud"] == 145
    assert run(0, "2026-11", "--location", "Kingston")["meta"]["penalty_aud"] == 290
    zero = [dict(rows[0], sum_of_penalty_amount="0"), *rows[1:]]
    assert run(0, "2026-11", "--offence", "no parking", data=zero)["meta"]["penalty_aud"] == 145
    zero[1]["sum_of_penalty_amount"] = "0"
    assert run(0, "2026-11", "--offence", "no parking", data=zero)["meta"]["penalty_aud"] == 0
    for args in (["2026-12"], ["year"], ["2026-11", "--location", "unknown"], ["2026-11", "--offence", "missing"]):
        run(2, *args)
    partial = run(0, "2026-11", data=[{}, *rows[1:]])
    assert partial["meta"]["skipped_count"] == 1 and partial["meta"]["infringements"] == 4
    for bad in ([], rows[:2], [rows[1], *rows[1:]], [dict(rows[0], sum_of_penalty_amount=None), *rows[1:]],
                [dict(rows[0], infringement_count="9"), *rows[1:]]):
        run(6, "2026-11", data=bad)

    run(4, "2026-11", error=cli.nzfetch.Blocked("403"))
    run(5, "2026-11", error=cli.nzfetch.FetchError("timeout"))
    assert run(4, "2026-11", error=cli.nzfetch.RateLimited("429", retry_after="15"))["error"]["retry_after"] == "15"

    return old

if __name__ == "__main__":
    exercise_fixtures()
    try:
        result = cli.lookup(argparse.Namespace(month="2026-11", location=None, offence=None))
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] network error", exc)
    else:
        count = result["meta"]["infringements"]
        assert sum(r["infringements"] for r in result["results"]) == count > 0
        print("[PASS] 2026-11 ACT", count)
