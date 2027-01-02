#!/usr/bin/env python3
"""Fixtures, then the live register and its newest notice."""
import cli
from test_contract import check_fixtures


def live(name: str, argv: list[str]) -> tuple[bool, dict]:
    data = cli.run(argv)
    if "error" in data:
        error = data["error"]
        skip = error["code"] in (4, 5)
        print(f"[{'SKIP' if skip else 'FAIL'}] live {name}: {error['message']}")
        return skip, data
    good = not data["meta"]["partial"]
    print(f"[{'PASS' if good else 'FAIL'}] live {name}: {data['meta']['total']} found, warnings {data['meta']['warnings']}")
    return good, data


def main() -> int:
    check_fixtures()
    print("[PASS] fixture register and notices")
    good, data = live("register", ["list"])
    if good and data["results"]:
        good, _ = live("notice", ["show", data["results"][0]["id"]])
    return 0 if good else 1


if __name__ == "__main__":
    raise SystemExit(main())
