#!/usr/bin/env python3
"""Run the parser on real trimmed rows and one live lookup."""
from pathlib import Path

import cli


def main():
    body = (Path(__file__).resolve().parents[1] / "tests/fixtures/services.csv").read_bytes()
    rows = cli.parse_csv(body)
    assert len(rows) == 3 and rows[0]["suburb"] is None
    assert rows[1]["name"] == "Te Kōhanga Reo o Taupō" and rows[1]["licensed_under_twos"] == 5
    print("[PASS] fixture: locations, service names and licensed places")
    result = cli.run(["--city", "Auckland", "--limit", "1"])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    assert result["results"][0]["city"] == "Auckland"
    assert result["meta"]["total"] > 1 and result["meta"]["latest_data"]
    print("[PASS] live: Auckland services and release date", result["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
