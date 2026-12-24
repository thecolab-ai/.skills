#!/usr/bin/env python3
"""Check the City sample and live annual commercial totals."""
import json
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())


def page(rows):
    return {"results": rows, "total_count": len(rows)}


def fixture(*args, pages=None):
    with patch.object(cli.nzfetch, "fetch_json", side_effect=pages or [page(SAMPLE["areas"])]):
        return cli.read(args)


def check_fixture():
    data = fixture("areas", "2025", "--area", "docklands")
    assert [r["parking_spaces"] for r in data["results"]] == [7253, 10554, 10740]
    assert data["meta"]["latest_data"] == "2025" and not data["meta"]["partial"]


if __name__ == "__main__":
    check_fixture()
    data = cli.read(["sites", "2025", "--limit", "500"])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP] network error", data["error"])
        else:
            raise SystemExit(data["error"])
    else:
        assert data["meta"]["total"] == len(data["results"]) > 0 and not data["meta"]["partial"]
        print("[PASS] 2025 commercial properties and spaces", len(data["results"]),
              sum(r["parking_spaces"] for r in data["results"]))
