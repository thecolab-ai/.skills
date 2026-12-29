#!/usr/bin/env python3
"""Offline CLI and chart failure tests."""
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import sample, offline, fixture


def check_errors():
    legacy = sample()
    del legacy["chart"]["message"]
    assert offline(legacy)["results"] == offline(sample())["results"]
    s = sample()
    rows = s["chart"]["data"]
    rows.append(dict(rows[0], _id="sample-3", healthParameters={"avg": 0.6}))
    unique = offline(s, "East")
    assert len(unique["results"]) == 1, unique
    assert not unique["results"][0]["ambiguous_name"]
    repeated = offline(s, "West")["results"]
    assert [r["average"] for r in repeated] == [0.5, 0.6]
    assert len({r["record_id"] for r in repeated}) == 2
    assert all(r["ambiguous_name"] for r in repeated)
    rows.append(rows[0])
    partial = offline(s)
    assert [r["record_id"] for r in partial["results"]] == ["sample-2", "sample-3"]
    assert partial["meta"]["skipped_count"] == 2 and partial["results"][1]["ambiguous_name"]
    argv = ["VIC", "2024", "fluoride", "Example", "--json"]
    for i, bad in enumerate(["ABC", "not-a-year", "unknown", " "]):
        args = argv.copy()
        args[i] = bad
        assert cli.run(args)["error"]["code"] == 2
    assert offline(sample(), "unknown")["error"]["code"] == 2
    for change in ({"data": [], "total": 1}, {"next": "?page=2"}, {"total": 3},
                   {"message": "Service unavailable"}, {"error": "Service unavailable"}, {"success": False}):
        s = sample()
        s["chart"].update(change)
        assert offline(s)["error"]["code"] == 6
    for change in ({"year": 2023}, {"community": {"name": "X", "state": {"code": "WA"}}}):
        s = sample()
        s["chart"]["data"][1].update(change)
        assert offline(s, "West")["error"]["code"] == 6
        s["chart"]["data"][1]["healthParameters"] = None
        assert offline(s, "West")["error"]["code"] == 6
    for key, bad in (("spls_frq", []), ("spls", -1), ("avg_operating", "N/A")):
        s = sample()
        s["chart"]["data"][0]["healthParameters"][key] = bad
        data = offline(s, "West")
        row, = data["results"]
        assert row["average"] == 0.5 and row["maximum"] == 0.75
        assert row["sample_count"] is row["sampling_frequency"] is row["operating_average"] is None
        assert data["meta"]["partial"] and data["meta"]["skipped"][0]["fields"] == [key]
    for change in ({"healthParameters": {"new_column": 1}}, {"healthParameters": {"avg": "N/A"}},
                   {"community": None}):
        s = sample()
        s["chart"]["data"][1].update(change)
        data = offline(s, "West")
        assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
        assert data["meta"]["skipped"][0]["record_id"] == "sample-2"
        assert data["results"][0]["community"] == "Example West"
        assert offline(s, "East")["error"]["code"] == 6
    s = sample()
    del s["catalogue"]["data"]["health"][0]["units"]
    assert offline(s)["error"]["code"] == 6
    unavailable = cli.nzfetch.FetchError("HTTP 503")
    unavailable.retry_after = "90"
    with patch.object(cli, "fetch_json", side_effect=unavailable):
        failure = cli.run(argv)["error"]
        assert failure["code"] == 5 and failure.get("retry_after") == "90"
    for exc, code in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="120"), 4),
                      (cli.nzfetch.Blocked("HTTP 403"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
        with patch.object(cli, "fetch_json", side_effect=exc):
            data = cli.run(argv)
            assert data["results"] == [] and data["error"]["code"] == code
            assert data["meta"]["retrieved_at"].endswith("Z")
            if isinstance(exc, cli.nzfetch.RateLimited):
                assert data["error"]["retry_after"] == "120"


def check_chart_details():
    from contextlib import redirect_stdout
    from io import StringIO

    for name in ("Sodium", "Iron"):
        s = sample()
        s["catalogue"]["data"]["aesthetic"] = [None, {"name": name, "units": "mg/L", "type": "aesthetic"}]
        west, east = s["chart"]["data"]
        west["community"]["name"] = "St Māry’s"
        west["aestheticParameters"] = {"avg_operating": 0.77, "spls": 0, "spls_frq": "Monthly"}
        east["aestheticParameters"] = {"avg": 0.5, "spls": -1}
        s["chart"]["data"].append(None)
        args = ["VIC", "2024", name, "St-Marys"]
        with patch.object(cli, "fetch_json", side_effect=[s["catalogue"], s["chart"]]):
            result = cli.run(args)
        row, = result["results"]
        assert row["parameter"] == name and row["unit"] == "mg/L"
        assert row["average"] is None and row["operating_average"] == 0.77
        assert row["sample_count"] == 0 and row["sampling_frequency"] == "Monthly"
        assert result["meta"]["skipped_count"] == 2 and result["meta"]["chart_rows"] == 3
        assert result["meta"]["skipped"][0]["community"] == "Example East"
        with (patch.object(cli, "fetch_json", side_effect=[s["catalogue"], s["chart"]]),
              redirect_stdout(StringIO()) as out):
            assert cli.main(args) == 0
        assert "Skipped 2" in out.getvalue() and "Monthly" in out.getvalue()
    s = sample()
    s["chart"]["data"] = [None]
    assert offline(s)["error"]["code"] == 6


def check_empty_listing():
    from contextlib import redirect_stdout
    from io import StringIO

    source = sample()
    empty = json.loads((Path(__file__).parents[1] / "tests/fixtures/empty.json").read_text())
    replies = [source["catalogue"], empty]
    args = ['VIC', '2024', 'fluoride', 'Example']
    url = cli.API + "/adwr/scatter-chart?year=2024&state=VIC&locationType=All&parameter=Fluoride"
    base, query = url.split("?")
    equivalent = base + "/?" + "&".join(reversed(query.split("&"))).replace("+", "%20")
    first = (json.dumps(source["catalogue"]).encode(), "application/json", cli.API + "/parameters")
    for final in [equivalent, base, url + "&page=2", url.replace(base, base + "/other")]:
        reply = (json.dumps(empty).encode(), "application/json", final)
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[first, reply]):
            assert cli.run(args).get("error", {}).get("code", 0) == (0 if final == equivalent else 6)
    for flags in (["--json"], []):
        with (patch.object(cli, "fetch_json", side_effect=replies),
              redirect_stdout(StringIO()) as out):
            assert cli.main(args + flags) == 0, out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == [] and "error" not in data
            assert data["meta"].get("latest_data") is None and data["meta"]["requested_year"] == 2024
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]
            assert "listed" in str(data["meta"]).lower()
        else:
            assert "listed" in out.getvalue().lower()
    for bad in [dict(empty, total=1), dict(empty, message="Maintenance"), dict(empty, error="Offline"),
                {"success": True, "data": []}]:
        replies = [source["catalogue"], bad]
        with (patch.object(cli, "fetch_json", side_effect=replies),
              redirect_stdout(StringIO())):
            assert cli.main(args + ["--json"]) == 6


if __name__ == "__main__":
    check_chart_details()
    check_empty_listing()
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain("  ’ ") == ""
    result = audit_skill(Path(__file__).resolve().parents[1])
    fixture()
    check_errors()
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
