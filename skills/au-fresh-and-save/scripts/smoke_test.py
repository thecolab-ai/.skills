#!/usr/bin/env python3
"""Check offline prices and one live unfiltered basket."""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli

ARGS = ["prices", "Beerwah", "--vs", "Coles", "--json"]


def check_fixture():
    doc = (Path(__file__).resolve().parents[1] / "tests/fixtures/prices.html").read_text()
    with patch.object(cli, "fetch_text", return_value=doc), patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime(2026, 12, 23)
        output = cli.request(ARGS + ["--match", "sample"])
        assert "error" not in output, output
        assert output["meta"]["latest_data"] == "2026-12-23"
        assert output["meta"]["source_url"] == cli.BASE + "beerwah/"
        assert output["meta"]["basket_competitor_aud"] == "2.45"
        assert output["results"] == [{"product": "Sample 500g", "fresh_and_save_aud": "1.23", "competitor_aud": "2.45"}]
    return doc


def main():
    check_fixture()
    print("[PASS] fixture: product label, amounts, date and totals")
    data = cli.request(ARGS)
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live:", error["message"])
            return 0
        print("[FAIL] live:", error["message"])
        return 1
    assert data["results"] and data["meta"]["total"] == len(data["results"]) + data["meta"]["skipped_count"]
    assert data["meta"]["competitor"] == "Coles"
    print("[PASS] live:", data["meta"]["latest_data"], len(data["results"]), "Beerwah lines")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
