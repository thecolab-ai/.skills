#!/usr/bin/env python3
"""Check both NT environmental licence packages."""
import time
import cli


def main():
    for layer in cli.LAYERS:
        if layer == "discharges":
            time.sleep(10)  # catalogue crawl delay
        data = cli.lookup([layer])
        if "error" in data:
            skip = data["error"]["code"] in (4, 5)
            print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
            return 0 if skip else 1
        m = data["meta"]
        assert m["total"] + m["skipped_count"] == m["layer_count"]
        assert not m["total"] or m["unmapped_count"] < m["total"]
        print("[PASS]", m["export_date"], m["total"], layer, m["skipped_count"], "skipped",
              m["unmapped_count"], "without usable geometry")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
