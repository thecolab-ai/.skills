#!/usr/bin/env python3
"""Read the current public venue calendar."""
import cli


def main():
    data = cli.lookup([])
    if "error" in data:
        skip = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        return 0 if skip else 1
    m = data["meta"]
    assert m["returned"] + m["skipped_count"] == m["listed"] and m["paging_complete"]
    assert all(r["first_date"] <= r["last_date"] and r["url"].startswith(cli.URL) for r in data["results"])
    print("[PASS] venue calendar", m["returned"], "of", m["listed"], "cards", m["skipped"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
