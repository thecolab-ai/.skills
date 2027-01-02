#!/usr/bin/env python3
"""Fixture checks plus one live look at IPONZ's timeframes page."""
import cli
from testkit import fixture, live


def check_fixture():
    rows, skipped, notes = cli.parse(fixture("timeframes.html"), "December")
    assert not skipped and not notes and len(rows) == 39
    queue = rows[0]
    assert queue["kind"] == "queue" and queue["submitted_up_to"] == "2026-10-07" and queue["queue_month"] == "December"
    by = {(r["right"], r["item"]): r for r in rows}
    biotech = by["patent", "First examination report, Biotech patents"]
    assert (biotech["value"], biotech["unit"], biotech["current_as_of"]) == (34, "months", "2026-10-22")
    assert biotech["counted_from"] == "receipt of a request for examination"
    design = by["design", "Initial design applications"]
    assert (design["value"], design["unit"], design["limit"]) == (30, "working days", "within")
    marks = [r for r in rows if r["item"] == "Trade Mark applications"]
    # 60 working days is current. The usual 15 is mentioned on the page but is not a current target.
    assert [r["value"] for r in marks] == [60, 60] and all(r["current_as_of"] == "2026-09" for r in marks)
    assert by["proceedings", "Notices of opposition"]["value"] == 2 and by["proceedings", "Issued"]["value"] == 60


def check_live(data):
    kinds = {(r["right"], r["kind"]) for r in data["results"]}
    assert {("trade-mark", "queue"), ("patent", "timeframe"), ("design", "timeframe")} <= kinds, kinds
    assert len(data["results"]) > 20 and data["meta"]["latest_data"] >= "2026-10"


def main():
    check_fixture()
    print("[PASS] fixture timeframes")
    return live(["show"], check_live)


if __name__ == "__main__":
    raise SystemExit(main())
