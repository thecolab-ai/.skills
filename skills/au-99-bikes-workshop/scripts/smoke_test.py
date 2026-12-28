#!/usr/bin/env python3
"""Check both views of the workshop fees."""
from pathlib import Path
from unittest.mock import patch
import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/workshop.html").read_text()


def counts():
    return patch.multiple(cli, ADDON_COUNT=1, GROUP_COUNT=2, OPTION_COUNT=2)


def fixture():
    with counts():
        hub, tyre, addon = cli.parse(PAGE)
    assert hub["with_service"] == "$35 EA" and tyre["with_service"] == "Not Included"
    assert addon["by_package"]["Premium"] == "Club Price $30"
    assert addon["by_package"]["Ultimate"] == "Included"


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture option prices and add-on spans")
    data = cli.lookup(["hub overhaul"])
    if "error" in data:
        error = data["error"]
        skipped = error["code"] in (4, 5)
        print("[SKIP]" if skipped else "[FAIL]", error["message"])
        raise SystemExit(0 if skipped else 1)
    assert len({r["table"] for r in data["results"]}) == 2
    print("[PASS] live workshop menus", data["meta"]["total"], "rows")
