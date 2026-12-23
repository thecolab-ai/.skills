#!/usr/bin/env python3
"""Offline local-time, count, filter and source failure checks."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, NOW, fixture


def invoke(code=0, args=(), payload=SAMPLE, error=None):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_json", return_value=payload, side_effect=error), redirect_stdout(out):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    doc = json.loads(out.getvalue())
    assert doc["meta"]["source_url"] == cli.PAGE and doc["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert doc["error"]["code"] == code and not doc["results"]
    return doc


def check():
    fixture()
    assert invoke(args=["SAMPLETON"])["meta"]["returned"] == 2
    assert invoke(args=["station p2"])["results"][0]["id"] == "2"
    for arg in ("  ", "x", "unknown", ".*"):
        invoke(2, [arg])
    for payload in (None, {}, {"data": None}, {**SAMPLE, "errors": [{}]},
                    {"data": {"result": {"pnrLocations": []}}}):
        invoke(6, payload=payload)
    for field, value in (("messageDate", None), ("messageDate", "2026-12-24T01:30:01"),
                         ("messageDate", "2026-12-24T01:14:59"), ("messageDate", "oops"),
                         ("spots", -1), ("occupancy", 13), ("occupancy", True), ("occupancy", None)):
        sample = deepcopy(SAMPLE)
        sample["data"]["result"]["pnrLocations"][0][field] = value
        doc = cli.parse(sample, "Sampleton", {}, NOW)
        assert doc["meta"]["partial"] and doc["meta"]["unknown_count"] == 1
        assert doc["results"][0]["available"] is None and doc["results"][1]["available"] == 0
    zone = cli.ZoneInfo(cli.ZONE)
    assert cli.reading_time("2026-06-02T10:00:00", zone).hour == 0
    for stamp in ("2026-04-05T02:10:00", "2026-10-04T02:05:00"):
        try:
            cli.reading_time(stamp, zone)
            raise AssertionError("ambiguous time accepted")
        except ValueError:
            pass
    sample = deepcopy(SAMPLE)
    rows = sample["data"]["result"]["pnrLocations"]
    rows.extend([None, {}, rows[0]])
    m = cli.parse(sample, None, {}, NOW)["meta"]
    assert m["returned"] == 3 and m["partial"] and len(m["skipped"]) == m["skipped_count"] == 3
    invoke(4, error=cli.nzfetch.Blocked("challenge"))
    assert invoke(4, error=cli.nzfetch.RateLimited("HTTP 429", retry_after="8"))["error"]["retry_after"] == "8"
    invoke(5, error=cli.nzfetch.FetchError("timeout"))


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    check()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
