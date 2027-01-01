#!/usr/bin/env python3
"""Check weekly StudyLink rates."""
from pathlib import Path
import cli

BODY = (Path(__file__).resolve().parents[1] / "tests/fixtures/rates.html").read_text()


def fixture():
    rows = cli.parse(BODY)
    assert len(rows) == 20 and rows[0]["category"].endswith("up to")
    assert rows[0]["net_at_m"] == "286.35" and rows[0]["gross"] == "321.64"


def main():
    fixture()
    print("[PASS] fixture")
    result = cli.run(["--group", "couple-earning"])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    assert result["results"] and len(result["results"]) == 6
    print("[PASS] live couple income band", result["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
