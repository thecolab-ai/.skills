#!/usr/bin/env python3
"""Check fee layout offline, then both tables live."""
from pathlib import Path
import cli

PAGE = (Path(__file__).resolve().parents[1] / "tests/fixtures/fees.html").read_text()


def fixture():
    manu, renwick, urgent = cli.parse(PAGE)
    assert manu["practice"] == "Manu Ora" and "14–17: $32.00 / CSC $13.00" in manu["fees"]["Nurse Consult"]
    assert renwick["fees"]["18+ Years"] == "Standard $54.00 (18–64) / CSC $19.50 | 65+: $52.50 / CSC $19.50"
    assert renwick["fees"]["Visitor Fee"].endswith("65+: $80.00")
    assert urgent["practice"] == cli.URGENT and "enrolled Marlborough" in urgent["conditions"]
    assert urgent["fees"]["18+ Years"] == "Standard $75.00 / CSC $60.00"


def main():
    fixture()
    print("[PASS] fixture")
    data = cli.run([])
    if "error" in data:
        skip = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        return 0 if skip else 1
    assert data["results"] and (data["meta"]["partial"] or
                                (len(data["results"]) >= 2 and data["results"][-1]["practice"] == cli.URGENT))
    print("[PASS] GP and urgent care rows", data["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
