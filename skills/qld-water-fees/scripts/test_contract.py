#!/usr/bin/env python3
"""Exercise annual water fee lookups and catalogue failures offline."""
import csv
import hashlib
import io
import json
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]


def check_fixtures():
    sample = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))
    rows = sample["rows"]

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return instant.astimezone(tz)

    instant = datetime(2026, 6, 30, 14, tzinfo=timezone.utc)

    def run(*args, expected=0, failure=None, change=None, truncate=False, split=False, final=None):
        resource = sample["resource"].copy()
        stream = io.StringIO(newline="")
        csv.writer(stream).writerows(rows)
        body = stream.getvalue().encode()
        resource.update(hash=hashlib.md5(body, usedforsecurity=False).hexdigest())
        resource.update(change or {})
        dataset = dict(id=cli.PACKAGE, license_title=cli.LICENCE, resources=[resource] * (2 if split else 1))
        payload = (body[:-20] if truncate else body, "application/csv", final or resource["url"])
        with patch.object(cli, "datetime", Clock), patch.object(cli.nzfetch, "fetch_json", return_value=dict(success=True, result=dataset)), \
                patch.object(cli.nzfetch, "fetch_bytes", side_effect=[failure or payload]):
            result = cli.lookup(list(args))
        assert result.get("error", {}).get("code", 0) == expected, result.get("error")
        assert result["meta"]["retrieved_at"].endswith("Z")
        if expected:
            assert not result["results"]
        return result

    complete = run()
    meta = complete["meta"]
    assert not meta["partial"] and meta["total"] == 9 and meta["paging_complete"]
    assert meta["latest_data"] == "FY 2026-27" and meta["csv_modified"] == "2026-06-30"
    assert [r["fee"] for r in run("--item", "WATER LICENCE")["results"]] == ["$156.24", "$98.34", "$0.00"]
    assert len(run("--item", "per cubic metre", expected=2)["results"]) == 0
    assert len(run("--item", "each cubic metre")["results"]) == 3
    assert run("--product", "7556")["results"][0]["fee"] == "$1,264.43"
    assert run("--product", "36,771")["results"][0]["gst_code"] is None
    run("--product", "1,23", expected=2)
    run("--product", "999999", expected=2)
    run("--item", " ", expected=2)
    run(change={"description": "FY 2025-26 data"}, expected=6)
    instant = datetime(2027, 6, 30, 13, 59, tzinfo=timezone.utc)
    assert run()["meta"]["latest_data"] == "FY 2026-27"
    instant = datetime(2027, 6, 30, 14, tzinfo=timezone.utc)
    run(expected=6)
    instant = datetime(2026, 12, 23, tzinfo=timezone.utc)
    run(split=True, expected=6)
    run(truncate=True, expected=6)
    run(change={"last_modified": "2099-01-01T10:00:00"}, expected=6)
    assert "400 days old" in run(change={"last_modified": "2000-01-01T00:00:00"})["meta"]["scope"]
    run(change={"url": "https://example.org/other.csv"}, expected=6)
    run(expected=4, failure=cli.nzfetch.Blocked("403"))
    run(expected=5, failure=cli.nzfetch.FetchError("unavailable"))
    # The portal redirects a download to its file store. Any other destination is refused.
    resource = sample["resource"]
    name = resource["id"] + "/" + resource["url"].rpartition("/")[2] + "?ETag=1"
    run(final=cli.HOST + "/ckan-opendata-attachments-prod/resources/" + name)
    for final in (cli.HOST + "/", cli.HOST + "/store/resources/other" + name, "https://example.org/a/resources/" + name):
        run(final=final, expected=6)
    error = run(expected=4, failure=cli.nzfetch.RateLimited("429", retry_after="40"))
    assert error["error"]["retry_after"] == "40"
    rows[1][0] = "2357"
    rows[3][2] = ""
    rows[4][3] = "?"
    result = run()
    assert result["meta"]["partial"] and result["meta"]["skipped_count"] == 4
    assert [r["data_row"] for r in result["meta"]["skipped_rows"]] == [1, 2, 3, 4]
    run("--product", "2357", expected=6)
    rows[0][0] = "Other"
    run(expected=6)
    rows[:] = [cli.FIELDS]
    empty = run()
    assert empty["results"] == [] and empty["meta"]["total"] == 0
    from contract_test import assert_empty_text
    with patch.object(cli, "lookup", return_value=empty):
        assert_empty_text(cli.main, [], "Current charges unknown")
    rows.append(["?"])
    run(expected=6)
    rows.clear()
    run(expected=6)


if __name__ == "__main__":
    with patch.object(cli.time, "sleep") as pause:
        assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
        assert not cli.plain(" ’ ")
        report = audit_skill(ROOT)
        check_fixtures()
        print(json.dumps(report))
        pause.assert_any_call(10)
    raise SystemExit(0 if report["ok"] else 1)
