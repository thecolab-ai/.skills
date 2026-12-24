"""Brisbane City Council station directory extracts including closure and lift notices."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"


def run(*args, expected=0):
    out = io.StringIO()
    with redirect_stdout(out):
        rc = cli.main([*args, "--json"])
    payload = json.loads(out.getvalue())
    assert rc == expected and payload["meta"]["retrieved_at"].endswith("Z"), payload
    if expected:
        assert payload["error"]["code"] == rc and payload["results"] == []
    return payload


def check_fixtures():
    info = json.loads((FIXTURES / "metadata.json").read_text())
    rows = json.loads((FIXTURES / "stations.json").read_text())
    args = ("search", "--station", "central")
    for flags in (("--format", "json"), ("--format=json",), ("--format", "geojson"), ("--format=geojson",)):
        for terms, expected in ((args, 0), (("search", "--limit", "oops"), 2)):
            out = io.StringIO()
            with patch.object(cli, "datetime", wraps=datetime) as clock, \
                    patch.object(cli.nzfetch, "fetch_json", side_effect=[info, rows]), redirect_stdout(out):
                clock.now.return_value = datetime(2026, 12, 24, tzinfo=cli.AEST)
                rc = cli.main([*terms, *flags])
            payload = json.loads(out.getvalue())
            assert rc == expected and payload["meta"]["source_url"]
            if expected:
                assert payload["error"]["code"] == rc
            elif "geojson" in flags[-1]:
                assert len(payload["features"]) == 1
            else:
                assert len(payload["results"]) == 1
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli.nzfetch, "fetch_json") as fetch:
        clock.now.return_value = datetime(2026, 12, 24, tzinfo=cli.AEST)
        fetch.side_effect = [info, rows] * 8
        data = run(*args, "--facility", "lift")
        meta = data["meta"]
        assert meta["source_url"] == cli.EXPORT and meta["latest_data"] == "2026-12-21"
        assert meta["source_records"] == 4 and meta["matched"] == 1
        central = data["results"][0]
        assert "platforms 5 and 6" in central["notice"] and central["car_bays"] == "0"
        small = run("search", "--line", "gold coast", "--limit", "1")
        assert small["meta"]["matched"] == 4 and not small["meta"]["complete"]
        moo, ten = run("search", "--postcode", "4105")["results"]
        assert "closed" in moo["notice"] and "2nd March" in moo["additional_hours"]
        assert ten["facilities"] is None and "Event Days" in ten["customer_service_hours"]
        g = run("search", "--bbox", "153.3,-28,153.4,-27", "--format", "geojson")
        assert len(g["features"]) == 1 and g["type"] == "FeatureCollection"
        feature = g["features"][0]
        assert feature["geometry"]["coordinates"] == [153.331, -27.8802]
        assert feature["properties"]["car_bays"] is None
        print("[PASS] fixture closures, boarding notices, unknown facilities, totals and GeoJSON")
        for flag in ("--station", "--line", "--facility", "--postcode"):
            run("search", flag, "Missing", expected=2)
        fetch.side_effect = AssertionError("invalid input should not use the network")
        for extra in ((), ("--station", " "), ("--station", "A", "--limit", "0"), ("--bbox", "1,2,nan,4")):
            run("search", *extra, expected=2)
        fetch.side_effect = [info, [dict(rows[0], stdet=" ", facility=[]), *rows[1:]]]
        blank = run(*args)["results"][0]
        assert blank["notice"] is None and blank["facilities"] is None
        for bad in (dict(rows[1], location={}), dict(rows[1], facility="Lift")):
            fetch.side_effect = [info, [rows[0], bad, *rows[2:]]]
            partial = run(*args)
            assert partial["results"] == [central] and partial["meta"]["skipped_rows"] == [2]
            assert partial["meta"]["partial"] and not partial["meta"]["complete"]
            assert "Skipped 1" in partial["meta"]["warning"]
        for bad in ([], rows[:-1], rows + [rows[0]], [rows[0]] * 4, {"next": "page2", "results": rows},
                    [dict(row, location={}) for row in rows]):
            fetch.side_effect = [info, bad]
            run(*args, expected=6)
        clock.now.return_value = datetime(2026, 1, 1)
        fetch.side_effect = [info]
        run(*args, expected=6)
        clock.now.return_value = datetime(2027, 1, 2)
        fetch.side_effect = [info, rows]
        late = run(*args)
        assert late["results"][0] == central and "2026-12-28" in late["meta"]["warning"]
        info["metas"]["custom"]["update-due-custom"] = "2027-01-05"
        fetch.side_effect = [info, rows]
        assert run(*args)["results"][0] == central
        for exc, code in ((cli.nzfetch.RateLimited("429", retry_after="120"), 4),
                          (cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
            fetch.side_effect = exc
            failure = run(*args, expected=code)
            if isinstance(exc, cli.nzfetch.RateLimited):
                assert failure["error"]["retry_after"] == "120"
    print("[PASS] fixture missing, conflicting, stale, malformed, partial, blocked and rate-limited data")
