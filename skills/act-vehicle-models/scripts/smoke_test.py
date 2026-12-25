#!/usr/bin/env python3
"""Verify ACT vehicle group handling offline and read the complete snapshot live."""
from datetime import datetime, timezone
import json
from pathlib import Path
from unittest.mock import patch

import cli


def offline(rows, *args, count=None, year=2026, dated_empty=False):
    stamp = "2026-12-01T00:00:00.000" if rows or dated_empty else None
    summary = dict(records=str(len(rows) if count is None else count), first_day=stamp, last_day=stamp)
    with patch.object(cli, "fetch", side_effect=[[summary], rows]), patch.object(cli.time, "sleep"), \
            patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime(year, 12, 23, tzinfo=timezone.utc)
        return cli.lookup(args)


def check_fixtures():
    rows = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/rows.json").read_text())
    source = offline(rows)
    assert source["meta"]["partial"] and source["meta"]["paging_complete"]
    assert source["meta"]["returned"] == len(rows) and not source["meta"]["stale"]
    assert any(r["model"] is None and r["emissions_category"] is None for r in source["results"])
    assert any(r["emissions_category"] == "Unrated" for r in source["results"])
    result = offline(rows, "--suburb", " kambah ", "--make", "Toyota", "--emissions-category", "CO2 - B")
    assert result["meta"]["published_subtotal"] == 174 and result["results"][0]["model"] == "YARIS"
    assert offline(rows, "--model", "Model Y")["results"][0]["count"] == 74
    assert offline(rows, year=2027)["meta"]["stale"]
    assert offline(rows, year=2025)["error"]["code"] == 6
    for field in cli.FIELDS:
        assert offline(rows, "--" + field.replace("_", "-"), "nonexistent")["error"]["code"] == 2
        changed = [{k: v for k, v in r.items() if k != field} for r in rows]
        assert offline(changed)["error"]["code"] == 6
    assert offline(rows, "--suburb", " ")["error"]["code"] == 2
    assert offline(rows[:-1], count=len(rows))["error"]["code"] == 6
    empty = offline([])
    assert empty["results"] == [] and "empty snapshot" in empty["error"]["message"]
    assert offline([], dated_empty=True)["error"]["code"] == 6
    for invalid in [[rows[0]] * 20001, [dict(r, count="0") for r in rows]]:
        assert offline(invalid)["error"]["code"] == 6
    for damage in (dict(count="10"), dict(model="\ufffd"), dict(suburb=""), dict(data_as_at="")):
        bad = [dict(rows[0], **damage)] + rows[1:]
        data = offline(bad)
        assert data["meta"]["skipped_count"] == 1 and len(data["results"]) == len(rows) - 1
        assert offline(bad, "--make", "nonexistent")["error"]["code"] == 6
    assert offline(rows + [dict(rows[0], count="500")])["meta"]["skipped_count"] == 2
    for exc, code in [(cli.nzfetch.RateLimited("429", retry_after="30"), 4),
                      (cli.nzfetch.Blocked("blocked"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
        with patch.object(cli, "fetch", side_effect=exc):
            failure = cli.lookup([])
            assert failure["error"]["code"] == code and not failure["results"]
            if isinstance(exc, cli.nzfetch.RateLimited):
                assert failure["error"]["retry_after"] == "30"


def main():
    check_fixtures()
    print("[PASS] fixtures including missing labels, suppression, dates, duplicates and outages")
    data = cli.lookup([])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP] live", data["error"]["message"])
            return 0
        print("[FAIL] live", data["error"])
        return 1
    meta = data["meta"]
    assert meta["paging_complete"] and meta["returned"] + meta["skipped_count"] == meta["total"]
    assert data["results"] and all(r["count"] > 10 for r in data["results"])
    print("[PASS] live", meta["latest_data"], meta["returned"], "groups, skipped", meta["skipped_count"],
          "published subtotal", meta["published_subtotal"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
