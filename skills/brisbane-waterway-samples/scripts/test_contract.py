#!/usr/bin/env python3
"""Offline command and source contracts."""
import json
import sys
from pathlib import Path

import smoke_test

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def check_listing():
    import cli
    import io
    from contextlib import redirect_stdout
    from unittest.mock import patch
    sample = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    empty = json.loads((Path(__file__).parents[1] / "tests/fixtures/empty.json").read_text())

    def invoke(source, options):
        output = io.StringIO()
        with patch.object(cli, "fetch_json", return_value=source), redirect_stdout(output):
            code = cli.main([] + options)
        return code, output.getvalue()

    for name, site in (("“Nūdgee–Beach”", "Nudgee"), ("11", "Oxley Creek"),
                       ("Witton Creek", "Indooroopilly"), ("Cabbage Tree", "Cabbage Tree Creek")):
        code, raw = invoke(sample, ["--site", name, "--json"])
        assert code == 0 and [r["site"] for r in json.loads(raw)["results"]] == [site, site]
    for name in ("Brisbane River", "Creek", "gate", "."):
        assert invoke(sample, ["--site", name, "--json"])[0] == 2

    box = "153.0655,-27.303,153.07,-27.30"
    code, raw = invoke(sample, ["--bbox", box, "--format", "geojson"])
    result = json.loads(raw)
    assert code == 0 and result["type"] == "FeatureCollection" and len(result["features"]) == 2
    feature = result["features"][0]
    assert feature["geometry"] == {"type": "Point", "coordinates": [153.0655, -27.303]}
    assert feature["properties"]["source_value"] == "NT" and feature["properties"]["site_no"] == 1
    assert result["meta"]["bbox"] == [153.0655, -27.303, 153.07, -27.30]
    code, raw = invoke(sample, ["--bbox", box, "--format=json"])
    assert code == 0 and json.loads(raw)["results"][0]["longitude"] == 153.0655
    code, raw = invoke(sample, ["--format=geojson", "--bbox", "NaN,2,3,4"])
    assert code == 2 and json.loads(raw)["error"]["code"] == 2

    first, *rest = sample["results"]
    # The earlier council projection did not request geolocation.
    legacy = dict(sample, results=[{k: v for k, v in r.items() if k != "geolocation"}
                                   for r in sample["results"]])
    code, raw = invoke(legacy, ["--site", "Sandgate", "--json"])
    assert code == 0 and [r["source_value"] for r in json.loads(raw)["results"]] == ["NT", "21"]
    assert invoke(legacy, ["--format", "geojson"])[0] == 6
    assert invoke(legacy, ["--bbox", box, "--json"])[0] == 6
    # Nudgee and Wynnum both contain Beach, even if one lab result is unreadable.
    beach = sample["results"][:12]
    beach[3] = dict(beach[3], value="trace")
    one_round = dict(sample, results=beach)
    code, raw = invoke(one_round, ["--rounds", "1", "--site", "Beach", "--json"])
    assert code == 2 and "Nudgee" in raw and "Wynnum" in raw
    assert invoke(one_round, ["--rounds", "1", "--site", "Nudgee Beach", "--json"])[0] == 6
    for bad in (dict(first, value="trace"), dict(first, geolocation={"lon": 1, "lat": 99}),
                dict(first, date="invalid"), dict(first, location_description=None), {}, None):
        source = dict(sample, results=[bad, *rest])
        code, raw = invoke(source, ["--json"])
        result = json.loads(raw)
        assert code == 0 and len(result["results"]) == 21 and result["meta"]["skipped_count"] == 1
        assert result["meta"]["skipped"] == [("Sandgate" if bad else "site 1") + " (2026-12-16)"]
        code, raw = invoke(source, ["--site", "Sandgate", "--json"])
        assert code == 0 and [r["source_value"] for r in json.loads(raw)["results"]] == ["21"]
    code, raw = invoke(source, ["--site", "Sandgate"])
    assert code == 0 and "Skipped 1" in raw and "lat -27.303, lon 153.0655" in raw
    assert invoke(source, ["--bbox", "1,2,3,4", "--json"])[0] == 6
    only_bad = dict(sample, results=[dict(first, value="?"), *rest[:11]])
    assert invoke(only_bad, ["--rounds", "1", "--site", "1", "--json"])[0] == 6
    assert invoke(dict(sample, error="offline"), ["--json"])[0] == 6

    # A malformed boundary date cannot prove the last round is complete.
    for stamp in ("", "2026-02-31"):
        rows = [*sample["results"][:-1], dict(sample["results"][-1], date=stamp)]
        assert invoke(dict(sample, results=rows), ["--json"])[0] == 6
    code, raw = invoke(empty, ["--json"])
    assert code == 0, raw
    data = json.loads(raw)
    assert data["results"] == [] and "No samples listed" in raw
    code, text = invoke(empty, [])
    assert code == 0 and "No samples listed" in text
    assert invoke(dict(empty, error="unavailable"), ["--json"])[0] == 6
    assert invoke(dict(empty, total_count=1), ["--json"])[0] == 6
    assert invoke(dict(sample, total_count=0), ["--json"])[0] == 6


def check_redirects():
    import cli
    from unittest.mock import patch
    from unittest import TestCase

    url = cli.URL + "/records?order_by=date+desc%2Csite_no&limit=23"
    body = (Path(__file__).parents[1] / "tests/fixtures/empty.json").read_bytes()
    with patch.object(cli.nzfetch, "fetch_bytes") as get:
        get.return_value = body, "application/json", url.replace("?", "/?").replace("+", "%20")
        assert cli.fetch_json(url) == json.loads(body)
        get.return_value = body, "application/json", url.partition("?")[0]
        with TestCase().assertRaisesRegex(ValueError, "Redirect"):
            cli.fetch_json(url)


if __name__ == "__main__":
    check_redirects()
    check_listing()
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        assert "Stale" in smoke_test.fixtures()["meta"]["warning"]
        result["checks"].append("sample_fixtures")
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
