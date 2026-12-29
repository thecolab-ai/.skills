#!/usr/bin/env python3
"""Read the semester 1 2026 workbook and verify the territory total."""
import cli


def main():
    data = cli.lookup(["--period", "2026-s1"])
    if "error" in data:
        skip = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        return 0 if skip else 1
    assert data["meta"]["returned"] == 7 and not data["meta"]["partial"]
    assert data["results"][-1]["region"] == "NT Total"
    print("[PASS] six regions and NT Total", data["results"][-1]["students_suspended"], "students")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
