#!/usr/bin/env python3
"""Check FAQ structure before making one live request."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/help.html").read_text(encoding="utf-8")


def invoke(topic):
    output = io.StringIO()
    with redirect_stdout(output):
        code = cli.main([topic, "--json"])
    data = json.loads(output.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def check_fixture():
    with patch.object(cli.nzfetch, "fetch_text", return_value=SAMPLE) as fetch:
        assert invoke("unknown")[0] == 2 and not fetch.called
        for index, key in enumerate(cli.TOPICS):
            code, result = invoke(key)
            assert code == 0 and result["meta"]["total"] == 1
            assert result["meta"]["latest_data"] == "2026-01-03T08:30:45+00:00"
            row, = result["results"]
            assert row["question"] == f"Sample question {index}?"
            assert row["answer"] == f"First & second\nTest answer {index}."
        for broken in ("", SAMPLE[:-15], SAMPLE * 2, SAMPLE.replace("2026-", "2999-"),
                       SAMPLE.replace("toggle-panel-3", "moved", 1), SAMPLE.replace("Luggage", "New"),
                       SAMPLE.replace('class="inner-toggle-wrap"', "", 1), SAMPLE.replace("Enquiries", "Contact")):
            fetch.return_value = broken
            assert invoke("stops")[0] == 6
        for exc, expected in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="45"), 4),
                              (cli.nzfetch.Blocked("challenge"), 4),
                              (cli.nzfetch.FetchError("timeout"), 5)]:
            fetch.side_effect = exc
            code, error = invoke("tickets")
            assert code == expected and error["error"].get("retry_after") == exc.retry_after


def main():
    check_fixture()
    print("[PASS] fixture: all sections, panel identity, dates and errors")
    code, data = invoke("stops")
    if code in (4, 5):
        print(f"[SKIP] live: {data['error']['message']}")
        return 0
    if code:
        print(f"[FAIL] live: {data['error']['message']}")
        return code
    text = " ".join(row["answer"] for row in data["results"])
    assert "Auckland" in text and "Queenstown" in text
    assert data["meta"]["latest_data"]
    print("[PASS] live stop and schedule answers for both services")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
