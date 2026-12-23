#!/usr/bin/env python3
"""Offline checks for the ACNC charity extract."""
import json
import sys
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
ARGS = ["--name", "vision australia", "--limit", "2", "--json"]


def fixtures():
    package, data = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
    with patch.object(cli, "datetime", wraps=cli.datetime) as clock:
        clock.now.return_value = datetime(2026, 12, 23)

        def run(*responses, args=ARGS):
            with patch.object(cli.nzfetch, "fetch_json", side_effect=responses) as fetch:
                result = cli.run(args)
                for call in fetch.call_args_list:
                    assert call.args[0].startswith(cli.API)
                    assert call.kwargs["allowed_hosts"] == {"data.gov.au"}
                return result

        result = run(package, data)
        a, b = result["results"]
        assert a["legal_name"] == "Vision Australia Limited" and a["size"] is None
        assert a["registration_date"] == "2012-12-03" and a["established_date"] == "2004-01-01"
        assert b["operates_in"]["WA"] == "Y" and b["operates_in"]["NSW"] is None
        assert result["meta"]["latest_data"].startswith("2026-12-21")
        assert result["meta"]["total"] == 10 and result["meta"]["next_offset"] == 2
        print("[PASS] fixture registration dates, nulls and operating states")

        last = deepcopy(data)
        last["result"].update(offset=8)
        meta = run(package, last, args=ARGS + ["--offset", "8"])["meta"]
        assert meta["paging_finished"] and meta["partial"] and meta["next_offset"] is None
        assert run(package, data, args=ARGS + ["--offset", "2"])["error"]["code"] == 6
        exact = deepcopy(data)
        page = exact["result"]
        page.pop("q")
        page.update(filters={"ABN": a["abn"]}, total=1, records=page["records"][:1])
        abn = ["--abn", "67 108 391 831", "--limit", "2"]
        assert run(package, exact, args=abn)["results"] == [a]
        page["records"][0]["ABN"] = None
        assert run(package, exact, args=abn)["error"]["code"] == 6
        print("[PASS] fixture final page, wrong offset and exact ABN")

        for key, value in (("records", []), ("total_was_estimated", True), ("fields", [])):
            bad = deepcopy(data)
            bad["result"][key] = value
            assert run(package, bad)["error"]["code"] == 6
        bad = deepcopy(data)
        del bad["result"]["records"][1]["Charity_Size"]
        assert run(package, bad)["error"]["code"] == 6
        for key, value in (("last_modified", "2024-01-01T00:01"),
                           ("datastore_contains_all_records_of_source_file", False)):
            bad = deepcopy(package)
            bad["result"]["resources"][0][key] = value
            assert run(bad)["error"]["code"] == 6
        print("[PASS] fixture rejects changed, incomplete and stale data")

        empty = deepcopy(data)
        empty["result"].update(records=[], total=0)
        miss = run(package, empty)
        assert miss["results"] == [] and "unknown" in miss["error"]["message"]
        for args in (["--offset", "-1", *ARGS], ["--abn", "A" * 11], ["--name", " "], ["--bad"]):
            assert run(args=args)["error"]["code"] == 2
        print("[PASS] fixture no match and invalid queries")

        assert run(cli.nzfetch.Blocked("blocked"))["error"]["code"] == 4
        assert run(cli.nzfetch.FetchError("HTTP 503"))["error"]["code"] == 5
        error = run(package, cli.nzfetch.RateLimited("HTTP 429", retry_after="15"))["error"]
        assert error["code"] == 4 and error["retry_after"] == "15"
        print("[PASS] fixture blocked, unavailable and rate limited requests")


if __name__ == "__main__":
    audit = audit_skill(ROOT)
    print(json.dumps(audit))
    if not audit["ok"]:
        sys.exit(1)
    fixtures()
