#!/usr/bin/env python3
"""Audit the skill and exercise rest area searches without network access."""
import json
import io
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402
from smoke_test import exercise_fixtures, rows, run  # noqa: E402
import smoke_test
import cli


def check_directory():
    extra = {"lga", "region", "responsible_authority"}
    legacy = [{k: v for k, v in row.items() if k not in extra} for row in rows]
    original = run(0, "--name", "Binda", data=legacy)
    assert original["results"][0]["site_status"] == "Closed"
    assert all(original["results"][0][key] is None for key in extra)
    assert "lga" in original["meta"]["warning"]
    run(6, "--lga", "Greater Hume", data=legacy)
    run(6, data=[{k: v for k, v in rows[0].items() if k != "road_name"}])
    sample = [dict(rows[0], road_name="HUME HWY-NORTH"), *rows[1:]]
    for query in ("Hume Highway", "Hūme–Hwy"):
        data = run(0, "--road", query, "--lga", "‘Greater Hūme’", data=sample)
        assert data["meta"]["matched"] == 3 and not data["meta"]["partial"]
        row = next(r for r in data["results"] if r["rest_area_number"] == "4542")
        assert row["road_name"] == "HUME HWY-NORTH"
        assert (row["lga"], row["region"], row["responsible_authority"]) == ("GREATER HUME SHIRE", "South", "Private")
    run(2, "--lga", " ’ ")
    assert run(0, "--lga", "narrabri")["meta"]["matched"] == 1
    for changes in (dict(longitude="nan"), dict(last_updated="2026116"), dict(disabled_toilet="?"),
                    dict(toilets="-2"), dict(vehicle_type="new"), dict(road_name="NEW\ufffdLL HIGHWAY")):
        mixed = [rows[0], dict(rows[1], **changes), *rows[2:]]
        result = run(0, data=mixed)
        meta = result["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["listed"] == meta["returned"] == 4
        skip, = meta["skipped"]
        assert (skip["position"], skip["rest_area_number"], skip["rest_area_name"]) == (2, "1178", "Woolabrar Rest Area")
        miss = run(6, "--name", "Woolabrar", data=mixed)
        assert miss["meta"]["skipped"] == [skip]
    with redirect_stdout(io.StringIO()) as output:
        cli.display(result)
    assert "Row 2 | 1178 Woolabrar" in output.getvalue() and "responsible authority Private" in output.getvalue()
    assert "file modified 2026-12-07" in output.getvalue()
    with patch.object(cli, "lookup", return_value=miss), redirect_stderr(io.StringIO()) as err:
        assert cli.main(["--name", "Woolabrar"]) == 6
    assert "Skipped 1" in err.getvalue() and "1178 Woolabrar" in err.getvalue()
    repeated = run(0, "--format", "geojson", data=rows + rows[:1])
    assert len(repeated["features"]) == 4
    assert [r["position"] for r in repeated["meta"]["skipped"]] == [1, 6]
    assert all(f["properties"]["rest_area_number"] != "4542" for f in repeated["features"])


def check_smoke_labels():
    sample = run(0, "--facility", "toilets")
    with patch.object(smoke_test, "exercise_fixtures"), patch.object(cli, "lookup", return_value=sample), \
            redirect_stdout(io.StringIO()) as output:
        smoke_test.main()
    assert [line.split()[1] for line in output.getvalue().splitlines()] == ["fixture", "live"]


def main():
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        check_directory()
        check_smoke_labels()
        assert "over 93" in exercise_fixtures()["meta"]["warning"]
        result["checks"].append("rest_area_fixtures")
    print(json.dumps(result, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("Türkiye") == "turkiye" and not cli.plain(" ’ ")
    raise SystemExit(main())
