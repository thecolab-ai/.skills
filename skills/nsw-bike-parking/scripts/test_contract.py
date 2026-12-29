#!/usr/bin/env python3
"""Audit the skill and exercise bike parking searches without network access."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import cli  # noqa: E402
from contract_test import audit_skill  # noqa: E402
from smoke_test import exercise_fixtures  # noqa: E402


def check_filters(run, rows):
    shed, = run(0, "--search", "Mētro")["results"]
    assert shed["suburb"] == "St Mary's" and shed["site_id"] is None
    assert run(0, "--search", "214810")["meta"]["matched"] == 3
    station, = run(0, "--search", "174", "--format", "geojson")["features"]
    assert station["properties"]["tsn"] == "214810" and station["properties"]["site_id"] == "174"
    ferry = [*rows, dict(rows[3], E="Peats Ferry Rd"), dict(rows[4], C="Ferry", E="Wharf")]
    assert run(0, "--search", "Ferry", data=ferry)["meta"]["matched"] == 2
    assert run(0, "--interchange", "“Fērry”", "--type", "locker", data=ferry)["meta"]["matched"] == 1
    assert run(0, "--interchange", "B–Line", data=[rows[0], dict(rows[1], C="B-Line")])["results"]
    run(2, "--interchange", " ’ ")
    assert run(0, catalogue=cli.CATALOGUE.replace("?", "/?"))["results"] == run(0)["results"]
    run(6, catalogue=cli.CATALOGUE.replace("?", "/?") + "&id=other")
    run(6, catalogue=cli.CATALOGUE.replace("https:", "http:"))
    run(6, download=run(0)["meta"]["source_url"] + "?changed=1")
    for bad in [dict(rows[1], H="31"), dict(rows[1], L="nan"), dict(rows[1], M="TBA"), {}]:
        mixed = [rows[0], bad, *rows[2:]]
        partial = run(0, "--type", "locker", "--format", "geojson", data=mixed)
        meta = partial["meta"]
        assert meta["skipped"] == 1 and meta["listed"] == 3 and meta["matched"] == 2
        assert "row 2" in meta["warning"] and len(partial["features"]) == 2
        run(6, "--search", "missing", data=mixed)


def main():
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        assert "186 days" in exercise_fixtures(check_filters)["meta"]["warning"]
        result["checks"].append("bike_parking_fixtures")
    print(json.dumps(result, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hāwke’s Bay 2026–27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    raise SystemExit(main())
