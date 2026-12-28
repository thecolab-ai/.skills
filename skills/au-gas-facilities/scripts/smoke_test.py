#!/usr/bin/env python3
"""One recent Gas Bulletin Board report."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture facility types, units and errors")
    out = cli.lookup(["production"])
    if out.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", out["error"]["message"])
        return 0
    if not out["results"] and "error" not in out:
        assert out["meta"]["total"] == 0 and "listed" in out["meta"]["note"]
        print("[PASS] live empty listing, coverage unknown")
        return 0
    rows = out["results"]
    assert len(rows) == out["meta"]["returned"], out.get("error")
    assert all(r["facility_type"] == "PROD" and r["quantity_tj"] for r in rows)
    print("[PASS] live production", out["meta"]["latest_data"], len(rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
