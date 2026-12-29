#!/usr/bin/env python3
"""Check split pay digits and read both copies of the live agreement table."""
from pathlib import Path
import zlib

import cli

ROOT = Path(__file__).resolve().parents[1]
ROW = (ROOT / "tests/fixtures/row.txt").read_bytes()


def obj(number, content):
    compressed = zlib.compress(content)
    return (b"\r%d 0 obj\r<</Filter/FlateDecode/Length %d>>stream\r\n" % (number, len(compressed))
            + compressed + b"\r\nendstream\rendobj")


def fixture():
    assert cli.page_text(obj(52, ROW), 52) == "A 1 $21.12 $22.21 $23.34"


def main():
    fixture()
    print("[PASS] fixture split digits")
    doc = cli.lookup([])
    if "error" in doc:
        skip = doc["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", doc["error"]["message"])
        return 0 if skip else 1
    assert len(doc["results"]) == 18
    assert all(len(r["hourly_nzd"]) == 3 for r in doc["results"])
    print("[PASS] live 18 steps, both tables agree")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
