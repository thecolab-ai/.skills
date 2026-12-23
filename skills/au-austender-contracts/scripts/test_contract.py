#!/usr/bin/env python3
"""Offline AusTender notice and amendment checks."""
import json
import sys
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
ARGS = ["cn4128968", "--json"]


def fixtures():
    sample = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())["package"]

    def run(response=None, args=ARGS):
        with patch.object(cli.nzfetch, "fetch_json", side_effect=[response]) as fetch:
            result = cli.run(args)
            if response is not None:
                assert fetch.call_count == 1 and fetch.call_args.kwargs["allowed_hosts"] == {cli.HOST}
                assert fetch.call_args.args[0] == sample["uri"]
            else:
                fetch.assert_not_called()
            return result

    data = run(sample)
    base, first, final = data["results"]
    assert base["agency"] == "National Health Funding Body" and base["supplier_abn"] == "95630287544"
    assert base["start_act"] == "2025-01-15" and base["end_act"] == "2028-01-14"
    assert [row["amount"] for row in data["results"]] == ["47300.00", "94600.00", "141900.00"]
    assert first["released_at"] == final["released_at"] == data["meta"]["latest_data"]
    assert final["version"] == "CN4128968-A2" and data["meta"]["total"] == 3
    assert run(dict(sample, releases=sample["releases"][::-1]))["results"] == data["results"]
    print("[PASS] fixture parties, ACT dates and separate AUD versions with tied release dates")

    for indexes in ([], [0, 1], [1, 2], [0, 2], [0, 1, 1, 2]):
        bad = dict(sample, releases=[sample["releases"][i] for i in indexes])
        assert run(bad)["error"]["code"] == 6
    assert run(dict(sample, links={"next": "unexpected"}))["error"]["code"] == 6
    print("[PASS] fixture missing base, skipped or duplicate amendments, missing last release and paging")

    for path, value in [
        (["uri"], "wrong"), (["releases", 1, "date"], "2001-01-01T00:00:00Z"),
        (["releases", 1, "contracts", 0, "value", "currency"], "USD"),
        (["releases", 0, "contracts", 0, "value"], {"currency": "AUD", "cost": "10"}),
        (["releases", 0, "contracts", 0, "id"], "CN9999999"),
        (["releases", 0, "awards", 0, "suppliers", 0, "name"], "other"),
        (["releases", 1, "contracts", 0, "amendments", 0, "releaseID"], "other"),
    ]:
        bad = deepcopy(sample)
        target = bad
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = value
        result = run(bad)
        assert result["error"]["code"] == 6 and not result["results"]
    unknown = cli.nzfetch.UnexpectedReply("HTTP 400")
    unknown.status = 400
    assert run(unknown)["error"]["code"] == 2
    for args in (["CN42-A1"], ["unknown"], ["--bad"], []):
        assert run(args=args)["error"]["code"] == 2
    print("[PASS] fixture invalid notice, changed schema, inconsistent dates and mismatched records")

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
