#!/usr/bin/env python3
"""Check seasonal notes, grouped days and a live direction."""
from argparse import Namespace
from datetime import date
from pathlib import Path

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/schedule.html").read_text()


def check_fixture():
    rows, _ = cli.parse(SAMPLE, date(2024, 2, 1))
    assert rows[-1]["times"] == ["10:17 AM", "5:17 PM"]
    assert rows[-1]["season_warning"] == "Past season"
    assert rows[-1]["days"] == ["Tuesday", "Wednesday", "Thursday"]
    assert any(r["period"] == "FROM 2 December" for r in rows)


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture times and grouped days")
    try:
        data = cli.lookup(Namespace(origin="Christchurch", destination="Blenheim", day=None))
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] network error", exc)
    else:
        assert all(r["times"] and r["origin"] == "Christchurch" for r in data["results"])
        assert data["meta"]["total"] > len(data["results"]) > 0
        print("[PASS] live Christchurch to Blenheim", len(data["results"]), "of", data["meta"]["total"], "rows")
