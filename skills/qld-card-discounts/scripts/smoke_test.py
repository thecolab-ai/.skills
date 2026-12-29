#!/usr/bin/env python3
"""Read both directory files."""
from unittest.mock import patch

import cli
from test_contract import check_fixtures


def main():
    with patch.object(cli.time, "sleep"):
        check_fixtures()
    print("[PASS] fixture card filters, terms, checksum, broken rows and failures")
    for card in ("seniors", "companion"):
        result = cli.lookup([card])
        if result.get("error", {}).get("code") in (4, 5):
            print("[SKIP]", result["error"]["message"])
            return 0
        assert "error" not in result, result.get("error")
        meta = result["meta"]
        assert meta["paging_complete"] and 0 < meta["returned"] <= meta["total"]
        assert not meta["partial"], meta["skipped"][:2]
        print("[PASS] live", card, meta["returned"], "of", meta["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
