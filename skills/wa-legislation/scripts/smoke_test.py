#!/usr/bin/env python3
"""Check both register formats offline and one live Act."""
from pathlib import Path

import cli


def sample(key):
    return (Path(__file__).resolve().parents[1] / "tests" / "fixtures" / (key + ".html")).read_text(encoding="utf-8")


def check_fixture():
    index = cli.parse_index(sample("actsall_r"), "R")
    assert [r["listing"] for r in index] == ["in force", "ceased"]
    assert index[0]["act_year"] == "1987" and index[1]["identifier"] == "a147262"
    current = cli.parse_act(sample("law_a693"), "a693")
    assert current["currency_start"] == "2026-04-29" and current["currency_end"] == "Current"
    assert current["pdf_url"].endswith("&query=mrdoc_49316.pdf")
    old = cli.parse_act(sample("law_a147262"), "a147262")
    assert old["assent_date"] == "2020-04-23" and old["currency_end"] == "Repealed"


def main():
    check_fixture()
    print("[PASS] fixture: letter index and two version records")
    data = cli.run(["lookup", "a693"])
    if error := data.get("error"):
        if error["code"] in (4, 5):
            print("[SKIP] network error:", error["message"])
            return 0
        print("[FAIL]", error)
        return 1
    row = data["results"][0]
    assert row["act_number"] == "128 of 1987"
    print("[PASS] live:", row["title"], row["currency_start"], row["currency_end"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
