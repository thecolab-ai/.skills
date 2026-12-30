#!/usr/bin/env python3
"""Check FAQ structure before making one live request."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/bags.html").read_text(encoding="utf-8")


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
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(SAMPLE.encode(), "text/html", cli.URL)) as fetch:
        assert invoke("unknown")[0] == 2 and not fetch.called
        for topic, keys in cli.TOPICS.items():
            code, data = invoke(topic)
            assert not code and data["meta"]["total"] == 3 and data["meta"]["partial"]
            assert data["meta"]["paging_complete"] and data["meta"]["latest_data"] == "unknown"
            overview, second, third = data["results"]
            assert tuple(row["section"] for row in data["results"]) == keys
            assert overview["paragraphs"][1] == "Thrifty $35.00"
            assert overview["paragraphs"][5] == "5 kilograms our network $35"
            if topic == "fees":
                assert second["paragraphs"][2] == "Chatham Island $70 & $90"
                assert third["paragraphs"][3] == "handling fee $50"
            else:
                assert second["paragraphs"][1] == "two additional items"
                assert third["paragraphs"] == ["115 centimetres"]
        for broken in (SAMPLE + '<link rel = next href="?page=2">', "", SAMPLE[:-15], SAMPLE * 2, SAMPLE + '<a rel="next">',
                       SAMPLE.replace("hand baggage", "changed"),
                       SAMPLE.replace("accordion-body", "missing", 1)):
            fetch.return_value = (broken.encode(), "text/html", cli.URL)
            assert invoke("fees")[0] == 6
        for exc, expected in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="45"), 4),
                              (cli.nzfetch.Blocked("challenge"), 4),
                              (cli.nzfetch.FetchError("timeout"), 5)]:
            fetch.side_effect = exc
            code, error = invoke("fees")
            assert code == expected and error["error"].get("retry_after") == exc.retry_after


def main():
    check_fixture()
    print("[PASS] fixture: sections, charges, conflicts and errors")
    code, data = invoke("allowances")
    if code in (4, 5):
        print(f"[SKIP] live: {data['error']['message']}")
        return 0
    if code:
        print(f"[FAIL] live: {data['error']['message']}")
        return code
    assert data["meta"]["total"] + data["meta"]["skipped_count"] == 3
    for row in data["results"]:
        assert row["paragraphs"]
        if row["section"] == "overview":
            assert "thrifty" in cli.plain(row["paragraphs"][0])
    if data["meta"]["skipped"]:
        print("Skipped sections", data["meta"]["skipped"])
        print("[PASS] live partial baggage FAQ")
        return 0
    print("[PASS] live baggage FAQ including carry-on")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
