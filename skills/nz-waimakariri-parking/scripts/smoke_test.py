#!/usr/bin/env python3
"""Offline checks on real map rows, then one live search."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
import source

FIXTURE = Path(__file__).resolve().parents[1] / "tests/fixtures/parking.json"


def invoke(*argv, code=0, change=None, fail=None, geojson=False):
    """Run the CLI on the saved rows. `change` edits them; `fail` is raised by every request."""
    saved = json.loads(FIXTURE.read_text())
    if change:
        change(saved)

    def fetch(url, **kw):
        assert url.startswith(cli.SERVICE + "/") and kw["allowed_hosts"] == cli.HOSTS and kw["timeout"] == 10
        if fail:
            raise fail
        return json.dumps(saved[url[len(cli.SERVICE) + 1:].split("/")[0].split("?")[0]]).encode(), "application/json", url
    out = io.StringIO()
    with patch.object(source.nzfetch, "fetch_bytes", fetch), redirect_stdout(out), redirect_stderr(out):
        result = cli.main([*argv, "--json"])
        text = cli.main(list(argv))
    assert result == text == code, (result, text, out.getvalue()[:2000])
    data, _ = json.JSONDecoder().raw_decode(out.getvalue())
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z") and "status" not in data
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    elif geojson:
        assert data["type"] == "FeatureCollection" and "results" not in data
    else:
        assert not any(k.startswith("_") for r in data["results"] for k in r)
    return data


def check_fixtures():
    data = invoke("find", "mobility", "--town", "Oxford")
    assert len(data["results"]) == 4 and data["meta"]["latest_data"] == "2023-03" and not data["meta"]["partial"]
    first = data["results"][0]
    assert first["restriction"] == "Mobility Parking" and first["time_limit"] is None and first["latitude"] == -43.297676
    assert any("3 more on the map have no town" in n for n in data["meta"]["warnings"])
    parks = {r["name"]: r for r in invoke("find", "car-park")["results"]}
    assert len(parks) == 11 and parks["Percival Street Carpark"]["spaces"] == 125
    assert parks["Percival Street Carpark"]["time_limit_minutes"] == 120 and parks["Percival Street Carpark"]["fee"] is None
    assert parks["DudleyPoolP180"]["spaces"] is None
    stops = invoke("find", "no-stopping")["results"]
    assert [r["hours"] for r in stops] == ["8:30-9:30 AM, 2:30-3:30 PM School Days"] * 2
    ev = invoke("find", "ev", "--format", "geojson", geojson=True)
    assert len(ev["features"]) == 4 and ev["features"][0]["geometry"] == {"type": "Point", "coordinates": [172.593348, -43.304904]}


def main():
    check_fixtures()
    print("[PASS] saved map rows")
    data = cli.lookup(["find", "mobility", "--town", "Rangiora"])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", data["error"]["message"])
        return 0
    assert "error" not in data and data["results"] and data["results"][0]["latitude"], data
    print("[PASS] live", len(data["results"]), "mobility parks in Rangiora")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
