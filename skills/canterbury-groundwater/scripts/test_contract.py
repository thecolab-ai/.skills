#!/usr/bin/env python3
"""Check downloaded well records offline."""
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import BODY, WELL, fixtures
from contract_test import audit_skill


def lookup(body):
    with patch.object(cli.nzfetch, "fetch_text", return_value=body):
        return cli.lookup([WELL])


def failures():
    with patch.object(cli.nzfetch, "fetch_text") as fetch:
        for args in ([], ["../X99/9999"], [WELL, "--limit", "0"], ["X99/2?x=3"]):
            assert cli.lookup(args)["error"]["code"] == 2
        fetch.assert_not_called()
    for bad in ("", "blocked", BODY.replace("X99", "Z99"), BODY.replace("0.75m", "0.75ft"),
                BODY.replace("depth_to_water", "depth"), BODY + '"unclosed',
                BODY.replace("2024", "9999").replace("2025", "9999")):
        data = lookup(bad)
        assert not data["results"] and data["error"]["code"] == 6
    lines = BODY.splitlines()
    for empty in (lines[:3], [lines[0], lines[2]]):
        assert lookup("\n".join(empty))["error"]["code"] == 2
    for bad in ("NaN", "inf", "", "3,4"):
        data = lookup(BODY.replace("0.12", bad))
        assert data["meta"]["partial"] and data["meta"]["omitted_lines"] == [5]
        assert len(data["results"]) == 3 and data["results"][0]["level_m"] == 0
    data = lookup(BODY.replace("Manual", "") + "30 Feb 2025,5,Manual\n21 Sep 2025,")
    assert data["meta"]["partial"] and data["meta"]["omitted_count"] == 2
    assert data["results"][1]["measurement_type"] is None
    for exc, code in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("down"), 5),
                      (cli.nzfetch.IncompleteResponse("short"), 5),
                      (cli.nzfetch.RateLimited("429", retry_after="45"), 4)):
        with patch.object(cli.nzfetch, "fetch_text", side_effect=exc):
            data = cli.lookup([WELL])
            assert data["results"] == [] and data["error"]["code"] == code
            if isinstance(exc, cli.nzfetch.RateLimited):
                assert data["error"]["retry_after"] == "45"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        fixtures()
        failures()
        report["checks"].append("signed levels, stale and damaged CSV")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
