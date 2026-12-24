#!/usr/bin/env python3
"""Check one trimmed branch example and a live regular schedule."""
import json
from pathlib import Path
from unittest.mock import patch

import cli

ARGS = ["oporto", "hours", "Example", "--json"]


def page(data):
    return '<html><script type="application/ld+json">' + json.dumps(data) + '</script></html>'


def check_fixture():
    file = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
    doc = json.loads(file.read_text())
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[doc["index"], doc["index"], page(doc["restaurant"])]):
        data = cli.request(["oporto", "find", "example"])
        assert data["meta"]["total"] == 1 and data["meta"]["repeated_links"] == 1
        assert data["results"][0]["slug"] == "Example"
        row, = cli.request(ARGS)["results"]
        assert row["hours"]["Saturday"]["closes"] == "20:30:00"
        assert "note" in row["hours"]["Monday"]
        assert row["unknown_days"] == ["Wednesday", "Thursday", "Friday", "Sunday"]
    return doc


def main():
    check_fixture()
    print("[PASS] fixture: repeated links, overnight times and unknown days")
    data = cli.request(["red-rooster", "hours", "albany", "--json"])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP] live", data["error"]["message"])
            return 0
        print("[FAIL] live", data["error"]["message"])
        return 1
    row, = data["results"]
    assert row["state"] == "WA" and row["hours"]
    print("[PASS] live", row["name"], len(row["hours"]), "weekdays")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
