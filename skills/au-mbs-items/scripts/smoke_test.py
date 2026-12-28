#!/usr/bin/env python3
"""Check exact item matching, dates, fees and error handling."""
from datetime import date
import json
from pathlib import Path
from unittest.mock import patch

import cli


def check_fixtures():
    html = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())["html"]
    day = date(2026, 12, 1)
    row = cli.parse(html, "88888", day)
    assert row["description"] == "Example service for testing"
    assert row["fee_updated"] == "2026-07-01" and row["fee_aud"] == "$120.00"
    assert row["benefits"][1] == {"rate": "85%", "amount_aud": "$102.00"}
    assert row["extended_medicare_safety_net_cap_aud"] == "$360.00"
    partial = cli.parse(html.replace("$102.00", ""), "88888", day)
    assert partial["benefits"] == row["benefits"][:1] and partial["skipped"] == ["Benefit 85%"]
    for old, new in (("Item 88888", "Item 8888"), ("pop88888", "pop88"), ("01-Apr-2026", "01-Apr-2099"),
                     ("85%", "75%"), ("$90.00 85% = $102.00", ""), ("$120.00", "Derived fee"), ("pager", "page"),
                     ("$360.00", "$360.00 per visit"), ("Schedule Fee Updated:", "Date:"), ("</html>", "")):
        try:
            cli.parse(html.replace(old, new), "88888", day)
        except ValueError:
            continue
        raise AssertionError(f"Unexpected acceptance for {old}")
    with patch.object(cli, "fetch_page", return_value=html) as fetch:
        assert cli.run(["88888"])["meta"]["latest_data"] == "2026-07-01"
        assert cli.run(["88889"])["error"]["code"] == 6
        fetch.return_value = html.replace("<h3>", "No records found for Item 88888.<h3>")
        assert cli.run(["88888"])["error"]["code"] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("429", retry_after="60")
        assert cli.run(["88888"])["error"]["retry_after"] == "60"
        fetch.side_effect = cli.nzfetch.Blocked("403")
        assert cli.run(["88888"])["error"]["code"] == 4
        fetch.side_effect = cli.nzfetch.FetchError("offline")
        assert cli.run(["88888"])["error"]["code"] == 5


if __name__ == "__main__":
    check_fixtures()
    print("[PASS] fixture MBS item and benefits")
    result = cli.run(["65070"])
    assert "error" not in result, result.get("error")
    row, = result["results"]
    assert row["item"] == "65070" and row["benefits"]
    print("[PASS] live", row["item"], row["fee_aud"], row["benefits"], row["fee_updated"])
