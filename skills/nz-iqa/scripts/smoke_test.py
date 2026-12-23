#!/usr/bin/env python3
"""Check both fixtures and the live wait page."""
from pathlib import Path
import cli

ROOT = Path(__file__).resolve().parents[1] / "tests/fixtures"
FEES = (ROOT / "fees.html").read_text()
WAIT = (ROOT / "wait.html").read_text()


def fixture():
    rows, fields = cli.fees(FEES)
    assert rows[0]["nzd"] == 445 and fields["latest_data"] == "2026-11-05"
    assert rows[1]["nzd"] == 275 and "waived" in rows[1]["description"]
    assert rows[3]["nzd"] == 150 and "in addition" in rows[3]["printed_fee"]
    assert "10 weeks" in cli.wait(WAIT)[0][0]["wait_notice"]


def main():
    fixture()
    print("[PASS] fee and wait fixtures")
    data = cli.run(["wait"])
    if "error" in data:
        skip = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        return 0 if skip else 1
    assert "IQA" in data["results"][0]["wait_notice"]
    print("[PASS] live IQA wait")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
