#!/usr/bin/env python3
"""Offline checks for the ASIC company extract."""
import json
import sys
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
ARGS = ["--acn", "000 014 675", "--json"]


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
        current, former = result["results"]
        assert current["ACN"] == "000014675" and current["ABN"] == "88000014675"
        assert current["Current Name Indicator"] == "Y" and current["Date of Deregistration"] is None
        assert former["Current Name"] == current["Company Name"] == "WOOLWORTHS GROUP LIMITED"
        assert former["Current Name Start Date"] == "2017-12-07"
        assert result["meta"]["latest_data"] == "2026-12-22T00:51"
        assert result["meta"]["retrieved_at"].endswith("Z") and result["meta"]["complete"]
        print("[PASS] fixture current and historical names, dates, identifiers and provenance")

        missing = deepcopy(data)
        records = missing["result"]["records"]
        records[0]["ABN"] = "0"
        for blank in (None, ""):
            records[1]["Date of Registration"] = blank
            current, former = run(package, missing)["results"]
            assert current["ABN"] is None and current["Date of Registration"] == "1924-09-22"
            assert former["Date of Registration"] is None
        records[0]["ABN"] = "123"
        assert run(package, missing)["error"]["code"] == 6

        first, second = deepcopy(data), deepcopy(data)
        first["result"].update(limit=1, records=[data["result"]["records"][0]])
        second["result"].update(limit=1, offset=1, records=[data["result"]["records"][1]])
        with patch.object(cli, "PAGE", 1):
            pages = run(package, first, second)
            assert pages["results"] == result["results"] and pages["meta"]["pages"] == 2
            assert run(package, first, first)["error"]["code"] == 6
        print("[PASS] fixture second page and repeated page")

        for key, value in (("records", []), ("total_was_estimated", True), ("fields", [])):
            bad = deepcopy(data)
            bad["result"][key] = value
            assert run(package, bad)["error"]["code"] == 6
        bad = deepcopy(data)
        del bad["result"]["records"][1]["Status"]
        assert run(package, bad)["error"]["code"] == 6
        for key, value in (("description", "Company Dataset extract as at 01/01/2025 00:01"),
                           ("datastore_contains_all_records_of_source_file", False)):
            bad = deepcopy(package)
            bad["result"]["resources"][0][key] = value
            assert run(bad)["error"]["code"] == 6
        print("[PASS] fixture rejects changed, incomplete and stale data")

        empty = deepcopy(data)
        empty["result"].update(filters={"Company Name": "UNKNOWN"}, records=[], total=0)
        miss = run(package, empty, args=["--name", "unknown"])
        assert miss["results"] == [] and "unknown" in miss["error"]["message"]
        for args in (["--acn", "14675"], ["--abn", "A" * 11], ["--name", " "], ["--bad"]):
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
