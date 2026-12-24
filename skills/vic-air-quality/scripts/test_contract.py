#!/usr/bin/env python3
"""Exercise the EPA feeds and error envelopes offline."""
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLES, fixture, check
from contract_test import run_contract_test


def tests():
    check()
    for argv in [("sites", "--region", "nowhere"), ("sites", "--site", " "), ("sites", "--site", "xyz"),
                 ("forecasts", "--site", "Mildura"), ("forecasts", "--region", "xyz"), ("other",)]:
        assert fixture(*argv, "--json")["error"]["code"] == 2
    assert fixture("sites", "--region", "mallee")["meta"]["returned"] == 2
    for cmd in SAMPLES:
        for response in [[], {"next": "page2"}, [None], [dict(r, until="2025-01-01T12:00:00Z") for r in SAMPLES[cmd]]]:
            assert fixture(cmd, samples={cmd: response})["error"]["code"] == 6
        partial = fixture(cmd, samples={cmd: [dict(SAMPLES[cmd][0], since=""), *SAMPLES[cmd][1:]]})
        assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1
        assert len(partial["results"]) == len(SAMPLES[cmd])-1
    from smoke_test import NOW
    with patch("smoke_test.NOW", NOW + cli.timedelta(days=1)):
        old = fixture("sites")
        assert old["meta"]["partial"] and "Stale" in old["results"][0]["issues"][-1]
    expired = dict(SAMPLES["forecasts"][0], until="2026-12-23T14:00:00Z")
    assert "Expired" in fixture("forecasts", samples={"forecasts": [expired]})["results"][0]["issues"][-1]
    samples = deepcopy(SAMPLES)
    reading = samples["sites"][0]["parameters"]["Particles|1HR_AV"][0]
    reading.update(averageValue="0", healthAdvice="No data")
    row = fixture("sites", samples=samples)["results"][0]
    assert row["issues"] and row["measurements"][0]["average"] == 0
    reading["paramName"] = "PM10"
    row = fixture("sites", samples=samples)["results"][0]
    assert "skipped" in row["issues"][0] and len(row["measurements"]) == 1
    for exc, code in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="20"), 4),
                      (cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                      (cli.nzfetch.UnexpectedReply("invalid JSON"), 6)]:
        with patch.object(cli.nzfetch, "fetch_json", side_effect=exc):
            reply = cli.lookup(["sites", "--json"])
        assert reply["error"]["code"] == code and reply["results"] == []
        if exc.retry_after:
            assert reply["error"]["retry_after"] == "20"


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    tests()
    print("[PASS] filters, stale feeds, malformed records, access failures")
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
