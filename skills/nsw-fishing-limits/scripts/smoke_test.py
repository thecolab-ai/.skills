#!/usr/bin/env python3
"""Check trimmed NSW tables and two live species queries."""
from datetime import date
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"
TODAY = date(2026, 12, 23)
TRIMMED = {k: [(title, headers, 1) for title, headers, _ in tables] for k, tables in cli.TABLES.items()}


def check_fixture():
    with patch.object(cli, "TABLES", TRIMMED):
        _, salt, _, _ = cli.parse((SAMPLES / "salt.html").read_text(), "salt", TODAY)
        tuna = salt[0]["rows"]
        assert len(tuna) == 5 and tuna[3]["shared_from_row"]["Bag limit"] == 1
        assert tuna[0]["Bag limit"] == "2 in total *\n5 in total*" and tuna[4]["Bag limit"] == "1"
        _, fresh, notes, dams = cli.parse((SAMPLES / "fresh.html").read_text(), "fresh", TODAY)
        assert fresh[0]["rows"][1]["Species"] == "Estuary Perch"
        assert fresh[0]["rows"][1]["Daily limit"] == fresh[0]["rows"][0]["Daily limit"]
        assert len(dams) == 2 and "Catfish" in notes[-1]


def main():
    check_fixture()
    print("[PASS] fixture: shared limits, exceptions, dams")
    try:
        for water, species in (("salt", "flathead"), ("fresh", "silver perch")):
            data = cli.lookup(water, species)
            assert data["results"] and data["meta"]["notes"]
            if water == "fresh":
                assert len(data["meta"]["listed_dams"]) == 2
            print(f"[PASS] live {water}: {data['meta']['total_groups']} groups, {data['meta']['latest_data']}")
    except cli.nzfetch.FetchError as exc:
        print(f"[SKIP] network error: {exc}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
