#!/usr/bin/env python3
"""Check change signs, no quotes and one published report."""
import json
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
BODY = "".join("<tr>" + "".join(f"<td>{x}</td>" for x in r) + "</tr>" for r in SAMPLE["rows"])
PAGE = (SAMPLE["summary"] + "<table>" + SAMPLE["header"] + "<tbody>" + BODY +
        "</tbody>" + SAMPLE["foot"] + "</table></html>")


def check_fixture():
    with patch.object(cli, "fetch_text", return_value=PAGE):
        data = cli.lookup([])
    index, flat, missing, carding = data["results"]
    assert index["price"] == 1002 and carding["change"] == -3 and flat["change"] == 0
    assert missing["price"] is missing["change"] is None and missing["last_sale"] == 1350
    assert data["meta"]["latest_data"] == "2021-07-06" and "Historical" in data["meta"]["note"]


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture quote semantics")
    live = cli.lookup([])
    if live.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", live["error"]["message"])
    else:
        assert live["results"] and live["meta"]["total"] == len(live["results"]) + live["meta"].get("skipped", 0), live
        print("[PASS] live", live["meta"]["sale"], live["meta"]["total"], "indicators")
