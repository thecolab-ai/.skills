#!/usr/bin/env python3
"""Offline GrantConnect examples and failure cases."""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
ARGS = ["--go-id", "go8789", "--json"]
HEALTH = ["--keyword", "health", "--page", "3", "--json"]


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 12, 23, tzinfo=timezone.utc)


def fixtures():
    sample = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
    single, last = sample["single"], sample["last"]

    def run(response=None, args=ARGS):
        with patch.object(cli, "datetime", Clock), patch.object(cli.nzfetch, "fetch_text",
                side_effect=[response]) as fetch:
            result = cli.run(args)
            if response is not None:
                assert fetch.call_count == 1 and fetch.call_args.kwargs["allowed_hosts"] == {cli.HOST}
            else:
                fetch.assert_not_called()
            return result

    data = run(single)
    row, = data["results"]
    assert row["go_id"] == "GO8789" and row["primary_category"] == "Recreation and Sport"
    assert row["closes_at"] == "2027-01-05T17:00+11:00" and data["meta"]["data_date"] is None
    winter = run(single.replace("5-Jan-2027", "5-Jul-2027"))
    assert winter["results"][0]["closes_at"] == "2027-07-05T17:00+10:00"
    assert data["meta"]["total"] == 1 and not data["meta"]["partial"]
    print("[PASS] fixture GO ID, category and seasonal ACT closing offsets")

    data = run(last, HEALTH)
    first, second = data["results"]
    assert first["agency"] == "Department of Education" and second["go_id"] == "GO6427"
    assert first["closes_at"] is None and first["close_label"] == "Ongoing"
    assert data["meta"]["total"] == 32 and data["meta"]["paging_finished"] and data["meta"]["partial"]
    assert run(last, ["--keyword", "health", "--page", "2"])["error"]["code"] == 6
    assert run(last.replace("31-32", "31-33"), HEALTH)["error"]["code"] == 6
    assert run(last.replace("GO6427", "GO6172"), HEALTH)["error"]["code"] == 6
    print("[PASS] fixture ongoing grants, last page and inconsistent counts or repeated IDs")

    for old, new in (("2027", "2025"), ("Close Date", "Time"), ("ACT Local Time", "EST"),
                     ("</html>", ""), ('value="GO8789"', 'value="GO9999"'), ("Agency:", "Body:")):
        result = run(single.replace(old, new))
        assert result["error"]["code"] == 6 and not result["results"]
    empty = single.split("Showing")[0] + "There are no results that match your selection.</html>"
    assert run(empty)["error"]["code"] == 2
    for args in (["--go-id", "1234"], ["--page", "0"], ["--keyword", " "], ["--bad"]):
        assert run(args=args)["error"]["code"] == 2
    print("[PASS] fixture invalid query, no match, changed schema, stale dates and ignored filter")

    assert run(cli.nzfetch.Blocked("403"))["error"]["code"] == 4
    assert run(cli.nzfetch.FetchError("timeout"))["error"]["code"] == 5
    error = run(cli.nzfetch.RateLimited("HTTP 429", retry_after="15"))["error"]
    assert error["code"] == 4 and error["retry_after"] == "15"
    print("[PASS] fixture blocked, unavailable and rate limited requests")


if __name__ == "__main__":
    audit = audit_skill(ROOT)
    print(json.dumps(audit))
    if not audit["ok"]:
        sys.exit(1)
    fixtures()
