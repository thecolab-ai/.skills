#!/usr/bin/env python3
"""Check prepay rates and one live table."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture rate tables, boundaries and errors")
    data = cli.lookup([])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    assert "error" not in data, data
    assert data["results"] and data["meta"]["total"] == len(data["results"])
    assert data["meta"]["gst_included"] and data["meta"]["conditions"]
    print("[PASS] live 2degrees", data["meta"]["total"], data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
