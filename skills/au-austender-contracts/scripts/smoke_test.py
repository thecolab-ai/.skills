#!/usr/bin/env python3
"""Check an amended notice after exercising the offline fixtures."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    result = cli.run(["CN4128968", "--json"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live", error["message"])
            return 0
        print("[FAIL] live", error)
        return 1
    assert len(result["results"]) == result["meta"]["total"] >= 3
    assert result["results"][2]["version"] == "CN4128968-A2"
    assert result["results"][0]["currency"] == "AUD"
    print("[PASS] live AusTender CN4128968 with amendment releases", result["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
