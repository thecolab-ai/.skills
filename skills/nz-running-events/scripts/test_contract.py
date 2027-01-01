#!/usr/bin/env python3
"""Offline repository and NZ Running contracts."""
import json
import sys
from pathlib import Path

from smoke_test import fixtures

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def check_empty():
    from unittest.mock import patch
    import cli
    from smoke_test import page, run

    rows = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())
    from contextlib import redirect_stdout
    from io import StringIO

    empty = page([], 0)
    with patch.object(cli, "fetch_text", return_value=empty):
        code, result = run("--name", "beach")
        assert code == 0 and result["results"] == [] and "No events listed" in result["meta"]["warning"]
        with redirect_stdout(StringIO()) as out:
            assert cli.main(["--name", "beach"]) == 0 and "No events listed" in out.getvalue()
    for bad in (page([], False), page(rows, 0), "<!--" + empty + "-->",
                empty.replace("</html>", "<a rel='next'>More</a></html>"),
                empty.replace("</html>", "Unable to load events</html>"),
                empty.replace('"numberOfItems"', '"itemListElement": [{}], "numberOfItems"')):
        with patch.object(cli, "fetch_text", return_value=bad):
            assert run("--name", "beach")[0] == 6
    for source, final in [(page(rows), cli.URL + "/archive")]:
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(source.encode(), "text/html", final)):
            assert run("--name", "beach")[0] == 6


def check_listings():
    from unittest.mock import patch
    from datetime import date
    import cli
    from smoke_test import page, run

    trail, beach = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())
    beach.update(name="King & Queen’s Race – Bay", venueName="Bay Reserve", surface="mixed")
    with patch.object(cli, "fetch_text") as fetch, patch.object(cli, "datetime") as dt:
        dt.now.return_value.date.return_value = date(2027, 2, 14)
        fetch.return_value = page([trail, beach])
        code, data = run("--name", "King and Queens Race-Bay")
        assert code == 0
        row, = data["results"]
        assert row["listing_status"] == "cancelled" and row["venue"] == "Bay Reserve" and row["surface"] == "mixed"
        assert run("--city", "Taupo")[1]["results"][0]["venue"] is None
        fetch.return_value = page([trail, dict(beach, venueName=" ", surface={"changed": True})])
        code, data = run("--name", "Queen")
        assert code == 0 and data["results"][0]["listing_status"] == "cancelled"
        assert data["results"][0]["venue"] is None and data["results"][0]["surface"] is None
        assert "surface" in data["meta"]["warning"]
        fetch.return_value = page([trail, beach]).replace("<html>", "<html><h1>Under maintenance</h1>")
        assert run("--name", "Queen")[0] == 6
        trail["currentEdition"]["status"] = "unknown"
        fetch.return_value = page([trail, beach])
        code, data = run("--name", "Queen")
        assert code == 0 and data["results"] == [row]
        meta = data["meta"]
        assert meta["listed"] == 2 and meta["skipped_count"] == 1 and meta["skipped"] == ["Example Trail"]
        assert run("--name", "Trail")[0] == 6
        fetch.return_value = page([None, beach])
        assert run("--name", "Queen")[1]["meta"]["skipped"] == ["event #1"]


def check_name_limits():
    from unittest.mock import patch
    from datetime import date
    import cli
    from smoke_test import page, run

    trail, beach = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())
    with patch.object(cli, "fetch_text") as fetch, patch.object(cli, "datetime") as dt:
        dt.now.return_value.date.return_value = date(2027, 2, 14)
        fetch.return_value = page([dict(trail, name="South Island Half"), dict(beach, name="Full & Half")])
        assert [r["name"] for r in run("--name", "& Half")[1]["results"]] == ["Full & Half"]
        assert run("--name", "Island Half")[0] == 0
        series = [dict(trail, name=f"Run & Walk {i}", slug=f"event-{i}") for i in range(10)]
        fetch.return_value = page(series + [dict(beach, name="Run and Walk")], 11)
        code, data = run("--name", "Run and Walk")
        assert code == 0 and [r["name"] for r in data["results"]] == ["Run and Walk"]
        assert "11" in data["meta"]["warning"]
        assert run("--name", "Run")[0] == 2


if __name__ == "__main__":
    check_name_limits()
    check_listings()
    check_empty()
    import cli
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("Türkiye") == "turkiye" and not cli.plain(" ’ ")
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
