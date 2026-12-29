#!/usr/bin/env python3
"""Check the published district table against map labels."""
from datetime import datetime
import json
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
INDEX = 'between 1 October 2026 and 13 March 2027 <a href="/getmedia/aa/2027-sge-disclosures-heatmap.html">'


def dashboard():
    labels = SAMPLE["labels"]
    args = [[None] * len(labels)] + [None] * 5 + [labels]
    map_data = {"calls": [{"method": "addPolygons", "args": args}]}
    table = {"data": SAMPLE["columns"], "container": "".join("<th>" + h + "</th>" for h in SAMPLE["headers"])}
    scripts = "".join('<script type="application/json" data-for="widget">' + json.dumps({"x": x}) + "</script>"
                      for x in (map_data, table))
    return f"<h1> {cli.TITLE} </h1>Last page reload: <strong>2026-12-22 09:00:43</strong>{scripts}</html>"


PAGE = dashboard()


def fixtures():
    def check(code, name="Sydney", page=PAGE, index=INDEX):
        with patch.object(cli, "read_page", side_effect=[index, page]), patch.object(cli, "datetime") as clock:
            clock.now.return_value = datetime(2026, 12, 23)
            clock.fromisoformat = datetime.fromisoformat
            data = cli.lookup([name])
        assert data.get("error", {}).get("code", 0) == code, data.get("error")
        return data

    data = check(0)
    assert not data["meta"]["partial"] and data["meta"]["total"] == 4
    assert data["meta"]["latest_data"] == "2026-12-22" and data["meta"]["retrieved_at"].endswith("Z")
    assert data["results"][0]["average_aud"] == "3110.17"
    zero = check(0, "clarence")["results"][0]
    assert zero["amount_aud"] == "0.00" and not zero["in_table"]
    other = check(0, "Interstate")["results"][0]
    assert other["average_aud"] is None and other["donations"] == 41
    for damaged in (PAGE.replace("6,490.00", "6,491.00"), PAGE.replace("6490.0", "0"),
                    PAGE.replace("463.57", ""), PAGE.replace("Clarence", "Albury")):
        x = check(0, page=damaged)
        assert x["meta"]["partial"] and x["meta"]["skipped"] and x["results"] == data["results"]
        check(6, "Albury", damaged)
    assert check(0, page=PAGE.replace("598,274", "598,273"))["meta"]["warnings"]
    assert check(0, page=PAGE.replace("12-22", "11-22"))["meta"]["partial"]
    check(2, " ")
    check(2, "Other")
    check(6, index=INDEX.replace("<a ", "<!--<a ") + "-->")
    check(6, page=PAGE.replace("<script ", "<!--<script ").replace("</script>", "</script>-->"))
    check(6, index=INDEX.replace("2027-sge", "2023-sge"))
    for bad in ("", PAGE[:-8], PAGE.replace("District", "Recipient"), PAGE.replace("2026", "2028"),
                PAGE.replace("2026", "2025"), PAGE + '<a rel="next">', PAGE.replace("14, 157", "157")):
        check(6, page=bad)
    check(5, page=cli.nzfetch.FetchError("timeout"))
    check(4, index=cli.nzfetch.Blocked("403"))
    assert check(4, page=cli.nzfetch.RateLimited("HTTP 429", retry_after="20"))["error"]["retry_after"] == "20"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture: map, totals, dates, missing records and network errors")
    data = cli.lookup(["Sydney"])
    if "error" in data:
        skip = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        raise SystemExit(0 if skip else 1)
    assert data["meta"]["paging_complete"] and data["results"]
    print("[PASS] live", data["meta"]["total"], "locations", data["meta"]["latest_data"], data["meta"]["warnings"])
