#!/usr/bin/env python3
"""Check source structure before making one live request."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/cruise.html").read_text(encoding="utf-8")


def invoke(topic):
    output = io.StringIO()
    with redirect_stdout(output):
        code = cli.main([topic, "--json"])
    data = json.loads(output.getvalue())
    assert data["meta"]["source_url"].startswith("https://www.travellerdeclaration.govt.nz/") and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def check_fixture():
    with patch.object(cli, "fetch", return_value=SAMPLE) as fetch:
        assert invoke("unknown")[0] == 2 and not fetch.called
        code, data = invoke("cruise")
        assert not code and data["meta"]["latest_data"] == "unknown"
        assert data["meta"]["total"] == 2 and data["meta"]["paging_complete"]
        assert "24 hours" in data["results"][0]["paragraphs"][2]
        stamp = 'Last updated: <time datetime="9th October 2025">9th October 2025</time>'
        fetch.return_value = stamp + SAMPLE
        _, data = invoke("cruise")
        assert data["meta"]["latest_data"] == "2025-10-09" and "unknown" in data["meta"]["scope"]
        assert invoke("sea")[0] == 6
        for broken in ("", SAMPLE[:-15], SAMPLE * 2, SAMPLE + '<a rel="next">',
                       stamp.replace("2025", "2999") + SAMPLE, SAMPLE.replace("how-to-start", "changed"),
                       SAMPLE.replace("first port", "changed").replace("resubmit", "changed")):
            fetch.return_value = broken
            assert invoke("cruise")[0] == 6
        try:
            cli.panels('<accordion :items="[]">', [])
        except ValueError:
            pass
        else:
            raise AssertionError("Missing connection answers accepted")
        for exc, expected in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="45"), 4),
                              (cli.nzfetch.Blocked("challenge"), 4),
                              (cli.nzfetch.FetchError("timeout"), 5)]:
            fetch.side_effect = exc
            code, error = invoke("air")
            assert code == expected and error["error"].get("retry_after") == exc.retry_after


def main():
    check_fixture()
    print("[PASS] fixture: source shape, values and errors")
    code, data = invoke("air")
    if code in (4, 5):
        print(f"[SKIP] live: {data['error']['message']}")
        return 0
    if code:
        print(f"[FAIL] live: {data['error']['message']}")
        return code
    assert data["meta"]["total"] == 8 and "stopover" in data["results"][1]["heading"]
    print("[PASS] live NZTD guidance")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
