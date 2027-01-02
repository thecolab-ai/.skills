#!/usr/bin/env python3
"""Saved reports first, then two bounded live questions."""
import cli
from fixture_server import ask, smoke


def fixtures():
    data, server = ask(cli, ["reports", "--type", "water leak"], match=lambda a, f: "where" in a and (
        "IncidentType IN" not in a["where"] or f["attributes"]["IncidentType"] == "Water Leak"))
    assert [r["report_id"] for r in data["results"]] == [9574281, 9573273, 9573059]
    assert data["results"][0]["reported"] == "2026-12-30T21:13:12+13:00"
    assert set(data["results"][0]) == {"reported", "incident_type", "report_id"}
    assert data["meta"]["latest_data"] == "2026-12-30T21:13:12+13:00" and data["meta"]["complete"]


def recent(data):
    assert data["meta"]["total_matching"] > 0 and not data["meta"]["skipped_count"], data["meta"]["warnings"]
    assert all(set(r) == {"reported", "incident_type", "report_id"} for r in data["results"])
    assert [r["reported"] for r in data["results"]] == sorted((r["reported"] for r in data["results"]), reverse=True)


def counts(data):
    assert data["meta"]["reports_counted"] >= sum(r["reports"] for r in data["results"]) > 0


if __name__ == "__main__":
    raise SystemExit(smoke(cli, fixtures, (
        ("reports in the last week", ["reports", "--days", "7", "--limit", "50"], recent),
        ("counts around the council offices", ["counts", "--address", "53 Hereford Street", "--radius", "1000"], counts))))
