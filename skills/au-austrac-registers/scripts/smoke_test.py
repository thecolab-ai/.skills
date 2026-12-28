#!/usr/bin/env python3
"""Check AUSTRAC page integrity offline, then one live search."""
from copy import deepcopy
import json
from pathlib import Path
from unittest.mock import patch

import cli


def fixtures():
    sample = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
    payload = json.loads(sample.read_text(encoding="utf-8"))

    def query(page=1):
        def reply(url, **kwargs):
            return json.dumps(payload).encode(), "application/json", url

        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply) as fetch:
            data = cli.run(["vasp", "Example", "--page", str(page), "--json"])
            assert fetch.call_args.args[0].startswith(cli.REGISTERS["vasp"] + "remitters/?")
            return data

    result = query()
    assert result["meta"]["data_date"] is None and result["meta"]["retrieved_at"].endswith("Z")
    assert result["results"][0]["trading_names"] == ["Example"]
    assert result["results"][0]["conditions_indicator"] == "not shown"
    assert query(2)["error"]["code"] == 6
    content = payload["content"]
    row = content["data"][0]
    row["conditions"] = ["example"]
    assert query()["results"][0]["conditions_indicator"] == "shown"
    content["totalCount"] = 21
    assert query()["error"]["code"] == 6
    link = payload["_links"]["self"]
    link["href"] = link["href"].replace("page=0", "page=1")
    assert query(2)["meta"]["paging_finished"] and query(2)["meta"]["partial"]
    content["totalCount"] = 200
    content["data"] = [deepcopy(row) for _ in range(20)]
    del content["data"][1]["legalName"]
    meta = query(2)["meta"]
    assert meta["cap_reached"] and meta["next_page"] == 3 and not meta["paging_finished"]
    assert meta["skipped_count"] == 1 and meta["skipped"][0]["position"] == 22
    content.update(data=[], totalCount=0)
    assert query(2)["error"]["code"] == 2
    del content["data"]
    assert query(2)["error"]["code"] == 6
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        for args in (["other", "abc"], ["vasp", "ab"], ["remittance", "1234"], ["vasp", "abc", "--page", "0"]):
            assert cli.run(args)["error"]["code"] == 2
        fetch.assert_not_called()
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
        error = cli.run(["vasp", "Example"])["error"]
        assert error["code"] == 4 and error["retry_after"] == "120"
        fetch.side_effect = cli.nzfetch.Blocked("blocked")
        assert cli.run(["vasp", "Example"])["error"]["code"] == 4
        fetch.side_effect = cli.nzfetch.FetchError("down")
        assert cli.run(["vasp", "Example"])["error"]["code"] == 5


def main():
    fixtures()
    print("[PASS] fixture register, pagination, errors and cap")
    data = cli.run(["vasp", "crypto"])
    if "error" in data:
        error = data["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    assert all(row["legal_name"] for row in data["results"])
    assert data["meta"]["total"] >= len(data["results"])
    print("[PASS] live VASP search", data["meta"]["returned"], "returned")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
