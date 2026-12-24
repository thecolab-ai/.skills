"""Brisbane City Council bookings with adjacent slots and unknown categories."""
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
    rows = json.loads((FIXTURES / "bookings.json").read_text())
    args = ("search", "--vehicle", "montica")
    for flags in (("--format", "json"), ("--format=json",), ("--format", "geojson"), ("--format=geojson",)):
        for terms, expected in ((args, 0), (("search", "--limit", "oops"), 2)):
            out = io.StringIO()
            with patch.object(cli, "datetime", wraps=datetime) as clock, \
                    patch.object(cli.nzfetch, "fetch_json", side_effect=[info, rows]), redirect_stdout(out):
                clock.now.return_value = datetime(2026, 12, 23, 6, tzinfo=cli.AEST)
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
        clock.now.return_value = datetime(2026, 12, 23, 6, tzinfo=cli.AEST)
        fetch.side_effect = [info, rows] * 8
        data = run("search", "--date", "today", "--suburb", "calamvale", "--category", "coffee")
        meta = data["meta"]
        assert meta["source_url"] == cli.EXPORT and meta["latest_data"] == "2026-12-22"
        assert meta["source_records"] == 6 and meta["matched"] == 2
        first, second = data["results"]
        assert first["start"] == "07:00" and first["finish"] == second["start"] == "10:00"
        small = run("search", "--date", "2026-12-23", "--limit", "1")
        assert small["meta"]["matched"] == 5 and not small["meta"]["complete"]
        assert run("search", "--vehicle", "tiny")["results"][0]["category"] is None
        g = run("search", "--date", "tomorrow", "--bbox", "153,-28,153.2,-27", "--format", "geojson")
        assert len(g["features"]) == 1 and g["type"] == "FeatureCollection"
        feature = g["features"][0]
        assert feature["geometry"]["coordinates"] == [153.175566, -27.441322]
        assert feature["properties"]["booking_date"] == "2026-12-24"
        clock.now.return_value = datetime(2026, 12, 24, 0, 1, tzinfo=cli.AEST)
        assert run("search")["meta"]["matched"] == 1
        print("[PASS] fixture adjacent bookings, dates, missing category, limit and GeoJSON")
        for flag in ("--suburb", "--vehicle", "--category"):
            run("search", flag, "Missing", expected=2)
        fetch.side_effect = AssertionError("invalid input should not use the network")
        for extra in (("--date", "2026-12-23"), ("--date", "yesterday"), ("--vehicle", " "),
                      ("--limit", "0"), ("--bbox", "1,2,nan,4")):
            run("search", *extra, expected=2)
        for bad in ([], rows[:-1], rows + [rows[0]], [rows[0]] * 6, {"next": "page2", "results": rows},
                    [dict(rows[0], category="Thai"), *rows[1:]], [dict(rows[0], start="15:00"), *rows[1:]],
                    [dict(rows[0], longitude=0), *rows[1:]], [dict(rows[0], booking_date="2026-12-20"), *rows[1:]],
                    [{k: v for k, v in rows[0].items() if k != "finish"}, *rows[1:]]):
            fetch.side_effect = [info, bad]
            run(*args, expected=6)
        fetch.side_effect = [info, rows]
        clock.now.return_value = datetime(2026, 12, 24, 23, tzinfo=cli.AEST)
        stale = run("search")
        for stamp in (datetime(2026, 1, 1), datetime(2027, 1, 21)):
            clock.now.return_value = stamp
            fetch.side_effect = [info, rows]
            run(*args, expected=6)
        for exc, code in ((cli.nzfetch.RateLimited("429", retry_after="120"), 4),
                          (cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
            fetch.side_effect = exc
            failure = run(*args, expected=code)
            if isinstance(exc, cli.nzfetch.RateLimited):
                assert failure["error"]["retry_after"] == "120"
    print("[PASS] fixture missing, conflicting, stale, malformed, partial, blocked and rate-limited data")
    return stale
