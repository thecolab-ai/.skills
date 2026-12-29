#!/usr/bin/env python3
"""Check online listings, stock labels and prices."""
from pathlib import Path
import cli


def fixture():
    return (Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.html").read_text(encoding="utf-8")


if __name__ == "__main__":
    assert len(cli.parse(fixture())) == 3
    print("[PASS] fixture")
    data = cli.lookup([])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP]", data["error"]["message"])
            raise SystemExit(0)
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(1)
    assert len(data["results"]) == data["meta"]["listed"] > 0
    print("[PASS] live product grid", data["meta"]["total"])
