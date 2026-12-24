#!/usr/bin/env python3
"""Exercise the PDF parser offline and one live barcode group."""
from datetime import date
from pathlib import Path
from unittest.mock import patch
import zlib

import cli

STREAM = (Path(__file__).resolve().parents[1] / "tests/fixtures/price-stream.txt").read_bytes()


def sample(raw=STREAM):
    # Split the price across streams, like text operators in the original.
    split = raw.find(b"$1.") + 3
    pdf = (b"%PDF-1.6\r<</Linearized 1/L 000000/O 1/E 200/N 1/>>\r"
           b"<</Contents[14 0 R 15 0 R]/Type/Page>>\r")
    for number, part in enumerate((raw[:split], raw[split:]), 14):
        compressed = zlib.compress(part)
        pdf += f"{number} 0 obj\r<</Filter/FlateDecode/Length {len(compressed)}>>stream\r\n".encode()
        pdf += compressed + b"\r\nendstream\rendobj\r"
    pdf += b"%%EOF\n"
    return pdf.replace(b"000000", f"{len(pdf):06d}".encode(), 1)


def check_fixture():
    with patch.multiple(cli, EXPECTED_GROUPS=1, EXPECTED_PRODUCTS=2):
        effective, reference, rows = cli.parse(sample(), date(2026, 12, 12))
    assert effective == "2026-12-01" and reference == "2026-11-25"
    assert rows[0]["barcode"] == "1234567890128" and rows[0]["intended_maximum_aud_incl_gst"] == "1.20"
    assert rows[1]["description"] == "EXAMPLE 2KG" and rows[1]["category"] == "SAMPLE FOOD"


def main():
    check_fixture()
    print("[PASS] fixture: compressed streams, dates, barcode and amount")
    data = cli.request(["flour", "--json"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live", error["message"])
            return 0
        print("[FAIL] live", error["message"])
        return 1
    assert data["meta"]["returned"] == len(data["results"]) > 0
    print("[PASS] live", data["meta"]["effective_date"], len(data["results"]), "flour entries")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
