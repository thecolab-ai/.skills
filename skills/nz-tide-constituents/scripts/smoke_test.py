#!/usr/bin/env python3
"""Fixtures, then every station in LINZ's current ZIP file and one station's constants."""
import cli
from test_contract import check_fixtures


def live(name: str, argv: list[str], check) -> bool:
    data = cli.run(argv)
    if "error" in data:
        error = data["error"]
        skip = error["code"] in (4, 5)
        print(f"[{'SKIP' if skip else 'FAIL'}] live {name}: {error['message']}")
        return skip
    good = not data["meta"]["partial"] and check(data["results"])
    print(f"[{'PASS' if good else 'FAIL'}] live {name}: {data['meta']['total']} found, warnings {data['meta']['warnings']}")
    return good


def main() -> int:
    check_fixtures()
    print("[PASS] fixture stations and constants")
    good = live("stations", ["stations"], lambda rows: len(rows) >= 40)
    good = good and live("Auckland M2", ["show", "Auckland", "--constituent", "M2"],
                         lambda rows: 90 < rows[0]["constituents"][0]["amplitude_cm"] < 140)
    return 0 if good else 1


if __name__ == "__main__":
    raise SystemExit(main())
