#!/usr/bin/env python3
"""Saved shutoffs first, then two bounded live questions."""
import cli
from fixture_server import ask, smoke


def fixtures():
    rows = {r["shutoff_id"]: r for r in ask(cli, [])[0]["results"]}
    assert set(rows) == {17504, 17500, 17443, 17297, 17403, 16931, 17068}
    burst = rows[17504]
    assert (burst["kind"], burst["work_status"], burst["suburbs"]) == ("Reactive", "Started", "Scarborough")
    assert (burst["actual_start"], burst["planned_finish"]) == ("2026-12-30T17:21:27+13:00", "2026-12-30T19:00:00+13:00")
    assert burst["planned_start"] is None and burst["actual_finish"] is None and burst["properties_affected"] == 135
    assert burst["timing"] == "past" and rows[17297]["timing"] == "later" and rows[16931]["properties_affected"] == 0
    assert rows[17403]["request_status"] == "Awaiting Approval" and rows[17403]["planned_start"] == "2027-01-14T09:00:00+13:00"


def listed(data):
    counts = data["meta"]["by_timing"]
    assert sum(counts.values()) == data["meta"]["total_matching"] == len(data["results"]) and not data["meta"]["partial"]
    assert all(r["request_status"] != "Cancelled" and r["application_status"] != "Withdrawn" for r in data["results"])


def everything(data):
    assert data["meta"]["total_matching"] > 200, "the full list, with cancelled jobs, is far shorter than before"


if __name__ == "__main__":
    raise SystemExit(smoke(cli, fixtures, (("shutoffs listed now", ["--limit", "200"], listed),
                                           ("with cancelled jobs", ["--include-cancelled", "--limit", "1"], everything))))
