#!/usr/bin/env python3
"""Test Breakers schedule cards, names and scores."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli


def run(*args):
    with redirect_stdout(io.StringIO()) as buf:
        code = cli.main([*args, "--json"])
    data = json.loads(buf.getvalue())
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return code, data


def fixtures():
    from datetime import date, datetime
    sample = (Path(__file__).resolve().parents[1] / "tests/fixtures/schedule.html").read_text()
    with patch.object(cli, "fetch_page", return_value=sample) as fetch, patch.object(cli, "datetime") as dt:
        dt.now.return_value.date.return_value = date(2026, 12, 19)
        dt.strptime = datetime.strptime
        assert run()[0] == 2 and run("--round", "")[0] == 2 and run("--opponent", " ")[0] == 2
        fetch.assert_not_called()
        code, data = run("--round", "13")
        assert code == 0 and data["meta"]["listed"] == 2 and data["meta"]["time_zone"] is None
        a, b = data["results"]
        assert a["home_score"] is None and a["away_score"] is None and a["away"] == cli.OWNER
        assert b["home_score"] == 98 and b["away_score"] == 86
        assert run("--opponent", "example B", "--round", "round 13")[1]["results"] == [b]
        assert run("--opponent", "Breakers")[0] == 2 and run("--round", "1")[0] == 2
        for bad in ("", sample[:-9], sample.replace("Dec 26", "Dec 27"),
                    sample.replace("home-score", "away-score"), sample.replace("BNZ Breakers", "Other"),
                    sample.replace("schedule-collection-item", "other", 1), sample.replace("venue", "stadium"),
                    sample.replace("wrapper\"></div>", "wrapper\"><a>More</a></div>")):
            fetch.return_value = bad
            assert run("--round", "13")[0] == 6
        fetch.return_value = sample
        dt.now.return_value.date.return_value = date(2026, 12, 23)
        assert "Historical" in run("--round", "13")[1]["meta"]["warning"]
        for error, expected in ((cli.nzfetch.RateLimited("HTTP 429", retry_after="120"), 4),
                                (cli.nzfetch.Blocked("HTTP 403"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
            fetch.side_effect = error
            assert run("--round", "13")[0] == expected


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture calendar, filters and failures")
    code, data = run("--round", "1")
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(1)
    else:
        assert data["meta"]["listed"] >= len(data["results"])
        assert all(r["round"] == "Round 1" for r in data["results"])
        print("[PASS] live schedule", data["meta"]["listed"])
