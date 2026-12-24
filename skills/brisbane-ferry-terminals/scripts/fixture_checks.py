"""Reduced council records with a synthetic service notice."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli


def check_fixtures():
    page = (Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "services.html").read_text()

    def run(*args, expected=0):
        out = io.StringIO()
        with redirect_stdout(out):
            rc = cli.main(["search", *args] + ([] if any(a.startswith("--format") for a in args) else ["--json"]))
        payload = json.loads(out.getvalue())
        assert rc == expected and payload["meta"]["retrieved_at"].endswith("Z"), payload
        if expected:
            assert payload["error"]["code"] == rc and payload["results"] == []
        return payload

    fixture = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "council.json"
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(
            cli.nzfetch, "fetch_json") as fetch, patch.object(cli.nzfetch, "fetch_text", return_value=page) as notes:
        clock.now.return_value = datetime(2026, 12, 23, tzinfo=cli.AEST)
        fetch.side_effect = json.loads(fixture.read_text()) * 4
        data = run("307147", "--format=json")
        row, = data["results"]
        assert row["inspected"] == "2024-04-17" and row["access_notes"] == "Partially Accessible"
        assert data["meta"]["latest_data"] == "2026-07-08" and data["meta"]["source_rows"] == 4
        assert row["toilet"] == "No" and "CityCat" in row["accessible_toilet"]
        data = run("dockSIDE", "--format", "json")
        assert "restriction" in data["meta"]["translink"]["cross_river"]
        assert data["results"][0]["inspected"] == "2021-05-25"
        geo = run("--bbox", "153.022,-27.473,153.023,-27.472", "--format", "geojson")
        feature, = geo["features"]
        assert feature["geometry"]["coordinates"] == [153.02254206833584, -27.472785471954218]
        assert feature["properties"]["lift_access"] == "Yes"
        run("missing", expected=2)
        run("--bbox", "0,nan,1,2", expected=2)
        print("[PASS] inspection and snapshot dates, terminal versus vessel, stop IDs and map box")
        for field, value in (("access_notes", ""), ("geo_point_2d", None), ("last_inspection_date", "2099-01-01"),
                             ("url_terminal_query", "bad"), ("boarding_gates", 0)):
            meta, records = json.loads(fixture.read_text())
            records["results"][0][field] = value
            fetch.side_effect = [meta, records]
            run("dockside", expected=6)
        fetch.side_effect = [meta, {"total_count": 5, "results": records["results"][:-1]}]
        run("dockside", expected=6)
        fetch.side_effect = json.loads(fixture.read_text()) * 4
        for bad in ("", page[:-9], page.replace("Cross River Ferry", "Other")):
            notes.return_value = bad
            run("dockside", expected=6)
        clock.now.return_value = datetime(2027, 7, 19, tzinfo=cli.AEST)
        notes.return_value = page
        stale = run("dockside")
        clock.now.return_value = datetime(2026, 12, 23, tzinfo=cli.AEST)
        for exc, code in ((cli.nzfetch.RateLimited("429", retry_after="120"), 4),
                          (cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
            fetch.side_effect = exc
            run("dockside", expected=code)
            fetch.side_effect = json.loads(fixture.read_text())
            notes.side_effect = exc
            run("dockside", expected=code)
    print("[PASS] dated records, malformed fields, partial data, unavailable services, bad arguments")
    return stale
