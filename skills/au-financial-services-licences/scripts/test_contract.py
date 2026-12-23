#!/usr/bin/env python3
"""Offline tests for the ASIC licensee CSV."""
import json
import sys
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]


def fixtures():
    sample = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
    text = sample["csv"]
    with patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime(2026, 12, 23)

        def run(*args, csv=text, delta=0, override=None, failure=None):
            data = csv.encode("utf-8-sig")
            package = deepcopy(sample["package"])
            entry = package["result"]["resources"][0]
            entry.update(size=len(data) + delta)
            entry.update(override or {})
            with patch.object(cli.nzfetch, "fetch_json", return_value=package), patch.object(
                    cli.nzfetch, "fetch_bytes", side_effect=[failure or (data, "text/csv", entry["url"])]) as fetch:
                result = cli.run([*args, "--json"])
                if fetch.called:
                    assert fetch.call_args.kwargs["allowed_hosts"] == {"data.gov.au"}
                    assert fetch.call_args.args[0].startswith(cli.PREFIX)
                return result

        data = run("--afsl", "234945")
        row, = data["results"]
        assert row["issued"] == "2003-12-01" and row["published_identifier"] == "48123123124"
        assert len(row["conditions"]) == 4290 and row["conditions"].endswith('"to retail and wholesale clients."')
        assert data["meta"]["latest_data"] == "2026-12-17T07:50"
        assert data["meta"]["source_count"] == 2 and data["meta"]["retrieved_at"].endswith("Z")
        second, = run("--identifier", "38 677 364 537")["results"]
        assert second["afsl"] == "700156" and '","Retail' in second["conditions"]
        assert run("--afsl", "234945", csv=text.replace("48123123124", "0"))["results"][0]["published_identifier"] is None
        print("[PASS] fixture identifiers, source dates and both condition formats")

        args = ["--name", "australia", "--limit", "1"]
        assert run(*args)["meta"]["next_offset"] == 1
        last = run(*args, "--offset", "1")
        assert last["results"] == [second] and last["meta"]["paging_finished"] and last["meta"]["partial"]
        assert run(*args, "--offset", "2")["error"]["code"] == 2
        for bad in (["--name", "Unknown"], ["--identifier", "0"], ["--afsl", "-1"], ["--bad"]):
            assert run(*bad)["error"]["code"] == 2
        print("[PASS] fixture pages, missing names and invalid identifiers")

        for options in (dict(csv=text.replace("AFS_LIC_NAME", "other")), dict(delta=1),
                        dict(csv=text.splitlines()[0]), dict(csv=text.replace("700156", "234945")),
                        dict(csv=text[:-10]), dict(override={"url": "https://example.invalid/"}),
                        dict(override={"description": "AFS Licensee Dataset extract as at 01/01/2025 01:00"})):
            result = run("--afsl", "234945", **options)
            assert result["error"]["code"] == 6 and result["results"] == []
        print("[PASS] fixture malformed, empty, duplicate, stale and incomplete CSV")

        assert run(*args, failure=cli.nzfetch.Blocked("blocked"))["error"]["code"] == 4
        assert run(*args, failure=cli.nzfetch.FetchError("timeout"))["error"]["code"] == 5
        err = run(*args, failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="20"))["error"]
        assert err["code"] == 4 and err["retry_after"] == "20"
        print("[PASS] fixture blocked, unavailable and rate limited requests")


if __name__ == "__main__":
    audit = audit_skill(ROOT)
    print(json.dumps(audit))
    if not audit["ok"]:
        sys.exit(1)
    fixtures()
