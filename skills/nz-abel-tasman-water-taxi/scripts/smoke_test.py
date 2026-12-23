#!/usr/bin/env python3
"""Exercise both panels offline before one public request."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/timetable.html").read_text(encoding="utf-8")


def invoke(season):
    output = io.StringIO()
    with redirect_stdout(output):
        code = cli.main([season, "--json"])
    data = json.loads(output.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def check_fixture():
    with patch.object(cli.nzfetch, "fetch_text", return_value=SAMPLE) as fetch:
        assert invoke("spring")[0] == 2 and not fetch.called
        code, result = invoke("summer")
        assert code == 0 and result["meta"]["one_way_starting_fare"] == "From $42"
        assert result["meta"]["latest_data"] == "2026-01-03T08:30:45+13:00"
        rows = result["results"]
        assert len(rows) == result["meta"]["total"] == 14
        assert rows[2]["restriction"] == "Test restriction" and rows[2]["times"] == [None, None]
        assert rows[3]["times"] == ["04:15", None]
        assert rows[-1]["stop"] == "Kaiteriteri / Marahau (Arrival)"
        fetch.return_value = SAMPLE.replace("07:15", "1200")
        code, result = invoke("winter")
        last = result["results"][-1]
        assert code == 0 and last["stop"] == "Marahau (Arrival)" and last["times"][0] == "1200"
        for broken in ("", SAMPLE[:-15], SAMPLE * 2, SAMPLE.replace("2026-", "2999-"),
                       SAMPLE.replace("03:15", "99:90").replace("04:15", "99:90"),
                       SAMPLE.replace("<td>01:15</td>", "", 1), SAMPLE.replace("Test restriction", ""),
                       SAMPLE.replace("Departure", "New heading"), SAMPLE.replace("$42", "$0")):
            fetch.return_value = broken
            assert invoke("summer")[0] == 6
        for exc, expected in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="45"), 4),
                              (cli.nzfetch.Blocked("challenge"), 4),
                              (cli.nzfetch.FetchError("timeout"), 5)]:
            fetch.side_effect = exc
            code, error = invoke("winter")
            assert code == expected and error["error"].get("retry_after") == exc.retry_after


def main():
    check_fixture()
    print("[PASS] fixture: seasons, restrictions, blank cells and error handling")
    code, data = invoke("summer")
    if code in (4, 5):
        print(f"[SKIP] live: {data['error']['message']}")
        return 0
    if code:
        print(f"[FAIL] live: {data['error']['message']}")
        return code
    assert len(data["results"]) == 14
    assert len([r for r in data["results"] if r["restriction"]]) == 2
    assert data["meta"]["one_way_starting_fare"]
    print("[PASS] live stop rows, restrictions and one-way fare")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
