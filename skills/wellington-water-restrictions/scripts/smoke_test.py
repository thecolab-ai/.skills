#!/usr/bin/env python3
"""Check council-to-level joins offline and probe the public page once."""
from pathlib import Path

import cli

SAMPLE = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "restrictions.html"


def check_fixture():
    rows = {r["city"]: r for r in cli.parse(SAMPLE.read_text(encoding="utf-8"))}
    assert rows["Porirua"]["level"] == 1 and rows["Wellington"]["rules"][1] == "Sample timing."
    assert rows["Upper Hutt"]["rules"] == ["Second sample.", "Example & text."]
    assert rows["Lower Hutt"]["level"] == 0 and rows["Lower Hutt"]["rules"] is None


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture council levels, paragraph text and level zero")
    try:
        data = cli.lookup(None)
    except cli.nzfetch.FetchError as exc:
        print(f"[SKIP] network error: {exc}")
    else:
        assert data["meta"]["returned"] == 4 and data["meta"]["paging_complete"]
        assert all(r["summary"] and (r["rules"] or r["level"] == 0) for r in data["results"])
        print("[PASS] live council cards and matching restriction details")
