#!/usr/bin/env python3
"""Check Watercare chart decoding before one live request."""
import json
from datetime import datetime, timezone
from pathlib import Path

import cli

SAMPLE = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
NOW = datetime(2026, 12, 22, 23, tzinfo=timezone.utc)


def page(data):
    payload = '1d:["$","$L3c","56_4",{"type":"TotalStorage","initialData":' + json.dumps(data) + '}]'
    return "<html>" + "".join(
        f"<script>self.__next_f.push([1,{json.dumps(chunk)}])</script>"
        for chunk in (payload[:95], payload[95:])
    ) + "</html>"


def fixture():
    source = page(json.loads(SAMPLE.read_text()))
    rows, meta = cli.parse(source, NOW)
    assert len(rows) == 10 and rows[0] == {"dam": "Waitakere", "full_percent": 75.5}
    assert meta["combined_full_percent"] == 80.5 and meta["average_full_percent"] == 82.4
    assert meta["last_week_full_percent"] == 81.2 and "hours old" not in meta["warning"]
    return source


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture dam levels, combined storage and comparisons")
    result = cli.lookup(["--json"])
    if "error" in result:
        error = result["error"]
        if error["code"] not in (4, 5):
            print("[FAIL]", error["message"])
            raise SystemExit(1)
        print("[SKIP]", error["message"])
    else:
        assert result["meta"]["total"] == len(result["results"]) == 10
        assert result["meta"]["latest_data"] and result["meta"]["paging_complete"]
        print("[PASS] live ten published dam levels", result["meta"]["latest_data"])
