#!/usr/bin/env python3
"""Check NSW Health public warning list and archive parsing."""
from datetime import date
import json
from pathlib import Path
from unittest.mock import patch

import cli

PAGE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())["page"]
DAY = date(2026, 12, 24)


def fixture(*args, page=PAGE, day=DAY):
    with patch.object(cli, "read", return_value=page):
        return cli.lookup(args, day)


def check():
    data = fixture("--find", "ETOMIDATE")
    row, = data["results"]
    assert row["issued"] == "2026-11-20" and row["updated"] is None
    assert row["url"] == cli.ROOT + "/aod/public-drug-alerts/Pages/etomidate-vapes-nov26.aspx"
    assert data["meta"]["listed"] == 2 and data["meta"]["page_as_at"] == "2026-12-14"
    assert fixture()["results"][1]["updated"] == "2026-10-21"


if __name__ == "__main__":
    check()
    print("[PASS] fixture warning titles, encoded link and dates")
    data = cli.lookup([])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif "error" in data:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(data["error"]["code"])
    else:
        assert data["results"] and data["meta"]["listed"] == len(data["results"]) + data["meta"]["skipped_count"]
        assert all(r["issued"] and r["url"].startswith(cli.ROOT + "/") for r in data["results"])
        print("[PASS] live NSW public warnings", data["meta"]["listed"])
