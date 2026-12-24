#!/usr/bin/env python3
"""Check register fixtures and the live export."""
from datetime import date
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

import cli

FILES = Path(__file__).resolve().parents[1] / "tests/fixtures"
CATALOGUE = json.loads((FILES / "catalogue.json").read_text(encoding="utf-8"))
CSV = (FILES / "grants.csv").read_bytes()


def invoke(*args, csv=CSV, catalogue=CATALOGUE, failure=None, expected=0):
    with patch.object(cli.nzfetch, "fetch_json", return_value=catalogue), patch.object(
            cli.nzfetch, "fetch_bytes", return_value=(csv, None, None), side_effect=failure):
        result = cli.lookup(list(args) + ["--json"], date(2026, 12, 23))
    assert result.get("error", {}).get("code", 0) == expected, result
    assert result["meta"]["source_url"] and result["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert not result["results"]
    return result


def fixtures():
    data = invoke("--round", "2024-25")
    assert len(data["results"]) == data["meta"]["total"] == 2
    assert data["results"][0]["amount_approved"] == "7216, 9044.20, 9619.50"
    assert data["results"][1]["abn"] is None
    assert data["meta"]["latest_data"] == "2026-09-24" and len(data["meta"]["warnings"]) == 2
    print("[PASS] fixture: approved amounts, withheld fields and overdue release")


def main():
    fixtures()
    result = subprocess.run([sys.executable, cli.__file__, "--recipient", "Red Cross", "--json"],
                            capture_output=True, text=True, timeout=70)
    data = json.loads(result.stdout)
    if result.returncode in (4, 5):
        print("[SKIP] live:", data["error"]["message"])
        return
    assert result.returncode == 0, data.get("error")
    assert data["meta"]["total"] >= len(data["results"]) > 0
    assert all("red cross" in row["organisation_recipient"].casefold() for row in data["results"])
    print("[PASS] live: grant register and recipient search")


if __name__ == "__main__":
    main()
