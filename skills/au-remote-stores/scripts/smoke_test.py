#!/usr/bin/env python3
"""Check an NIAA snapshot before one live request."""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli


def check_fixture():
    doc = (Path(__file__).resolve().parents[1] / "tests/fixtures/stores.html").read_text()
    with patch.object(cli.nzfetch, "fetch_text", return_value=doc), patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime(2026, 12, 23)
        data = cli.request(["--state", "qld", "--match", "palm", "--json"])
        assert data["meta"]["latest_data"] == "2026-06-19"
        assert data["meta"]["total"] == 4 and data["meta"]["returned"] == 1
        assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
        assert data["results"] == [{"store": "Bwgcolman Supermarket", "state": "QLD",
                                    "community": "Palm Island", "managed_by": "Community Enterprise Queensland"}]
    return doc


def main():
    check_fixture()
    print("[PASS] fixture: all four state tables, filtering, manager and list date")
    data = cli.request([])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live:", error["message"])
            return 0
        print("[FAIL] live:", error["message"])
        return 1
    assert data["meta"]["total"] == len(data["results"]) > 0
    assert {row["state"] for row in data["results"]} == set(cli.STATES)
    print("[PASS] live:", data["meta"]["latest_data"], data["meta"]["total"], "NIAA stores")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
