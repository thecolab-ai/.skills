#!/usr/bin/env python3
"""Check listing fields and a small live query."""
from pathlib import Path
import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"
PAGE = (FIXTURES / "source-sample.html").read_text()


def check_fixture():
    rows, meta = cli.parse(PAGE, "/products/sample")
    assert meta["sku"] == "123" and meta["variant_id"] == "15"
    assert meta["total"] == 3 and not meta["partial"]
    assert rows[0]["stock"] == "Out of stock" and rows[0]["supports_click_collect"]
    assert rows[2]["stock"] == "In stock" and not rows[2]["supports_click_collect"]


def main():
    check_fixture()
    print("[PASS] fixture")
    data = cli.lookup(["florian-12-light-pendant-antique-brass"])
    if "error" in data:
        code = data["error"]["code"]
        print("[SKIP]" if code in (4, 5) else "[FAIL]", data["error"]["message"])
        return 0 if code in (4, 5) else 1
    assert data["meta"]["returned"] == len(data["results"]) > 0
    print("[PASS] live showrooms", len(data["results"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
