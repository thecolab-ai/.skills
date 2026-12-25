#!/usr/bin/env python3
"""Offline extracts and live NSW fishing equipment tables."""
from datetime import date
from pathlib import Path

import cli

ROOT = Path(__file__).resolve().parents[1]
PAGES = {w: (ROOT / f"tests/fixtures/{w}.html").read_text(encoding="utf-8") for w in cli.COLUMNS}
TODAY = date(2026, 12, 24)


def fixtures():
    salt, meta = cli.parse(PAGES["saltwater"], "saltwater", TODAY)
    assert not meta["partial"] and len(salt) == 12 and meta["latest_data"] == "January 2026"
    assert salt[5][cli.COLUMNS["saltwater"][1]] == "2 traps"
    assert "hand jigging" in meta["conditions"] and "Invertebrates" in meta["prohibited"]
    fresh, meta = cli.parse(PAGES["freshwater"], "freshwater", TODAY)
    assert not meta["partial"] and len(fresh) == 5 and "Lake Hume" in meta["scope"]
    assert "4 (rigged" in fresh[0][cli.COLUMNS["freshwater"][3]]
    assert "3 (artificial flies" in fresh[2][cli.COLUMNS["freshwater"][2]]
    assert "200 mm" in meta["conditions"] and "Crayfish" in meta["prohibited"]


def main():
    fixtures()
    print("[PASS] fixture: jigging, possession, trout waters and net dimensions")
    for water in cli.COLUMNS:
        data = cli.lookup([water])
        if "error" in data:
            error = data["error"]
            skip = error["code"] in (4, 5)
            print("[SKIP]" if skip else "[FAIL]", error["message"])
            return 0 if skip else 1
        assert not data["meta"]["partial"] and data["meta"]["total"] == len(data["results"])
        assert len(data["results"]) >= (12 if water == "saltwater" else 5)
        print("[PASS] live", water, len(data["results"]), "rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
