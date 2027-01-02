#!/usr/bin/env python3
"""Fixture check, then one bounded live look at the tax account (two requests, ten seconds apart)."""
import cli
from testkit import FIXTURES, ask, live


def replies(url: str, old: str = "", new: str = ""):
    if not url.endswith(".csv"):
        return (FIXTURES / "release.html").read_bytes()
    name = next(n for n, (prefix, _, _) in cli.ACCOUNTS.items() if prefix in url)
    text = (FIXTURES / f"{name}.csv").read_text(encoding="utf-8")
    assert old in text
    return ("\ufeff" + (text.replace(old, new, 1) if old else text)).encode()


def fixture() -> None:
    data = ask("expenditure", "councils", "wastewater", "operating", replies=replies)
    got = {r["unit"]: r["values"] for r in data["results"]}
    assert got["$ million"] == [{"year_ended_march": 2024, "value": 1231, "flag": "provisional"}]
    assert got["%"][0]["value"] == 12.2 and data["meta"]["released"] == "2026-03-05"


def main() -> int:
    fixture()
    print("[PASS] fixture: council wastewater spending")
    data = live("tax", "--from", "2023")
    if data:
        total = next(r for r in data["results"] if r["series"] == "Total environmental taxes")
        assert total["unit"] == "$ million" and all(3000 < v["value"] < 20000 for v in total["values"])
        assert len(data["results"]) >= 45 and not data["meta"]["partial"], data["meta"]
        print("[PASS] live:", data["meta"]["latest_data"], len(data["results"]), "tax series")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
