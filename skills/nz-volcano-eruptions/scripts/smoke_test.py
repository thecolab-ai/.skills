#!/usr/bin/env python3
"""One two-stage New Zealand catalogue query."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture BCE, uncertain, missing and zero VEI")
    data = cli.run(["--volcano", "Whakaari", "--year", "2019", "--json"])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP] network:", data["error"]["message"])
            return 0
        print("[FAIL]", data["error"])
        return 1
    assert any(cli.describe(r["start"]) == "2019-12-09" and r["volcano_number"] == 241040
               for r in data["results"])
    print("[PASS] live 2019 Whakaari eruption")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
