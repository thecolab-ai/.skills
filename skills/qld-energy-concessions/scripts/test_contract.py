#!/usr/bin/env python3
"""Exercise both Queensland energy concession pages offline."""
import json
import re
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]


def check_fixtures():
    samples = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))

    def run(key, page=None, code=0):
        with patch.object(cli.nzfetch, "fetch_text", side_effect=[page if page is not None else samples.get(key)]):
            result = cli.lookup([key])
        assert result["meta"]["retrieved_at"].endswith("Z")
        assert result.get("error", {}).get("code", 0) == code, result.get("error")
        if code:
            assert not result["results"]
        else:
            assert result["meta"]["paging_complete"]
        return result

    with patch.object(cli.nzfetch, "fetch_text", return_value="") as fetch:
        rejected = cli.lookup(["annual", "--json"])
        fetch.assert_not_called()
        assert rejected["error"]["code"] == 2 and not rejected["results"]

    daily, emergency = samples["daily"], samples["emergency"]
    d = run("daily")
    assert d["meta"]["total"] == 2 and d["meta"]["latest_data"] == "2025-06-24"
    assert "$0.9950 (exclusive of GST) and $1.0945 (inclusive of GST)" in d["results"][0]["amount"]
    assert "$0.2402 (exclusive of GST) and $0.2643 (inclusive of GST)" in d["results"][1]["amount"]
    assert any("LPG" in v for v in d["meta"]["conditions"])
    e = run("emergency")
    assert e["meta"]["total"] == 1 and e["meta"]["latest_data"] == "2026-07-10"
    assert e["results"][0]["amount"] == "pays up to $720 once every 2 years."
    assert any("past 12 months" in v for v in e["meta"]["conditions"])
    for replacement in ("$0.9950<sup>1</sup>", "<del>$0.9950</del>", "", "$0.995"):
        changed = run("daily", daily.replace("$0.9950", replacement))
        assert changed["meta"]["partial"] and changed["meta"]["skipped_count"] == 1
        assert changed["meta"]["missing"] == ["Electricity Rebate"]
        assert changed["results"] == d["results"][1:]
    hidden = run("daily", daily.replace("<p>The daily", '<p style="display: none">The daily', 1))
    assert hidden["meta"]["partial"] and hidden["meta"]["returned"] == 1
    assert hidden["results"][0]["rebate"] == "Reticulated Natural Gas Rebate"
    block = daily.split("<h3>Rebate amounts</h3>")[1].split("<p><strong>How to")[0]
    paragraphs = re.findall("<p>.*?</p>", block)
    assert len(paragraphs) == 4
    for pos, paragraph in enumerate(paragraphs):
        changed = run("daily", daily.replace(paragraph, "", 1))
        expected = 1 if pos < 2 else 0
        assert changed["meta"]["partial"] and changed["meta"]["skipped_count"] == 1
        assert changed["meta"]["missing"] == [cli.FUELS[1 - expected]]
        remaining, = changed["results"]
        assert remaining["amount"] == d["results"][expected]["amount"]
        assert remaining["rebate"] == cli.FUELS[expected]
    assert run("emergency", emergency.replace("2026", "2000"))["meta"]["warnings"]
    run("emergency", emergency.replace("2026", "2099"), 6)
    run("daily", daily.replace("LPG", "unknown"), 6)
    run("emergency", emergency.replace("up to", "over"), 6)
    run("emergency", emergency.replace("past 12 months", "last year"), 6)
    run("emergency", emergency.replace("</html>", "<a rel='next'>more</a></html>"), 6)
    run("daily", "", 6)
    run("unknown", code=2)
    run("daily", cli.nzfetch.Blocked("403"), 4)
    run("emergency", cli.nzfetch.FetchError("unavailable"), 5)
    delay = run("daily", cli.nzfetch.RateLimited("429", retry_after="45"), 4)
    assert delay["error"]["retry_after"] == "45"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
