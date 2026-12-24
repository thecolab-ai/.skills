"""Brisbane City Council sign extracts including duplicate asset IDs."""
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
    rows = json.loads((FIXTURES / "signs.json").read_text())
    args = ("search", "--suburb", "Wynnum")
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
        fetch.side_effect = [info, rows] * 5
        single = run(*args)
        meta = single["meta"]
        assert meta["source_url"] == cli.EXPORT and meta["latest_data"] == "2026-12-20"
        assert meta["source_records"] == 5 and meta["distinct_signs"] == 4 and meta["matched"] == 1
        assert single["results"][0]["row_ids"] == ["6597", "8604"]
        assert single["results"][0]["days_and_times"] is None
        small = run("search", "--street", "charlotte", "--limit", "1")
        assert small["meta"]["matched"] == 2 and not small["meta"]["complete"]
        assert small["results"][0]["days_and_times"].startswith("MON-FRI:7:00AM")
        g = run("search", "--bbox", "153,-28,153.1,-27", "--street", "tank", "--format", "geojson")
        assert len(g["features"]) == 1 and g["type"] == "FeatureCollection"
        f = g["features"][0]
        assert f["geometry"]["coordinates"] == [153.02013539156965, -27.468228099188774]
        assert f["properties"]["days_and_times"] == ":5:30am-4pm"
        assert f["properties"]["additional_text"] == "PARALLEL,BLUE PERMITS HOLDER ONLY"
        print("[PASS] fixture duplicate signs, raw time restrictions, totals, GeoJSON")
        run("search", "--suburb", "Missing", expected=2)
        run(*args, "--street", "Tank", expected=2)
        fetch.side_effect = AssertionError("invalid input should not use the network")
        for extra in ((), ("--street", " "), ("--street", "A", "--limit", "0"), ("--bbox", "1,2,nan,4")):
            run("search", *extra, expected=2)
        for bad in ([], rows[:-1], rows + [rows[0]], [rows[0]] * 5, {"next": "page2", "results": rows},
                    [dict(rows[0], signdirection="Left"), *rows[1:]], [dict(rows[0], longitude=0), *rows[1:]],
                    [{k: v for k, v in rows[0].items() if k != "parkingrestrictiondescription"}, *rows[1:]]):
            fetch.side_effect = [info, bad]
            run(*args, expected=6)
        for stamp in (datetime(2026, 1, 1), datetime(2027, 1, 21)):
            clock.now.return_value = stamp
            fetch.side_effect = [info, rows]
            if stamp.year == 2027:
                stale = run(*args)
            else:
                run(*args, expected=6)
        for exc, code in ((cli.nzfetch.RateLimited("429", retry_after="120"), 4),
                          (cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
            fetch.side_effect = exc
            failure = run(*args, expected=code)
            if isinstance(exc, cli.nzfetch.RateLimited):
                assert failure["error"]["retry_after"] == "120"
    print("[PASS] fixture missing, conflicting, stale, malformed, partial, blocked and rate-limited data")
    return stale
