#!/usr/bin/env python3
"""Offline checks for the ASIC business name extract."""
import json
import sys
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
ARGS = ["--abn", "88 000 014 675", "--limit", "2", "--json"]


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
        assert a["business_name"] == "BIG W" and a["former_state_number"] == "BN98077735"
        assert a["name_status"] == "Registered" and a["former_state"] == "NSW"
        assert b["business_name"] == "Everyday Gifting" and b["former_state"] is None
        assert "BN_REG_DT" not in result["meta"]["source_url"]
        assert result["meta"]["latest_data"] == "2026-12-23T06:35"
        assert result["meta"]["total"] == 47 and result["meta"]["next_offset"] == 2
        print("[PASS] fixture business names, status, former number and extract date")

        last = deepcopy(data)
        last["result"].update(offset=45)
        meta = run(package, last, args=ARGS + ["--offset", "45"])["meta"]
        assert meta["paging_finished"] and meta["partial"] and meta["next_offset"] is None
        assert run(package, data, args=ARGS + ["--offset", "2"])["error"]["code"] == 6
        names = deepcopy(data)
        page = names["result"]
        page["records"][0]["BN_ABN"] = None
        assert run(package, names)["error"]["code"] == 6
        page.pop("filters")
        page.update(q={"BN_NAME": "BIG W"}, total=1, records=page["records"][:1])
        search = run(package, names, args=["--name", "BIG W", "--limit", "2"])
        assert search["results"][0]["abn"] is None
        print("[PASS] fixture final page, wrong offset and withheld ABN")

        for key, value in (("records", []), ("total_was_estimated", True), ("fields", [])):
            bad = deepcopy(data)
            bad["result"][key] = value
            assert run(package, bad)["error"]["code"] == 6
        bad = deepcopy(data)
        del bad["result"]["records"][1]["BN_STATUS"]
        assert run(package, bad)["error"]["code"] == 6
        for key, value in (("description", "Business Names Dataset extract as at 01/01/2024 06:35"),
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
