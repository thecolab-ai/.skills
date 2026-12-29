#!/usr/bin/env python3
"""Check payment columns and one live service."""
from pathlib import Path

import cli


def fixture(service):
    return (Path(__file__).resolve().parents[1] / "tests/fixtures" / (service + ".html")).read_text()


def checks():
    rows, _ = cli.parse(fixture("temuka"), "temuka")
    assert rows[0]["prices"] == {"Cash": "$7.00", "Metrocard": "$6.00"}
    assert rows[2]["prices"]["Cash"] == "N/A"
    rows, _ = cli.parse(fixture("school"), "school")
    assert rows[1]["prices"] == {"Cash": "$2.30", "Metrocard": "$1.30"}
    rows, notes = cli.parse(fixture("myway"), "myway")
    assert rows[2]["prices"]["Fares"] == "Free" and "Cash is excluded." in notes


if __name__ == "__main__":
    checks()
    print("[PASS] fixture payment columns")
    try:
        page = cli.nzfetch.fetch_text(cli.BASE + cli.SERVICES["temuka"][0], allowed_hosts={cli.HOST}, timeout=15)
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] network error:", exc)
    else:
        rows, notes = cli.parse(page, "temuka")
        assert rows and notes and all("Metrocard" in r["prices"] for r in rows)
        print("[PASS] live Temuka", len(rows), "fare rows")
