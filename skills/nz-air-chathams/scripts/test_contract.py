#!/usr/bin/env python3
"""Offline command and source contracts."""
import json
import sys
from pathlib import Path

from unittest.mock import patch
import cli
from smoke_test import SAMPLE, check_fixture, invoke

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def check_panels():
    def run(page, topic="fees", final=cli.URL):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", final)):
            return invoke(topic)

    assert run(SAMPLE, final=cli.URL + "/moved")[0] == 6
    for bad, key in ((SAMPLE.replace("mainland", "other"), "extra"),
                     (SAMPLE.replace("$55", "$&#xfffd;5"), "extra"),
                     (SAMPLE.replace("<p>Thrifty $35.00</p>", ""), "overview"),
                     (SAMPLE.replace("our network", ""), "overview"),
                     (SAMPLE.replace("fee $50", "fee $\ufffd0"), "bulky")):
        code, data = run(bad)
        assert code == 0 and data["meta"]["total"] == 2 and data["meta"]["skipped_count"] == 1
        skip, = data["meta"]["skipped"]
        assert skip["section"] == key and skip["heading"] and skip["reason"]
        assert [x["section"] for x in data["results"]] == [k for k in cli.TOPICS["fees"] if k != key]
    changed = SAMPLE.replace("centimetres", "unknown")
    assert run(SAMPLE + '<a class="next page-numbers" href="?page=2">Next</a>')[0] == 6
    assert run(changed)[1]["meta"]["skipped_count"] == 0
    assert run(changed, "allowances")[1]["meta"]["skipped"][0]["section"] == "hand"
    assert run(changed.replace("months", "days").replace("Thrifty", "Unknown"), "allowances")[0] == 6
    variant = SAMPLE.replace("over-sized", "over–sized").replace("Chatham Island", "“Chātham–Island”")
    code, data = run(variant)
    assert not code and data["meta"]["skipped_count"] == 0
    assert "“Chātham–Island”" in data["results"][1]["paragraphs"][2]


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    check_fixture()
    check_panels()
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["ok"] else 1)
