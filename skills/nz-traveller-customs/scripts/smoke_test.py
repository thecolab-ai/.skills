#!/usr/bin/env python3
"""Check the two published rule sets before one live request."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"


def invoke(topic):
    output = io.StringIO()
    with redirect_stdout(output):
        code = cli.main([topic, "--json"])
    data = json.loads(output.getvalue())
    assert data["meta"]["source_url"] == cli.URLS.get(topic, cli.ROOT)
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    else:
        assert data["meta"]["total"] == len(data["results"]) == 4
        assert data["meta"]["paging_complete"]
    return code, data


def check_fixture():
    duty = (FIXTURES / "duty.html").read_text(encoding="utf-8")
    cash = (FIXTURES / "cash.html").read_text(encoding="utf-8")
    with patch.object(cli.nzfetch, "fetch_text", return_value=duty) as fetch:
        assert invoke("unknown")[0] == 2 and not fetch.called
        code, result = invoke("duty-free")
        assert not code and result["meta"]["latest_data"] == "2025-07-09"
        goods, groups, alcohol, tobacco = [row["text"] for row in result["results"]]
        assert "NZ$700" in goods and "can't combine" in groups and "17 years" in groups
        assert "4.5 litres" in alcohol and "\n  - each bottle" in alcohol
        assert "1.125 litres" in alcohol and "50 cigarettes, or" in tobacco
        for broken in ("", duty[:-10], duty * 2, cash, duty.replace("2025", "2999"),
                       duty.replace("Alcohol limits", "Liquor"), duty.replace("<li>gifts.</li>", ""),
                       duty.replace("<html>", '<html><link rel="next">')):
            fetch.return_value = broken
            assert invoke("duty-free")[0] == 6
        fetch.return_value = cash
        code, result = invoke("cash")
        assert not code and result["meta"]["latest_data"] == "2025-07-09"
        intro, who, money, svi = [row["text"] for row in result["results"]]
        assert "NZ$10,000 or more" in intro and "unless an exemption" in who
        assert "cheques" in money and "credit cards" in svi.split("do not include")[1]
        fetch.return_value = cash.replace("2025", "2010")
        assert "Unknown" in invoke("cash")[1]["meta"]["freshness"]
        for broken in (duty, cash.replace("10,000", "20,000", 1), cash.replace("do not include", "include"),
                       cash.replace("<li>credit cards&nbsp;</li>", ""), cash.replace("What", "Which")):
            fetch.return_value = broken
            assert invoke("cash")[0] == 6
        for exc, expected in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="45"), 4),
                              (cli.nzfetch.Blocked("challenge"), 4),
                              (cli.nzfetch.FetchError("timeout"), 5)]:
            fetch.side_effect = exc
            code, error = invoke("cash")
            assert code == expected and error["error"].get("retry_after") == exc.retry_after


def main():
    check_fixture()
    print("[PASS] fixture: limits, nested conditions, conflicts, omissions and errors")
    code, data = invoke("cash")
    if code in (4, 5):
        print(f"[SKIP] live: {data['error']['message']}")
        return 0
    if code:
        print(f"[FAIL] live: {data['error']['message']}")
        return code
    assert data["meta"]["latest_data"] and "NZ$" in data["results"][1]["text"]
    print("[PASS] live cash threshold and definitions")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
