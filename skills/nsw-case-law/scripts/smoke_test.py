#!/usr/bin/env python3
"""Check NSW Caselaw listings in the register."""
import json
from pathlib import Path

import cli

SAMPLE = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "list.json"


def check_fixture():
    rows, meta = cli.parse(json.loads(SAMPLE.read_text()), 2026, None, 1)
    assert len(rows) == 2 and meta["restricted_omitted"] == 1
    assert rows[-1]["amendment"] and rows[0]["decision_date"] == "2026-12-23"
    assert rows[0]["last_published_at"].endswith("+11:00")


def main():
    check_fixture()
    print("[PASS] fixture: flags, restricted row and Sydney dates")
    data = cli.run(["2026", "--court", "NSWCCA"])
    if error := data.get("error"):
        if error["code"] in (4, 5):
            print("[SKIP] network error:", error["message"])
            return 0
        print("[FAIL]", error)
        return 1
    assert data["results"] and all("NSWCCA" in r["citation"] for r in data["results"])
    print("[PASS] live:", data["meta"]["returned"], "public on first page of", data["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
