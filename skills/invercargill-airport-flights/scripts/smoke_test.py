#!/usr/bin/env python3
"""Check an offline sample and one live flight board."""
from pathlib import Path

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.html").read_text(encoding="utf-8")


def check_fixture():
    board = cli.parse(SAMPLE)
    outbound, = board["departures"]
    inbound, = board["arrivals"]
    assert outbound["flight"] == "NZ 5704" and outbound["codeshares"] == ["SQ 4514", "QF 8616"]
    assert outbound["time_display"] == "08:35" and outbound["other_airport"] == "Christchurch"
    assert inbound["flight"] == "NZ 0699" and inbound["gate"] == "2"
    assert inbound["status_text"] == "As Scheduled" and inbound["other_airport"] == "Auckland"


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture directions, codeshares, time and gate")
    data = cli.lookup([])
    error = data.get("error")
    if error and error["code"] in (4, 5):
        print("[SKIP] network error:", error["message"])
    elif error:
        print("[FAIL]", error["message"])
        raise SystemExit(1)
    else:
        assert data["results"] and len(data["results"]) == sum(data["meta"]["counts"].values())
        assert all(r["flight"].startswith("NZ") and r["other_airport"] for r in data["results"])
        print("[PASS] live board", data["meta"]["counts"])
