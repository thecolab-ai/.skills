#!/usr/bin/env python3
"""Check DOC fees, period coverage and upstream failures."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/milford.html").read_text()


def invoke(track):
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main([track, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def check_fixture():
    with patch.object(cli.nzfetch, "fetch_text", return_value=SAMPLE) as fetch, patch.object(cli.nztime, "now") as now:
        now.return_value = datetime(2026, 12, 24)
        assert invoke("missing")[0] == 2 and not fetch.called
        code, data = invoke("milford")
        assert not code and data["meta"]["booking_season"] == "2026/27"
        first, _, last = data["results"]
        assert first["period"] == "1 November – 30 April" and first["fees"]["Adult INT 18+ years"] == "$152"
        assert last["fees"]["Child NZ 5 to 17 years"] == "$15"
        assert last["fees"]["Infant NZ 0 to 4 years"] == "Free"
        assert invoke("abel")[0] == 6
        for broken in ("", SAMPLE[:-15], SAMPLE * 2, SAMPLE.replace("Adult INT", "Child NZ"),
                       SAMPLE.replace("31 October", "30 October"), SAMPLE.replace("1 May", "30 April"),
                       SAMPLE.replace("$15 ", " "), SAMPLE.replace("2026/27", "2024/25"),
                       SAMPLE.replace("Huts", "Campsites"), SAMPLE.replace("<html>", '<a rel="next">')):
            fetch.return_value = broken
            assert invoke("milford")[0] == 6
        for exc, expected in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="45"), 4),
                              (cli.nzfetch.Blocked("challenge"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
            fetch.side_effect = exc
            code, error = invoke("milford")
            assert code == expected and error["error"].get("retry_after") == exc.retry_after


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture: fee columns, date ranges, stale season and source errors")
    code, data = invoke("kepler")
    if code in (4, 5):
        print(f"[SKIP] live: {data['error']['message']}")
    elif code:
        print(f"[FAIL] live: {data['error']['message']}")
        raise SystemExit(code)
    else:
        assert {r["facility"] for r in data["results"]} == set(cli.SPECIAL["kepler"])
        print("[PASS] live Kepler fee groups", data["meta"]["total"])
