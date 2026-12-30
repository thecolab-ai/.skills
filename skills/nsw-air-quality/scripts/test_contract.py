#!/usr/bin/env python3
"""Offline contract for the Air Quality NSW hourly feed."""
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, check, fixture
from contract_test import run_contract_test


def tests():
    check()
    assert fixture(final=cli.URL + "/archive")["error"]["code"] == 6
    assert fixture(final=cli.URL + "/")["results"]
    for argv in [("--station", "0"), ("--station", " "), ("--region", "unknown"),
                 ("--station", "33", "--region", "East"), ("--wrong",)]:
        assert fixture(*argv, "--json")["error"]["code"] == 2
    assert not fixture("--station", "33")["meta"]["partial"]
    assert fixture("--station", "RandW")["results"][0]["station_id"] == "33"
    assert fixture("--region", "sydney")["meta"]["returned"] == 3
    assert fixture("--station", "Parramatta")["meta"]["partial"]
    midnight = fixture(rows=[dict(r, Hour="24") for r in SAMPLE])
    assert midnight["meta"]["latest_data"] == "2026-12-24T00:00:00+10:00"
    assert "three hours old" in fixture(rows=[dict(r, Date="2026-12-22") for r in SAMPLE])["meta"]["note"]
    for rows in [None, {}, SAMPLE[:3],
                 [dict(r, Date="2026-12-24") for r in SAMPLE],
                 [{k: v for k, v in r.items() if k != "AirQualityCategory"} for r in SAMPLE]]:
        error = fixture(rows=rows)
        assert not error["results"] and error["error"]["code"] == 6
    for changes in [dict(Hour="0"), dict(Date=""),
                    dict(DeterminingPollutantValue="NaN"), dict(SiteName="")]:
        result = fixture(rows=[dict(SAMPLE[0], **changes), *SAMPLE[1:]])
        assert result["meta"]["partial"] and result["meta"]["skipped_count"] == 1
        assert len(result["results"]) == 2
    duplicate = fixture(rows=[SAMPLE[0], *SAMPLE])
    assert duplicate["meta"]["skipped_count"] == 2 and len(duplicate["results"]) == 2
    broken = dict(SAMPLE[0], Hour="0")
    for pair in ([broken, SAMPLE[0]], [SAMPLE[0], broken]):
        data = fixture(rows=[*pair, *SAMPLE[1:]])
        assert data["meta"]["skipped_count"] == 2 and len(data["results"]) == 2
        assert fixture("--station", "33", rows=[*pair, *SAMPLE[1:]])["error"]["code"] == 6
    assert fixture(rows=SAMPLE[:-1])["meta"]["unmatched_region_ids"] == ["400000000"]
    zero = fixture(rows=[dict(SAMPLE[0], DeterminingPollutant="OZONE",
                              DeterminingPollutantValue="0"), *SAMPLE[1:]])["results"][0]
    assert zero["value"] == 0 and zero["unit"] == "pphm" and not zero["incomplete"]
    for exc, code in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="120"), 4),
                      (cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                      (cli.nzfetch.UnexpectedReply("invalid JSON"), 6)]:
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=exc):
            reply = cli.lookup(["--json"])
        assert reply["error"]["code"] == code and reply["results"] == []
        if exc.retry_after:
            assert reply["error"]["retry_after"] == "120"


# Search ignores source typography, including embedded entities.
assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hawke&#8217;s Bay 2026–27")
assert cli.plain("Turkiye") == cli.plain("Türkiye")
assert not cli.plain(" ’ ")


if __name__ == "__main__":
    assert fixture("--station", "33", rows=[])["error"]["code"] == 6
    assert fixture(rows=SAMPLE[3:])["error"]["code"] == 6
    tests()
    print("[PASS] filtering, partial readings, stale and malformed data, access errors")
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
