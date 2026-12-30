#!/usr/bin/env python3
"""Check listing semantics and one public product search."""
from pathlib import Path
import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/cards.html").read_text(encoding="utf-8")


def check_fixture():
    (first, last), total = cli.parse(SAMPLE, "sample", 1)
    assert total == 2 and first["price_nzd"] == "1299.00" and first["from_price"]
    assert first["regular_nzd"] == "1399.00" and "Preorder" in first["availability_labels"][0]
    assert last["availability_labels"] == ["Sold Out"] and last["price_nzd"] == "99.00"
    assert last["regular_nzd"] is None and not last["from_price"]


def main():
    check_fixture()
    print("[PASS] fixture prices and availability")
    data = cli.lookup(["gaming"])
    if "error" in data:
        skip = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        return 0 if skip else 1
    assert 0 < len(data["results"]) <= data["meta"]["total"]
    assert all(r["price_nzd"] and r["title"] for r in data["results"])
    print("[PASS] live gaming", len(data["results"]), "of", data["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
