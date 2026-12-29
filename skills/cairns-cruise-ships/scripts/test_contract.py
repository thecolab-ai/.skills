#!/usr/bin/env python3
"""Offline tests for the Ports North schedule and errors."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import NOW, check, fixture, sample
from contract_test import audit_skill


def probe(expected, pdf, *args, failure=None):
    with patch.object(cli, "datetime", wraps=datetime) as clock, \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=(pdf, "application/pdf", cli.URL),
                         side_effect=failure), redirect_stdout(io.StringIO()) as out:
        clock.now.return_value = NOW
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected and data["meta"]["source_url"] == cli.URL, data
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    check()
    first = sample()
    blank = first[:first.index("1 0 0 1 24.7")] + first[first.index("1 0 0 1 18.74"):]
    probe(6, fixture(blank))
    probe(6, fixture(first, blank))
    probe(6, fixture(blank.replace("Vessel", "Ship")))
    mixed = fixture(first, blank.replace("SCHEDULE - 2026", "SCHEDULE - 2027"))
    probe(6, mixed, "--month", "2027-01")
    probe(6, mixed, "--ship", "Missing")
    for filters in ((), ("--month", "2026-01")):
        verified = probe(0, mixed, *filters)
        assert verified["results"] == probe(0, fixture(first))["results"]
        assert verified["meta"]["partial"] and "2027" in verified["meta"]["warning"]
    second = first.replace("( 1)", "( 2)").replace("Example Ship", "Test Two").replace("Fri", "Wed")
    pdf = fixture(first, second.replace("10 Jan", "08 Jan"))
    result = probe(0, pdf, "--month", "2026-01", "--ship", "two")
    assert result["meta"]["total"] == 2 and result["meta"]["returned"] == 1
    assert result["meta"]["latest_data"] == "2026-09-24T08:16"
    assert result["meta"]["pages"] == 2 and "stale" in result["meta"]["warning"]
    assert result["results"][0]["page"] == 2 and len(result["results"][0]["issues"]) == 2
    headings = [(442, "Agent"), (511, "Port from"), (590, "Port to"), (648, r"\(metres\)"),
                (656, "LOA"), (704, "Passengers"), (710, "capacity"), (775, "capacity"), (784, "Crew")]
    extras = "".join(f"1 0 0 1 {x} -83 Tm\n({t})Tj\n" for x, t in headings)
    extras += "".join(f"1 0 0 1 {x} -{y} Tm\n({t})Tj\n" for x, y, t in [
        (430, 122, "Example"), (505, 122, r"Bay \(NZ\)"), (580, 122, "Harbour"),
        (650, 122, "120.50"), (720, 123.6, "900"), (787, 123, "300")])
    detailed = first.replace("ET\n", extras + "ET\n")
    full = probe(0, fixture(detailed))
    row, = full["results"]
    with patch.object(cli, "lookup", return_value=full), redirect_stdout(io.StringIO()) as out:
        assert cli.main([]) == 0
    assert "Call 1" in out.getvalue() and "Passenger capacity 900" in out.getvalue()
    assert (row["agent"], row["port_from"], row["port_to"]) == ("Example", "Bay (NZ)", "Harbour")
    assert (row["loa_metres"], row["passenger_capacity"], row["crew_capacity"]) == ("120.50", 900, 300)
    assert result["results"][0]["port_from"] is None
    # A change in the optional columns must not hide a verified vessel and timetable.
    for changed in (detailed.replace("Passengers", "Unknown"), detailed.replace("(900)", "(TBD)"),
                    detailed.replace("511 -83", "485 -83")):
        partial = probe(0, fixture(changed, second), "--ship", "Example")
        kept, = partial["results"]
        assert kept["arrival"] == row["arrival"] and kept["departure"] == row["departure"]
        assert kept["passenger_capacity"] is None and kept["issues"]
        assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 0
        assert "Example Ship" in partial["meta"]["warning"]
        probe(2, fixture(changed, second), "--ship", "Missing")
    for broken in (first.replace("23:30", "24:00"), first.replace("(10 Jan 26)Tj\n", "")):
        partial = probe(0, fixture(broken, second))
        assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1
        assert "Example Ship" in partial["meta"]["skipped"][0] and "Skipped 1" in partial["meta"]["warning"]
        assert [r["number"] for r in partial["results"]] == [2]
        probe(6, fixture(broken, second), "--ship", "Example")
    probe(2, pdf, "--ship", "Missing")
    probe(2, pdf, "--month", "2026-13")
    probe(2, pdf, "--month", "2026-02")
    probe(6, b"")
    probe(6, pdf[:-7])
    probe(6, pdf.replace(b"/Count 2", b"/Count 3"))
    probe(6, fixture(first, first))
    for old, new in (("SEAPORT", "PORT"), ("ARRIVAL", "OTHER"), ("( 1)", "( 3)"),
                     ("23:30", "24:00"), ("45 -122.1", "145 -122.1"), ("September 2026", "September 2030"),
                     ("(Example Ship)Tj", ""), ("10 Jan", "32 Jan"), ("(J)", "(Z)")):
        assert old in first
        probe(6, fixture(first.replace(old, new)))
    probe(4, pdf, failure=cli.nzfetch.Blocked("403"))
    limited = probe(4, pdf, failure=cli.nzfetch.RateLimited("429", retry_after="60"))
    assert limited["error"]["retry_after"] == "60"
    probe(5, pdf, failure=cli.nzfetch.FetchError("timeout"))
    return 0


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain("  ’ ") == ""
    raise SystemExit(main())
