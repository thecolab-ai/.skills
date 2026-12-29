#!/usr/bin/env python3
"""Test reach identities, stale dates and unavailable results offline."""
from copy import deepcopy
from datetime import datetime
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, IDS, check_fixture


def response(data, url=cli.URL):
    return json.dumps(data).encode(), "application/json", url


def cases():
    check_fixture()
    with patch.object(cli, "datetime", wraps=datetime) as clock, \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=response(SAMPLE)) as fetch:
        clock.now.return_value = datetime(2026, 12, 23)
        assert cli.request([])["error"]["code"] == 6  # missing 24 reaches
        with patch.object(cli, "REACHES", IDS):
            data = cli.request(["--reach", "WÁGGA"])
            meta = data["meta"]
            assert meta["returned"] == 2 and meta["total"] == 3 and meta["paging_complete"]
            assert not meta["stale"] and data["results"][0]["flow_rate"] == 10152.7
            clock.now.return_value = datetime(2026, 12, 25)
            row, = cli.request(["--reach", "400000610"])["results"]
            assert row["stale"] and row["flow_rate"] == 1363
            for args in (["--page", "2"], ["--reach", "unknown"], ["--reach", ""], ["--reach", "4000"], ["--reach", "40000’0610"]):
                assert cli.request(args)["error"]["code"] == 2
            assert cli.request(["--reach", "Wagga Wagga"])["meta"]["returned"] == 2
            assert cli.request(["--reach", "‘Gūndagai’–Wagga"])["results"][0]["reach_name"] == "Gundagai To Wagga"
            for short, full in (("Carrathoo", "Carrathool"), ("Gogeldri", "Gogeldrie"),
                                ("Puckawidegee", "Puckawidgee"), ("Forest Ck", "Forest Creek")):
                sample = deepcopy(SAMPLE)
                records = sample["water_sources"]["resources"]
                records[0]["reach_name"] = "Source To " + short
                records[1]["reach_name"] = full + " To Destination"
                fetch.return_value = response(sample)
                found = cli.request(["--reach", full])["results"]
                assert len(found) == 2 and found[0]["reach_name"] == records[0]["reach_name"]
                if short == "Puckawidegee":
                    for fragment in ("Puckawide", "awidegee", "Ck"):
                        assert records[0]["reach_name"] in [
                            r["reach_name"] for r in cli.request(["--reach", fragment])["results"]]
            for key, value in (("reach_id", None), ("reach_name", " "), ("flow_rate", None),
                               ("flow_rate", float("nan")), ("flow_rate", -999), ("date", "2026-12-26"),
                               ("unit", "m"), ("date", "not a day")):
                sample = deepcopy(SAMPLE)
                sample["water_sources"]["resources"][0][key] = value
                fetch.return_value = response(sample)
                kept = cli.request([])
                assert len(kept["results"]) == 2 and kept["meta"]["total"] == 3
                assert kept["meta"]["partial"] and kept["meta"]["skipped_count"] == 1
                assert ("Gundagai" if key == "reach_id" else "400000151") in kept["meta"]["skipped"][0]
                assert cli.request(["--reach", "400000151"])["error"]["code"] == 6
            sample = deepcopy(SAMPLE)
            sample["water_sources"]["resources"][0]["flow_rate"] = 0
            fetch.return_value = response(sample)
            assert cli.request([])["results"][0]["flow_rate"] == 0
            sample["water_sources"]["resources"][0]["reach_id"] = "400000152"
            for bad in (sample, {}, dict(SAMPLE, next=2), {"water_sources": dict(SAMPLE["water_sources"], resources=[])}):
                fetch.return_value = response(bad)
                assert cli.request([])["error"]["code"] == 6
            fetch.return_value = response(SAMPLE, cli.URL + "/maintenance")
            assert cli.request([])["error"]["code"] == 6
            for error, code in ((cli.nzfetch.RateLimited("HTTP 429", retry_after="45"), 4),
                                (cli.nzfetch.Blocked("challenge"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
                fetch.side_effect = error
                data = cli.request([])
                assert data["error"]["code"] == code and not data["results"]
                if error.retry_after:
                    assert data["error"]["retry_after"] == "45"


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain("  ’ ") == ""
    result = audit_skill(Path(__file__).resolve().parents[1])
    cases()
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
