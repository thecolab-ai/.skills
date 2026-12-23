#!/usr/bin/env python3
"""Exercise the source-shaped fixture before a single live request."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/timetable.html").read_text(encoding="utf-8")


def invoke(train):
    output = io.StringIO()
    with redirect_stdout(output):
        code = cli.main([train, "--json"])
    return code, json.loads(output.getvalue())


def check_fixture():
    with patch.object(cli.nzfetch, "fetch_text", return_value=SAMPLE) as fetch:
        code, data = invoke("coastal-pacific")
        assert code == 0 and fetch.call_count == 1
        assert data["meta"]["source_url"].endswith("/coastal-pacific-train/timetable/")
        assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["publisher"]
        record, = data["results"]
        assert record["freshness"] == "unknown" and record["data_date"] is None
        assert record["operating_notes"][-1].endswith("September to April. Closed on test days.")
        out, back = record["directions"]
        assert out["stops"][1] == {"station": "Example", "arrival": "12:05", "departure": "12:15"}
        assert back["stops"][-1]["arrival"] == "18:30"
        assert back["stops"][-1]["departure"] is None
        assert record["paging_complete"] and record["direction_count"] == 2
        code, error = invoke("unknown")
        assert code == 2 and error["error"]["code"] == 2 and fetch.call_count == 1
        for broken in ("", SAMPLE[:-15], SAMPLE * 2, SAMPLE.replace("inboundData", "returnData"),
                       SAMPLE.replace("arrive", "eta"), SAMPLE.replace("12:15 PM", "10:00 AM"),
                       SAMPLE.replace("Example", "Missing", 1), SAMPLE.replace("seasonal", "")):
            fetch.return_value = broken
            code, error = invoke("coastal-pacific")
            assert code == 6 and error["results"] == [] and error["error"]["code"] == 6
        for exc, expected in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="45"), 4),
                              (cli.nzfetch.Blocked("challenge"), 4),
                              (cli.nzfetch.FetchError("timeout"), 5)]:
            fetch.side_effect = exc
            code, error = invoke("tranzalpine")
            assert code == expected and not error["results"]
            assert error["error"].get("retry_after") == exc.retry_after


def main():
    check_fixture()
    print("[PASS] fixture: timetable, operating notices, incomplete pages and error envelopes")
    code, data = invoke("northern-explorer")
    if code in (4, 5):
        print(f"[SKIP] live: {data['error']['message']}")
        return 0
    if code:
        print(f"[FAIL] live: {data['error']['message']}")
        return code
    record, = data["results"]
    assert len(record["directions"]) == 2
    assert record["directions"][0]["stop_count"] > 2
    assert record["operating_notes"]
    print("[PASS] live Northern Explorer stops and operating notes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
