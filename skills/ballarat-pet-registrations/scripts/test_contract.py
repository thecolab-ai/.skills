#!/usr/bin/env python3
"""Exercise missing counts, duplicate records, exact names and failed updates."""
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, ARGS, check_fixture, fixture
from contract_test import run_contract_test


def check_data():
    for args in (["--suburb", "Hill"], ["--suburb", " "], [*ARGS, "--year", "25"],
                 [*ARGS, "--year", "2015"], ["--year", "2026"]):
        assert fixture(*args)["error"]["code"] == 2
    for bad in (None, {}, dict(SAMPLE[0], count=-1), dict(SAMPLE[0], count=True),
                dict(SAMPLE[0], year="2027"), dict(SAMPLE[0], animal="Unknown")):
        result = fixture(rows=[bad, *SAMPLE[1:]])
        assert result["meta"]["skipped_positions"] == [1] and result["meta"]["partial"]
        assert result["results"][0]["cats"] is None and result["results"][0]["dogs"] == 396
    data = fixture(rows=[*SAMPLE, dict(SAMPLE[1], count=0)])
    assert data["meta"]["skipped_positions"] == [2, 6] and data["results"][0]["dogs"] is None
    data = fixture(rows=[dict(SAMPLE[0], count=0), *SAMPLE[1:]])
    assert data["results"][0]["cats"] == 0
    assert fixture(year=2029)["meta"]["older_than_previous_year"]
    for bad in (fixture(count=6), fixture(rows=[]), fixture(rows=[None]), fixture(year=2025)):
        assert bad["error"]["code"] == 6 and not bad["results"]


def check_network():
    for exc, code in ((cli.nzfetch.RateLimited("HTTP 429", retry_after="20"), 4),
                      (cli.nzfetch.Blocked("challenge"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
        with patch.object(cli.nzfetch, "fetch_json", side_effect=exc):
            data = cli.read(ARGS)
        assert data["error"]["code"] == code and not data["results"]
        if isinstance(exc, cli.nzfetch.RateLimited):
            assert data["error"]["retry_after"] == "20"


if __name__ == "__main__":
    check_fixture()
    check_data()
    check_network()
    print("[PASS] registration counts, exact names, dates, duplicates, paging and failures")
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
