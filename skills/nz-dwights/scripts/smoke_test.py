#!/usr/bin/env python3
"""Check prices against a trimmed local page, then one live collection."""
from pathlib import Path
import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.html").read_text()


def check_fixture():
    rows, meta = cli.parse_page(SAMPLE, "example", 1)
    assert len(rows) == 2 and meta["partial"] and meta["skipped_count"] == 1
    assert "missing" in meta["skipped"][0] and not meta["paging_complete"]
    bag, tent = rows
    assert bag["from_price"] and bag["price_nzd"] == "539.10" and bag["available"]
    assert tent["original_nzd"] == "1599.99" and tent["price_nzd"] == "1359.99"
    assert not tent["available"] and tent["offer_label"] == "CLEARANCE"


def main():
    check_fixture()
    print("[PASS] fixture sale, clearance and missing card")
    data = cli.lookup(["dome-tents"])
    if "error" in data:
        skip = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        return 0 if skip else 1
    assert 0 < len(data["results"]) <= data["meta"]["total"]
    print("[PASS] live dome tents", len(data["results"]), "skipped", data["meta"]["skipped_count"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
