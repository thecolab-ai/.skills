#!/usr/bin/env python3
"""Exercise the published edition, complete coverage and missing values offline."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import CODES, SAMPLE, fixtures


def run(code, *args, data=SAMPLE, ms=1783389090064, error=None, final=cli.URL):
    layer = {"editingInfo": {"dataLastEditDate": ms}}
    replies = [(json.dumps(layer).encode(), "application/json", cli.ROOT + "?f=json"),
               (json.dumps(data).encode(), "application/json", final)]
    with patch.object(cli, "CODES", CODES), patch.object(cli.nzfetch, "fetch_bytes", side_effect=error or replies):
        result = cli.read([*args, "--json"])
    assert result.get("error", {}).get("code", 0) == code, result
    assert result["meta"]["source_url"] == cli.URL and result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert not result["results"]
    return result


def check():
    fixtures()
    data = run(0, "--region", "Plenty")
    assert data["meta"]["total_authorities"] == 3 and data["meta"]["returned"] == 1
    assert data["meta"]["latest_data"] == "2026" and data["meta"]["observation_period"] is None
    assert data["results"][0]["total_delay_hours"] is None
    assert run(0, "--authority", "Taupō")["results"] == run(0, "--authority", "021")["results"]
    assert cli.show(None) == "unknown" and cli.show(0) == 0
    run(2, "--region", " ")
    run(2, "--authority", "unknown")
    run(2, "--region", "Taupo")
    run(6, ms=1600000000000)
    run(6, data=dict(SAMPLE, exceededTransferLimit=True))
    run(6, data=dict(SAMPLE, next="more"))
    run(5, data={"error": {"code": 500}})
    # A filtered empty reply cannot stand in for the full historical edition.
    empty = Path(__file__).resolve().parents[1] / "tests/fixtures/empty-filter.json"
    run(6, data=json.loads(empty.read_text()))
    run(6, data=dict(features=[]))
    run(6, final=cli.URL.replace("where=1%3D1&", ""))
    run(0, final=cli.URL.replace("?", "/?").replace("%2C", ","))
    run(6, data=dict(features=SAMPLE["features"][:-1]))
    bad = deepcopy(SAMPLE)
    bad["features"][0]["attributes"]["TA_code"] = "026"
    run(6, data=bad)
    auckland = deepcopy(SAMPLE)
    auckland["features"][0]["attributes"]["REGION"] = "Auckland"
    found = run(0, "--region", "Auckland Region", data=auckland)
    assert found["meta"]["returned"] == 1 and found["results"][0]["rank_del_km"] == 2
    assert "rank_del_km" in cli.URL and data["results"][0]["rank_del_km"] is None
    # The original six-column reply still contains both delay measures.
    legacy = deepcopy(SAMPLE)
    for feature in legacy["features"]:
        del feature["attributes"]["rank_del_km"]
    old = run(0, data=legacy)
    assert [r["total_delay_hours"] for r in old["results"]] == [100.25, 0, None]
    assert all(r["rank_del_km"] is None for r in old["results"])
    assert "rank field missing" in old["meta"]["notice"]
    for key, value in (("TA_code", None), ("rank_del_km", False), ("dataset_year", 2024), ("total_delay_hours", -1),
                       ("delay_per_km_sec", True), ("REGION", "")):
        bad = deepcopy(SAMPLE)
        bad["features"][0]["attributes"][key] = value
        partial = run(0, data=bad)
        meta = partial["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and "Far North" in meta["skipped"][0]
        assert meta["total_authorities"] == 3 and meta["returned"] == 2
        run(6, "--authority", "Far North", data=bad)
    bad = deepcopy(SAMPLE)
    del bad["features"][1]["attributes"]["total_delay_hours"]
    partial = run(0, data=bad)
    assert "Taupo" in partial["meta"]["skipped"][0]
    with redirect_stdout(io.StringIO()) as out, patch.object(cli, "read", return_value=partial):
        assert cli.main([]) == 0
    assert "Skipped 1" in out.getvalue() and "Taupo" in out.getvalue() and "rank 2" in out.getvalue()
    bad["features"][1] = None
    assert "row 2" in run(0, data=bad)["meta"]["skipped"][0]
    run(6, data={"features": [None] * 3})
    run(4, error=cli.nzfetch.Blocked("403"))
    run(5, error=cli.nzfetch.FetchError("timeout"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert run(4, error=limited)["error"]["retry_after"] == "120"


def check_api_errors():
    from io import StringIO

    def response(url, **options):
        body = {"error": {"code": status, "message": "Service error", "details": []}}
        return json.dumps(body).encode(), "application/json", url

    for status, expected in ((429, 4), (403, 4), (503, 5), (400, 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=response), redirect_stdout(StringIO()) as out:
            assert cli.main(["--json"]) == expected, out.getvalue()
        assert json.loads(out.getvalue())["error"]["code"] == expected


if __name__ == "__main__":
    check_api_errors()
    assert cli.plain("Hawke’s  Bay–Ōtaki") == cli.plain("Hawkes Bay-Otaki") == "hawkes bay otaki"
    report = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(report))
    if not report["ok"]:
        raise SystemExit(1)
    check()
    print("[PASS] fixture coverage, units, edition and errors")
