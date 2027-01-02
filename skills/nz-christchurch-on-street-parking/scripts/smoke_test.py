#!/usr/bin/env python3
"""Saved kerbs first, then two bounded live questions."""
import cli
from fixture_server import ask, smoke


def fixtures():
    data, _ = ask(cli, [])
    rows = {r["segment_id"]: r for r in data["results"]}
    assert rows[2770] == {"segment_id": 2770, "control": "Metered", "time_limit": "P60",
                          "hours": "Mon-Thurs 9am-5pm, Fri-Sun 9am-8.30pm", "hourly_rate_nzd": 5.2, "paymypark_area": "I4",
                          "spaces": 1, "clearway": "No", "service_status": "Active", "additional_information": None,
                          "last_edited": "2026-12-09T12:30:19+13:00", "centre_latitude": rows[2770]["centre_latitude"],
                          "centre_longitude": rows[2770]["centre_longitude"]}
    assert rows[1585]["service_status"] == "Temporarily unavailable" and rows[1585]["hourly_rate_nzd"] == 5.2
    assert rows[2180]["hourly_rate_nzd"] == 0 and rows[131]["hourly_rate_nzd"] is None
    assert rows[2810]["hourly_rate_nzd"] is None and "no rate" in rows[2810]["rate_note"]


def area(data):
    assert data["results"] and all(r["paymypark_area"] == "I4" for r in data["results"])
    assert not data["meta"]["partial"], data["meta"]["warnings"]


def central(data):
    assert data["meta"]["segments_matched"] >= 10 and not data["meta"]["partial"], data["meta"]["warnings"]
    assert any(r["control"] == "Metered" and r["hourly_rate_nzd"] for r in data["results"])


if __name__ == "__main__":
    raise SystemExit(smoke(cli, fixtures, (
        ("PayMyPark area I4", ["--area", "I4"], area),
        ("kerbs around the council offices", ["--address", "53 Hereford Street", "--summary"], central))))
