#!/usr/bin/env python3
"""Check meter completeness and geographic filtering against a fixed clock."""
from contextlib import redirect_stdout
from copy import deepcopy
from datetime import datetime, timezone
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, fixtures


class Clock(datetime):
    @classmethod
    def now(cls, tz):
        return cls(2026, 12, 23, tzinfo=timezone.utc)


def run(code, *args, data=SAMPLE["data"], layer=SAMPLE["layer"], error=None):
    if not any(a.startswith("--format") for a in args):
        args = (*args, "--json")
    replies = [layer, {"objectIds": [1, 2, 9, 42]}, data]
    out = io.StringIO()
    with patch.object(cli, "datetime", Clock), redirect_stdout(out), patch.object(
            cli.nzfetch, "fetch_json", side_effect=error or replies):
        assert cli.main(args) == code, out.getvalue()[:300]
    result = json.loads(out.getvalue())
    assert result["meta"]["source_url"] and result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert not result["results"] and result["error"]["code"] == code
    return result


def check():
    fixtures()
    info = run(0, "--format", "json")["meta"]
    assert info["total"] == 4 and info["removed"] == 1 and info["returned"] == 3
    assert info["tariff_unit"] == "NZD per hour" and info["latest_data"].startswith("2026-11")
    assert len(run(0, "--query", "brecon", "--format=json")["results"]) == 1
    geo = run(0, "--bbox", "168.661,-45.034,168.662,-45.032", "--format", "geojson")
    assert len(geo["features"]) == 1 and geo["features"][0]["properties"]["objectid"] == 42
    assert geo["features"][0]["geometry"]["coordinates"] == [168.66131202566703, -45.03279673858535]
    run(2, "--query", " ")
    run(2, "--query", "unknown", "--format=json")
    run(2, "--bbox", "1,2,3,4")
    run(2, "--bbox", "nan,2,3,4")
    run(6, data={"error": {"code": 500}})
    run(6, data=dict(SAMPLE["data"], exceededTransferLimit=True))
    run(6, data=dict(SAMPLE["data"], features=SAMPLE["data"]["features"][:-1]))
    run(6, data=dict(SAMPLE["data"], spatialReference={"wkid": 2193}))
    run(6, layer=dict(SAMPLE["layer"], fields=[dict(name="tariff", alias="Per day")]))
    for ms in (1600000000000, 1890000000000):
        run(6, layer=dict(SAMPLE["layer"], editingInfo=dict(dataLastEditDate=ms)))
    for field, value in (("objectid", 42), ("tariff", -1), ("public_hol_free", "Maybe"),
                         ("asset_status", None), ("hours_of_operation", "25:00 to 27:00")):
        data = deepcopy(SAMPLE["data"])
        data["features"][0]["attributes"][field] = value
        run(6, data=data)
    run(4, error=cli.nzfetch.Blocked("403"))
    run(5, "--format", "json", error=cli.nzfetch.FetchError("timeout"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert run(4, error=limited)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(report))
    if not report["ok"]:
        raise SystemExit(1)
    check()
    print("[PASS] fixture ID reconciliation, units, exclusions, clock and errors")
