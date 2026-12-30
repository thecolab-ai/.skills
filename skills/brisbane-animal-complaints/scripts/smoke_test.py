#!/usr/bin/env python3
"""Check quarter and category totals before one live export."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli


def run(*args):
    with redirect_stdout(io.StringIO()) as buf:
        code = cli.main([*args, "--json"])
    data = json.loads(buf.getvalue())
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def fixtures():
    rows = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())
    info = {"dataset_id": "animal-related-complaints", "data_visible": True,
            "metas": {"default": {"data_processed": "2026-10-15T06:34:16Z", "records_count": 8}}}
    periods = {"total_count": 1, "results": [{"quarter": "2026-q3", "reports": 8}]}
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli, "fetch_json") as fetch:
        clock.now.return_value = datetime.fromisoformat("2026-12-23T12:00:00+00:00")
        assert run("--quarter", "2026-Q5")[0] == 2
        assert run("--suburb", " ")[0] == 2
        fetch.assert_not_called()
        fetch.side_effect = [info, periods, rows]
        code, result = run("--suburb", "Albion", "--quarter", "2026-Q3")
        assert code == 0 and result["meta"]["matched_reports"] == 7
        assert result["meta"]["reports_without_suburb"] == 1
        assert result["results"][0]["reports"] == 4 and len(result["results"]) == 4
        assert any(r["category_reporting_level"] is None for r in result["results"])
        fetch.side_effect = [info, periods, rows]
        assert run()[1]["meta"]["matched_reports"] == 8
        fetch.side_effect = [info, periods, rows]
        assert run("--suburb", "Albi")[0] == 2
        fetch.side_effect = [info, periods]
        assert run("--quarter", "2016-Q1")[0] == 2
        for bad in ([], rows[:-1], [rows[0]]*8,
                    rows[:-1]+[dict(rows[-1], quarter="2025-q1")]):
            fetch.side_effect = [info, periods, bad]
            assert run()[0] == 6
        fetch.side_effect = [info, periods, rows[:-1] + [{}]]
        partial = run()[1]["meta"]
        assert partial["matched_reports"] == 7 and partial["skipped_count"] == 1
        fetch.side_effect = [info, dict(periods, total_count=2)]
        assert run()[0] == 6
        for bad in (dict(periods, next="page2"), dict(periods, error="Maintenance")):
            fetch.side_effect = [info, bad, rows]
            assert run()[0] == 6
        clock.now.return_value = datetime.fromisoformat("2027-10-15T00:00:00+00:00")
        fetch.side_effect = [info, periods, rows]
        stale = run()[1]
        for exc, code in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                          (cli.nzfetch.UnexpectedReply("bad JSON"), 6)):
            fetch.side_effect = exc
            assert run()[0] == code
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="30")
        assert run()[1]["error"]["retry_after"] == "30"
    return stale


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture totals, missing suburb, filters, stale and incomplete exports")
    code, data = run()
    if code in (4, 5):
        print("[SKIP] live", data["error"]["message"])
    else:
        assert code == 0, data.get("error")
        assert sum(r["reports"] for r in data["results"]) + data["meta"]["skipped_count"] == data["meta"]["quarter_reports"] > 0
        print("[PASS] live complaint counts", data["meta"]["quarter"], data["meta"]["matched_reports"])
