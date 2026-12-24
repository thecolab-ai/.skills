#!/usr/bin/env python3
"""Exercise APRA workbook rules offline and read one live insurer on demand."""
from datetime import date
import json
from pathlib import Path
from unittest.mock import patch
import xml.etree.ElementTree as ET

import cli


def check_fixtures():
    data = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    tabs = {int(k): {int(i): row for i, row in t.items()} for k, t in data["tabs"].items()}
    assert cli.resolve(data["link"])[1] == 2026
    assert cli.period(tabs, 2026, date(2026, 12, 23)) == ("2026-06-30", "2026-12-14")
    sample = '<sheet><row><c r="A3" t="s"><v>0</v></c><c r="B3"><v>29</v></c></row></sheet>'
    assert cli.sheet(ET.fromstring(sample), ["Funds"]) == {3: {"A": "Funds", "B": "29"}}
    rows, notes = cli.membership(tabs, "ACT", "hcf")
    assert rows[0]["whole_fund_people"] == 58236 and rows[0]["whole_fund_policies"] == 27461
    assert "CBHS" in notes[0] and len(cli.membership(tabs, "ACT", None)[0]) == 29
    assert cli.benefits(tabs[15], "TAS")[0][0]["total"] == "566855.872"
    for fn, args in [(cli.resolve, ("",)), (cli.resolve, (data["link"] * 2,)),
                     (cli.period, (tabs, 2026, date(2026, 12, 1))),
                     (cli.membership, (tabs, "ACT", "unknown fund"))]:
        try:
            fn(*args)
        except (ValueError, cli.Invalid):
            continue
        raise AssertionError("Invalid source or query accepted")
    for number, row, col, new in [(4, 3, "N", "unknown"), (4, 90, "N", ""), (4, 83, "A", "People"),
                                  (15, 3, "A", "AUD"), (15, 6, "G", "-")]:
        old = tabs[number][row][col]
        tabs[number][row][col] = new
        try:
            if number == 4:
                cli.membership(tabs, "ACT", None)
            else:
                cli.benefits(tabs[15], "TAS")
        except ValueError:
            pass
        else:
            raise AssertionError("Bad cell accepted")
        tabs[number][row][col] = old
    with patch.object(cli.nzfetch, "fetch_text", return_value=data["link"]) as fetch, \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"PK", "", "")):
        assert cli.run(["membership"])["error"]["code"] == 6
        assert cli.run(["benefits", "--fund", "HCF"])["error"]["code"] == 2
        fetch.side_effect = cli.nzfetch.RateLimited("429", retry_after="60")
        assert cli.run(["membership"])["error"]["retry_after"] == "60"
        fetch.side_effect = cli.nzfetch.Blocked("403")
        assert cli.run(["membership"])["error"]["code"] == 4
        fetch.side_effect = cli.nzfetch.FetchError("offline")
        assert cli.run(["membership"])["error"]["code"] == 5


if __name__ == "__main__":
    check_fixtures()
    result = cli.run(["membership", "--fund", "Medibank", "--state", "VIC"])
    if result.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", result["error"]["message"])
    else:
        assert "error" not in result, result.get("error")
        print("[PASS] live", result["meta"]["latest_data"], result["results"])
