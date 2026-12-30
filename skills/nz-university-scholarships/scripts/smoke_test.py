#!/usr/bin/env python3
"""Check a trimmed directory and one live level."""
from datetime import date
from pathlib import Path

import cli

BODY = (Path(__file__).resolve().parents[1] / "tests/fixtures/awards.html").read_text()
ARGS = ["postgraduate"]


def fixture():
    first, second = cli.parse(BODY, ARGS[0], date(2026, 12, 23))
    assert first["award_url"] == cli.BASE + "/JudithClark"
    assert first["application_lines"][3] == "Round 2"
    assert first["application_lines"][-1] == "Applications close: 15 February the following year"
    assert second["review_notices"] and second["name"] == "Example & Sample"
    assert second["award_url"] is None and not second["application_lines"]


def main():
    fixture()
    print("[PASS] fixture: rounds, names and review notes")
    result = cli.run(["undergraduate"])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    meta = result["meta"]
    assert len(result["results"]) + meta["skipped_count"] == meta["total"]
    assert not result["results"] or any(r["application_lines"] for r in result["results"])
    print("[PASS] live: undergraduate directory entries", meta["returned"], "skipped", meta["skipped"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
