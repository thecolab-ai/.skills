#!/usr/bin/env python3
"""Check FAQ structure before making one live request."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/faq.html").read_text(encoding="utf-8")


def invoke(topic):
    output = io.StringIO()
    with redirect_stdout(output):
        code = cli.main([topic, "--json"])
    data = json.loads(output.getvalue())
    assert data["meta"]["source_url"].startswith("https://hakahouse.com/") and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def check_fixture():
    with patch.object(cli.nzfetch, "fetch_text", return_value=SAMPLE) as fetch:
        assert invoke("unknown")[0] == 2 and not fetch.called
        code, data = invoke("lake-tekapo")
        assert not code and data["meta"]["total"] == 5 and data["meta"]["partial"]
        assert data["meta"]["latest_data"] == "2026-10-21T04:49:01+00:00" and data["meta"]["paging_complete"]
        assert data["results"][1]["answer"] == "Test 4\nA & B"
        assert data["results"][-1]["topic"] == "parking"
        assert invoke("queenstown")[0] == 6
        assert cli.url_for("queenstown-lakefront").endswith("/faqs-queenstown-lakeside/")
        assert cli.url_for("auckland-city").endswith("/auckland-city-faq/")
        for broken in ("", SAMPLE[:-15], SAMPLE * 2, SAMPLE + '<a rel="next">',
                       SAMPLE.replace("</html>", "<a class='next' href='?page=2'>More</a></html>"),
                       SAMPLE.replace("2026", "2999"), SAMPLE.replace("modified_time", "missing"),
                       SAMPLE.replace("elementor-tab-content-1634", "missing", 1),
                       SAMPLE.replace("PARKING", "changed"), SAMPLE.replace("Test 3<br />A &amp; B", "")):
            fetch.return_value = broken
            assert invoke("lake-tekapo")[0] == 6
        for exc, expected in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="45"), 4),
                              (cli.nzfetch.Blocked("challenge"), 4),
                              (cli.nzfetch.FetchError("timeout"), 5)]:
            fetch.side_effect = exc
            code, error = invoke("wellington")
            assert code == expected and error["error"].get("retry_after") == exc.retry_after


def main():
    check_fixture()
    print("[PASS] fixture: question identity, dates, locations and errors")
    code, data = invoke("queenstown-lakefront")
    if code in (4, 5):
        print(f"[SKIP] live: {data['error']['message']}")
        return 0
    if code:
        print(f"[FAIL] live: {data['error']['message']}")
        return code
    assert data["results"][1]["topic"] == "reception" and data["meta"]["total"] == 5
    print("[PASS] live hostel FAQ")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
