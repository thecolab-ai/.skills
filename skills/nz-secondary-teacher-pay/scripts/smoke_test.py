#!/usr/bin/env python3
"""Check base scales and effective periods."""
from pathlib import Path
import cli

BODY = (Path(__file__).resolve().parents[1] / "tests/fixtures/rates.html").read_text()


def fixture():
    stamp, scales = cli.parse(BODY)
    assert stamp == "2025-12-16" and len(scales["trained"]) == 10
    assert scales["trained"][5]["qualification_groups"] is None
    assert scales["trained"][-1]["qualification_groups"] == "G3+M, G4M, G5M"
    assert [r["amount"] for r in scales["untrained"][-1]["annual_nzd"]] == [88864, 91086, 92907]


def main():
    fixture()
    print("[PASS] fixture")
    result = cli.run(["untrained", "--step", "U1"])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    assert result["results"] and result["results"][0]["step"] == "U1"
    print("[PASS] live U1", result["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
