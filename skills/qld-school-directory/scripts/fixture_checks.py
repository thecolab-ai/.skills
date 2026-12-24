"""Trimmed Department of Education directory extracts."""
import io
import json
from contextlib import redirect_stdout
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
    state, other = (json.loads((FIXTURES / f"{name}.json").read_text()) for name in ("state", "nonstate"))
    home = "<p>In Queensland there are 3 state schools and 1 independent and catholic schools.</p>"
    args = ("search", "--locality", "allora")
    with patch.object(cli.nzfetch, "fetch_text", return_value=home) as page, \
            patch.object(cli.nzfetch, "fetch_json") as fetch:
        fetch.side_effect = [state, other, state, other, state, other]
        data = run(*args)
        assert data["meta"]["source_schools"] == 4 and data["meta"]["matched"] == 2
        assert "latest_data" not in data["meta"] and "unknown" in data["meta"]["caveat"]
        a, b = data["results"]
        assert a["code"] == "0003" and a["year_levels"] == "Prep Year to Year 10"
        assert b["sector"] == "non-state" and b["profile"].endswith("/5183")
        short = run("search", "--postcode", "4101", "--limit", "1")
        assert short["meta"]["matched"] == 2 and not short["meta"]["complete"]
        g = run("search", "--bbox", "153,-27.5,153.1,-27.4", "--code", "2003", "--format", "geojson")
        assert g["features"][0]["geometry"]["coordinates"] == [153.018099, -27.481774]
        assert len(g["features"]) == 1
        for flag, sector, rows in (("--format=json", "state", state), ("--format=geojson", "non-state", other)):
            out = io.StringIO()
            fetch.side_effect = [rows]
            with redirect_stdout(out):
                assert cli.main([*args, "--sector", sector, flag]) == 0
            assert json.loads(out.getvalue())["meta"]["matched"] == 1
        print("[PASS] fixture totals, exclusions, sector, codes, year ranges, limit and GeoJSON")
        for extra in (("--sector", "unknown"), ("--name", " "), ("--postcode", "12"), ("--limit", "0")):
            run(*args, *extra, expected=2)
        for query in ("Maroon Outdoor", "Missing"):
            fetch.side_effect = [state, other]
            run("search", "--name", query, expected=2)
        # Both sources agree that there are none, for the directory or for one sector.
        none = "<html>" + home.replace("3 state", "0 state").replace("1 independent", "0 independent") + "</html>"
        page.return_value = none
        fetch.side_effect = [dict(state, features=[]), dict(other, features=[])] * 2
        assert "unknown" in run(*args)["meta"]["caveat"].split("lists no schools")[1]
        assert run(*args, "--format", "geojson")["features"] == []
        page.return_value = none.replace("0 independent", "1 independent")
        fetch.side_effect = [dict(state, features=[])]
        assert run(*args, "--sector", "state")["results"] == []
        fetch.side_effect = [dict(state, features=[]), other]
        run("search", "--name", "Missing", expected=2)
        page.return_value = none
        fetch.side_effect = [dict(state, features=[], error="Service unavailable")]
        run(*args, expected=6)
        for bad in (none.replace("0 state", "3 state"), none.replace("<p>", "<!--").replace("</p>", "-->"),
                    none.replace("</html>", "<p>Schools could not be loaded</p></html>")):
            page.return_value = bad
            fetch.side_effect = [dict(state, features=[]), dict(other, features=[])]
            run(*args, expected=6)
        page.return_value = home
        first, *rest = state["features"]
        no_year = {k: v for k, v in first["properties"].items() if k != "YearRange"}
        for bad in (dict(state, next="page2"), dict(state, features=[]), dict(state, features=rest),
                    dict(state, features=[rest[0], *rest]), dict(state, features=[dict(first, properties=no_year), *rest]),
                    dict(state, features=[dict(first, geometry=None), *rest]), other):
            fetch.side_effect = [bad, other]
            run(*args, expected=6)
        fetch.side_effect = [state, cli.nzfetch.FetchError("unavailable")]
        run(*args, expected=5)
        for exc, code in ((cli.nzfetch.RateLimited("429", retry_after="120"), 4),
                          (cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
            fetch.side_effect = exc
            failure = run(*args, expected=code)
            if isinstance(exc, cli.nzfetch.RateLimited):
                assert failure["error"]["retry_after"] == "120"
        page.return_value = "Unavailable"
        run(*args, expected=6)
    print("[PASS] fixture malformed, partial, missing, changed, blocked and rate-limited data")
