#!/usr/bin/env python3
"""Check result scope, timing, ties and invalid inputs offline."""
from copy import deepcopy
import json
from pathlib import Path
from unittest.mock import patch
import cli
from smoke_test import SAMPLE, check_fixture
from contract_test import audit_skill


def invoke(*args, expected=0, sample=SAMPLE, failure=None):
    responses = [sample[k] for k in ("race", "summary", "entries")]
    with patch.dict(cli.TABLES, {(2025, "irc"): (1052, 3, 2)}), \
            patch.object(cli.nzfetch, "fetch_json", side_effect=failure or responses):
        result = cli.lookup(["2025", "irc", *args])
    assert result.get("error", {}).get("code", 0) == expected, result
    assert result["meta"]["source_url"] and result["meta"]["retrieved_at"].endswith("Z")
    assert bool(result["results"]) == (expected == 0)
    return result


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawkes Bay 2026-27") == plain("Hawke’s Bāy 2026–27")
    assert plain("Turkiye") == plain("Türkiye") and not plain(" ’ ")
    report = audit_skill(Path(__file__).resolve().parents[1])
    assert report["ok"], report
    check_fixture()
    meta = invoke("--yacht", "mIn river", "--json")["meta"]
    assert meta["returned"] == 1 and meta["total"] == 3 and meta["finishers"] == 2
    assert meta["time_type"] == "corrected" and meta["latest_data"] == "2025-12-31T23:22:42Z"
    assert cli.lookup(["2026", "irc"])["error"]["code"] == cli.lookup(["2024", "other"])["error"]["code"] == 2
    for term in (" ", "nonexistent"):
        invoke("--yacht", term, expected=2)
    for part, change in (("race", dict(year=2024)), ("race", dict(isRunning=True)),
                         ("summary", dict(isEmbargoed=True)), ("summary", dict(currentRaceTimeUtc="stale"))):
        bad = deepcopy(SAMPLE)
        bad[part].update(change)
        invoke(expected=6, sample=bad)
    invoke(expected=6, sample=dict(SAMPLE, entries=SAMPLE["entries"][:2]))
    for change in (dict(raceEntryId=18553), dict(catPlace=3), dict(isFinished=False),
                   dict(correctedTime="0001-01-01T00:00:00"), dict(cmsUrl="/the-yachts/2024/foo")):
        bad = deepcopy(SAMPLE)
        bad["entries"][1].update(change)
        invoke(expected=6, sample=bad)
    tie = deepcopy(SAMPLE)
    tie["entries"][1].update(catPlace=1, correctedTime=tie["entries"][0]["correctedTime"])
    assert invoke(sample=tie)["results"][1]["place"] == 1
    invoke(expected=4, failure=cli.nzfetch.Blocked("blocked"))
    invoke(expected=5, failure=cli.nzfetch.FetchError("unavailable"))
    rate = invoke(expected=4, failure=cli.nzfetch.RateLimited("429", retry_after="25"))
    assert rate["error"]["retry_after"] == "25"
    print(json.dumps(report))
