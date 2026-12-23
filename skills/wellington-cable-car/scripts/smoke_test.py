#!/usr/bin/env python3
"""Read the public timetable once and check both tables."""
from pathlib import Path

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/timetable.html").read_text(encoding="utf-8")


def check_fixture():
    fares = cli.parse(SAMPLE, "fares", "supergold")
    assert [r["fare"] for r in fares["results"]] == ["Free", "From $1"]
    assert fares["meta"]["total"] == 12 and fares["meta"]["conditions"]["NZ SuperGold"] == "Eligibility."
    hours = cli.parse(SAMPLE, "hours")
    assert hours["results"][-1]["days"] == "Sunday & Public Holidays"
    assert hours["meta"]["notice"] == "Reduced service. See Holiday Hours."
    assert hours["meta"]["timetable_links"] == ["https://www.wellingtoncablecar.co.nz/sites/default/files/sample.pdf"]


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture fare qualifiers and seasonal notices")
    try:
        page = cli.nzfetch.fetch_text(cli.URL, allowed_hosts={"www.wellingtoncablecar.co.nz"}, timeout=10, max_bytes=500_000)
    except cli.nzfetch.FetchError as exc:
        print(f"[SKIP] network error: {exc}")
    else:
        assert len(cli.parse(page, "fares")["results"]) == 12
        assert len(cli.parse(page, "hours")["results"]) == 4
        print("[PASS] live 12 visitor fares and 4 ordinary hour rows")
