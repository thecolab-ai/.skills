#!/usr/bin/env python3
"""Check IRD NRWT tables offline and with a single live request."""
from test_contract import check_fixture
from cli import lookup


def main():
    check_fixture()
    print("[PASS] fixture NRWT bands, conditions and errors")
    data = lookup([])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    assert "error" not in data, data
    assert len(data["results"]) == data["meta"]["total"] == 41
    assert "f" in data["meta"]["rate_key"]
    print("[PASS] live IRD NRWT", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
