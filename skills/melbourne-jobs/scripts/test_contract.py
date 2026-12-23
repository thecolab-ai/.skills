#!/usr/bin/env python3
"""Check CLUE coverage, historical dates and network failures."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, check_fixture, fixture
from contract_test import run_contract_test


def check():
    check_fixture()
    args = ("areas", "2025")
    for extra in [("--area", "unknown"), ("--industry", " "), ("--industry", "NONE"), ("--size", "xl")]:
        assert fixture(*args, *extra)["error"]["code"] == 2
    assert fixture("areas", "3000")["error"]["code"] == 2
    assert fixture(*args, rows=[])["error"]["code"] == 2
    assert fixture(*args, "--industry", "food")["meta"]["total"] == 3
    rows = SAMPLE["areas"]
    for bad in [rows * 2, SAMPLE["city"], [{"changed": 0}]]:
        assert fixture(*args, rows=bad)["error"]["code"] == 6
    for changes in [dict(total_jobs=False), dict(total_jobs=-1), dict(census_year="2024"),
                    dict(anzsic_industry=None), dict(total_establishments=None), dict(business_size="New")]:
        assert fixture(*args, rows=[dict(rows[0], **changes)])["error"]["code"] == 6
    assert fixture(*args, count=len(rows) + 1)["error"]["code"] == 6
    with patch.object(cli, "ZoneInfo", side_effect=cli.ZoneInfoNotFoundError()):
        assert fixture(*args)["error"]["code"] == 3
    for exc, code in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="20"), 4),
                      (cli.nzfetch.Blocked("challenge"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
        with patch.object(cli, "fetch", side_effect=[dict(total_count=6, results=rows[:1]), exc]), \
                redirect_stdout(io.StringIO()) as out:
            assert cli.main([*args, "--json"]) == code
        data = json.loads(out.getvalue())
        assert not data["results"] and data["error"]["code"] == code
        if isinstance(exc, cli.nzfetch.RateLimited):
            assert data["error"]["retry_after"] == "20"


if __name__ == "__main__":
    check()
    print("[PASS] CLUE jobs, unknowns, export coverage and failures")
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
