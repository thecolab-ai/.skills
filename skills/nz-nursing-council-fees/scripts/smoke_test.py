#!/usr/bin/env python3
"""Check the APC note, fees and a live fee schedule."""
from pathlib import Path
import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/fees.html").read_text()


def fixture():
    rows, skipped, note, link = cli.schedule(SAMPLE)
    assert not skipped and note == "Example APC conditions" and link[0].endswith("2025-sl1000/pdf")
    assert rows[0]["fee_payable"] == "$19.50" and "$1.00" in rows[0]["service"]
    assert rows[1]["service"] == "Sample (Trans-Tasman)" and rows[1]["fee_payable"] == "$1,200.00"


def main():
    fixture()
    print("[PASS] fixture")
    data = cli.run([])
    if "error" in data:
        skip = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        return 0 if skip else 1
    assert len(data["results"]) == data["meta"]["total"] > 0
    assert any("Annual practising" in r["section"] for r in data["results"])
    print("[PASS] live Council fees", data["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
