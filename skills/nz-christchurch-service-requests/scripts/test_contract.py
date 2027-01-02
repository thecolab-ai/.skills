#!/usr/bin/env python3
"""Offline checks of the report search."""
from pathlib import Path

import cli
from contract_test import run_contract_test
from fixture_server import ask, common_checks, reader_checks, text
from smoke_test import fixtures

URL = cli.LAYER.url


def main() -> int:
    reader_checks()
    fixtures()
    common_checks(cli, ["reports"], URL, required="ReportDateNZST")

    # Private columns are never asked for, and exact places are never returned.
    _, server = ask(cli, ["reports", "--address", "53 Hereford St", "--radius", "250", "--type", "leak"])
    records = [a for a in server.asked if "outFields" in a and a.get("geometry")]
    assert records[0]["outFields"] == "IncidentType,ReportDateNZST,ReportID,drvSnapSendSolveID" and records[0]["returnGeometry"] == "false"
    assert records[0]["geometry"] == "172.631864,-43.53175" and records[0]["distance"] == "250"
    assert "IncidentType IN ('Water Leak')" in records[0]["where"] and "ReportDateNZST >= TIMESTAMP '2026-12-01 00:00:00'" in records[0]["where"]
    ask(cli, ["reports", "--address", "53 Hereford St", "--radius", "50"], 2)

    data, _ = ask(cli, ["reports", "--type", "graffiti"],
                  change=lambda layers: layers[URL]["other_values"]["IncidentType"].append("Graffiti"))
    assert data["meta"]["incident_types_matched"] == ["Graffiti", "Graffiti on a fence, building or structure"]

    def overlapping(layers):
        layers[URL]["other_values"]["IncidentType"].extend([
            "Public Toilet", "Graffiti on a bus stop or public toilet", "Graffiti", "Graffiti - General",
            "Sewer General", "Sewer - General"])

    for label in ("Public Toilet", "Sewer General", "Sewer - General"):
        data, _ = ask(cli, ["reports", "--type", label], change=overlapping)
        assert data["meta"]["incident_types_matched"] == [label]
    data, _ = ask(cli, ["reports", "--type", "graffiti"], change=overlapping)
    assert data["meta"]["incident_types_matched"] == [
        "Graffiti", "Graffiti on a bus stop or public toilet", "Graffiti on a fence, building or structure"]

    # Dates are New Zealand days and the last one is included.
    _, server = ask(cli, ["reports", "--since", "2026-12-01", "--until", "2026-12-02"])
    assert server.asked[0]["where"] == ("ReportDateNZST >= TIMESTAMP '2026-12-01 00:00:00' AND "
                                        "ReportDateNZST < TIMESTAMP '2026-12-03 00:00:00'")
    for bad in (["--since", "2026-13-01"], ["--since", "1 Dec"], ["--since", "2027-01-05"], ["--days", "0"], ["--days", "9", "--since", "2026-12-01"],
                ["--since", "2026-12-05", "--until", "2026-12-01"], ["--type", "leek"], ["--type", ""], ["--type", "?"]):
        data, _ = ask(cli, ["reports", *bad], 2)
    data, _ = ask(cli, ["reports", "--type", "rubbish"], match=lambda a, f: False)
    assert data["results"] == [] and data["meta"]["incident_types_matched"] == ["Dumped Rubbish", "Rubbish and Bins - General"]

    # A feed that stopped is called stale. One report dated in the future does not hide that, or lose the others.
    def old(layers):
        for i, feature in enumerate(layers[URL]["features"]):
            feature["attributes"]["ReportDateNZST"] = 32_966_262_000_000 if i == 0 else 1_790_000_000_000 + i
    data, _ = ask(cli, ["reports"], change=old)
    assert data["meta"]["latest_data"].startswith("2026-09-") and data["meta"]["skipped_count"] == 1
    assert any("STALE" in w for w in data["meta"]["warnings"]) and len(data["results"]) == 6
    short, _ = ask(cli, ["reports", "--limit", "10"], count=9)
    assert short["meta"]["partial"] and "counted 9 records and sent 7" in short["meta"]["warnings"][0]

    data, _ = ask(cli, ["counts"])
    assert [r["reports"] for r in data["results"]] == [3, 2, 2] and data["meta"]["reports_counted"] == 7
    ask(cli, ["counts"], 6, count=900)
    ask(cli, ["counts"], 6, count=8)
    ask(cli, ["counts"], 6, count=1, change=lambda layers: layers[URL]["statistics"].update(features=[]))
    day, _ = ask(cli, ["reports", "--days", "1"])
    assert day["meta"]["reported_from"] == "2026-12-30"
    data, _ = ask(cli, ["counts"], count=0, change=lambda layers: layers[URL]["statistics"].update(features=[]))
    assert data["results"] == [] and data["meta"]["reports_counted"] == 0
    assert "Water Leak: 3 reports" in text(cli, ["counts"]) and "Wed 30 Dec 2026, 21:13 NZ time" in text(cli, ["reports"])
    return run_contract_test(Path(__file__).resolve().parents[1])


if __name__ == "__main__":
    raise SystemExit(main())
