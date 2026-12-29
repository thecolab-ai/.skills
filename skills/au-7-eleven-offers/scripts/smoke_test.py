#!/usr/bin/env python3
"""Check an offline offer card and live in-store listing."""
import json
from pathlib import Path
from unittest.mock import patch

import cli


def check_fixture():
    file = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
    page = json.loads(file.read_text())["page"]
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", cli.URL)):
        data = cli.request(["tea", "--json"])
    row, = data["results"]
    assert row["item"] == "Example tea & coffee" and row["valid_to"] == "2020-01-02"
    assert row["offer"] == "2 FOR $9 WITH MY 7-ELEVEN" and row["past_end_date_in_sydney"]
    assert row["conditions"] == ["Excludes example blends.", "Members only. Valid to 02.01.2020."]
    return page


def main():
    check_fixture()
    print("[PASS] fixture: conditions and end date")
    data = cli.request(["--json"])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP] live", data["error"]["message"])
            return 0
        print("[FAIL] live", data["error"]["message"])
        return 1
    if not data["results"]:
        assert "No current offers listed" in data["meta"]["note"]
    assert len(data["results"]) + data["meta"].get("skipped_count", 0) == data["meta"]["total"]
    print("[PASS] live", data["meta"]["total"], "cards")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
