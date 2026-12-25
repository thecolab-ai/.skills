#!/usr/bin/env python3
"""Offline directory integrity checks."""
from copy import deepcopy
from datetime import timedelta
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLES, NOW, fixture, check
from contract_test import run_contract_test


def tests():
    empty = fixture("--postcode", "0800", samples=[SAMPLES[0], {"count": 0}, {"features": []}])
    assert "error" not in empty and empty["results"] == []
    assert "Naloxone availability is unknown" in empty["meta"]["warning"]
    # A zero count beside rows that are still listed is not an empty directory.
    assert fixture("--postcode", "0800", samples=[SAMPLES[0], {"count": 0}, SAMPLES[3]])["error"]["code"] == 6
    check()
    for argv in [[], ["--postcode", "800"], ["--postcode", "9999"], ["--locality", " "],
                 ["--locality", "Richmond", "--state", "XY"], ["--locality", "missing"]]:
        assert fixture(*argv)["error"]["code"] == 2
    query = ["--postcode", "0800"]
    assert fixture(*query, now=NOW - timedelta(days=12))["error"]["code"] == 6
    assert "stale" in fixture(*query, now=NOW + timedelta(days=200))["meta"]["warning"]
    assert "stale" in fixture(*query, now=NOW + timedelta(days=90))["meta"]["warning"]
    for edit in [lambda x: x[0]["fields"].pop(), lambda x: x[2].pop("exceededTransferLimit"),
                 lambda x: x[3].update(exceededTransferLimit=True), lambda x: x[3]["features"].pop(),
                 lambda x: x[3]["features"][0]["attributes"].update(OBJECTID=650)]:
        samples = deepcopy(SAMPLES)
        edit(samples)
        assert fixture(*query, samples=samples)["error"]["code"] == 6
    samples = deepcopy(SAMPLES)
    samples[3]["features"][0]["attributes"].pop("Locality")
    data = fixture(*query, samples=samples)
    assert data["meta"]["partial"] and "#1658" in data["meta"]["skipped"][0] and len(data["results"]) == 1
    assert fixture("--locality", "absent", samples=samples)["error"]["code"] == 6
    replies = iter(SAMPLES)

    def fetch(url, **kwargs):
        assert "0800" not in url and "Darwin" not in url
        return json.dumps(next(replies)).encode(), "application/json", url

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch):
        assert cli.lookup(query, NOW)["meta"]["returned"] == 2
    for exc, code in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="20"), 4),
                      (cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=exc):
            reply = cli.lookup(query)
        assert reply["error"]["code"] == code and not reply["results"]
        if exc.retry_after:
            assert reply["error"]["retry_after"] == "20"


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawkes Bay 2026-27") == plain("Hawke’s Bāy 2026–27")
    assert plain("Turkiye") == plain("Türkiye") and not plain(" ’ ")
    tests()
    print("[PASS] per-page totals, order, local filters, dates and outage cases")
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
