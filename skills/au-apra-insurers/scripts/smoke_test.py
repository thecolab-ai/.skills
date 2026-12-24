#!/usr/bin/env python3
"""Check each distinct APRA insurer register."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    for kind, term in (("general", "Allianz"), ("life", "TAL Life"), ("health", "Medibank")):
        data = cli.run([kind, term, "--json"])
        if "error" in data:
            error = data["error"]
            skip = error["code"] in (4, 5)
            print("[SKIP]" if skip else "[FAIL]", "live", kind, error["message"])
            return 0 if skip else 1
        assert data["results"] and all(term.casefold() in r["name"].casefold() for r in data["results"])
        assert data["meta"]["total"] == len(data["results"])
        print("[PASS] live", kind, data["meta"]["register_rows"], data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
