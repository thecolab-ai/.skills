#!/usr/bin/env python3
"""Check current MINESITES export."""
import cli


def main():
    from test_contract import checks, project_labels

    checks()
    project_labels()
    print("[PASS] fixture mine points, labels and filters")
    data = cli.lookup([])
    if "error" in data:
        skip = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        return 0 if skip else 1
    m = data["meta"]
    assert m["returned"] and m["total"] + m["skipped_count"] == m["layer_count"]
    print("[PASS] live", m["export_date"], m["total"], "mapped sites, skipped", m["skipped"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
