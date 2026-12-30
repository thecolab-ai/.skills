#!/usr/bin/env python3
"""Check a small table and all current council rows."""
from datetime import datetime
import json
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())
ROW, OTHER = SAMPLE["row"], SAMPLE["other"]


def page(body=ROW + OTHER):
    return (f'<html><link rel="canonical" href="{cli.URL}" />'
            '<h2>Sports field closures as of 8:30am on Wednesday 23 December 2026</h2>'
            '<table class="sc-responsive-table"><thead><tr><th>Park</th><th>Status</th></tr></thead>'
            f'<tbody>{body}</tbody></table></html>')


def fixture():
    rows, m = cli.parse(page(), datetime(2026, 12, 23, 12, tzinfo=cli.AEST))
    assert m["total"] == 2 and not m["partial"] and not m["warnings"]
    assert rows[0]["council_status"] == "Junior field only except pitch 2"
    assert m["latest_data"] == "2026-12-23T08:30:00+10:00"


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture reduced rows")
    data = cli.lookup([])
    if "error" in data and data["error"]["code"] in (4, 5):
        print("[SKIP]", data["error"]["message"])
    else:
        assert "error" not in data, data.get("error")
        m = data["meta"]
        assert m["returned"] == m["total"] > 0 and not m["partial"], m
        print("[PASS] live", m["total"], m["latest_data"], m["warnings"])
