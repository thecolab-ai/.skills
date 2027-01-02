#!/usr/bin/env python3
"""Fixture checks plus one live look at IPONZ's three fee pages."""
import cli
from testkit import fixture, live


def check_fixture():
    found = {}
    for kind, count in (("trade-mark", 10), ("patent", 29), ("design", 6)):
        rows, _, gst, skipped, _ = cli.parse(fixture(kind + ".html"), kind)
        assert len(rows) == count and not skipped and "do not include GST" in gst, (kind, len(rows), skipped)
        found[kind] = rows
    marks = [r for r in found["trade-mark"] if r["item"].startswith("Application for a trade mark (per class)")]
    assert [r["nzd"] for r in marks] == [100, 70, 50] and len(marks[2]["conditions"]) == 2
    patent = {r["item"]: r for r in found["patent"]}
    excess = next(r for r in found["patent"] if r["section"] == "Excess claims fee")
    assert excess["nzd"] == 120 and excess["amount_applies"] == "for each 5th claim over 25"
    assert patent["International fee"]["nzd"] == 2864 and patent["International fee"]["fees_updated"] == "2026-12-01"
    assert patent["Provisional specification"]["fees_updated"] == "2020-02-13"
    assert patent["e-PCT PDF Filing reduction"]["kind"] == "reduction"
    assert all(r["fees_updated"] is None for r in found["design"])


def check_live(data):
    assert {r["right"] for r in data["results"]} == {"trade-mark", "patent", "design"}, data["meta"]["skipped"]
    assert len(data["results"]) > 30 and all(r["nzd"] > 0 and r["gst"] == "excluded" for r in data["results"])


def main():
    check_fixture()
    print("[PASS] fixture fees")
    return live(["show"], check_live)


if __name__ == "__main__":
    raise SystemExit(main())
