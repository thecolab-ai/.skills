#!/usr/bin/env python3
"""Check FMA OCR tables offline and with a single live request."""
from test_contract import check_fixture
from cli import lookup


def main():
    check_fixture()
    print("[PASS] fixture effective dates, profiles and errors")
    data = lookup([])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    assert "error" not in data, data
    assert len(data["results"]) + data["meta"]["skipped_count"] == data["meta"]["total"] == 16
    assert len(data["meta"]["profiles"]) == 2
    print("[PASS] live FMA OCR", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
