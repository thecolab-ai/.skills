#!/usr/bin/env python3
"""Check published map structure and synthetic DPIRD table differences offline."""
import copy
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
MAP = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
CATALOGUE = {"success": True, "result": {
    "name": "abrolhos-islands-public-moorings", "license_id": "cc-by", "state": "active",
    "last_updated_on": "2002-01-01", "resources": [{"url": cli.LAYER}]
}}
PAGE = ('<meta name="article:modified_time" content="2001-01-01T00:00:00Z">'
        'The 3 public moorings managed by DPIRD')
for code, depth in [(10, 14), (14, 11), (47, 21), (50, 7)]:
    PAGE += f"""<table><tr><td>Location</td><td>Mooring number</td>
      <td>Latitude</td><td>Longitude</td><td>Depth (metres)</td></tr>
      <tr><td>Test {code}</td><td>AI - {code}</td><td>S</td><td>E</td>
      <td><!-- comment -->{depth}&nbsp;m</td></tr></table>"""


def check_records():
    def run(*args, layer=MAP, page=PAGE, fault=None):
        stream = io.StringIO()
        with patch.object(cli.nzfetch, "fetch_json", side_effect=fault or [CATALOGUE, layer]), \
                patch.object(cli.nzfetch, "fetch_text", return_value=page), redirect_stdout(stream):
            code = cli.main(list(args))
        data = json.loads(stream.getvalue())
        assert code == data.get("error", {}).get("code", 0)
        return data

    for flags in (["--json"], ["--format", "json"], ["--format=json"]):
        data = run("--number", "ai-050", *flags)
        assert data["meta"]["directory_total"] == 4 and data["meta"]["paging_finished"]
        assert "over a year" in data["meta"]["note"] and "says 3" in data["meta"]["note"]
        row, = data["results"]
        assert row["map_depth_m"] == 3.2 and row["table_depth_m"] == 7 and row["depths_differ"]
        assert run("--number", "6", *flags)["error"]["code"] == 2
    record, = run("--location", "test 10", "--group", "easter", "--json")["results"]
    assert record["names_differ"] and not record["depths_differ"]
    geo = run("--location", "Bank", "--bbox", "113.7,-28.7,113.8,-28.6", "--format=geojson")
    point, = geo["features"]
    assert point["id"] == 47 and point["geometry"]["coordinates"][0] == point["properties"]["longitude"]
    for args in (["--location", " "], ["--number", "-2"], ["--group", "unknown"], ["--page", "2"],
                 ["--bbox", "113,1,100,2"], ["--number", "10", "--location", "Gunn"]):
        assert run("--json", *args)["error"]["code"] == 2
    for old, new in (("Depth (metres)", "Vessel (m)"), ("2001", "2099"), ("AI - 10", "AI - 47"),
                     ("AI - 14", "AI - 20"), ("&nbsp;m", " ft"), ("</table>", "")):
        assert run("--json", page=PAGE.replace(old, new))["error"]["code"] == 6
    broken = copy.deepcopy(MAP)
    del broken["features"][0]["attributes"]["location"]
    for layer in (broken, dict(MAP, features=[]), dict(MAP, features=MAP["features"][:-1]),
                  dict(MAP, features=MAP["features"] * 2), dict(MAP, exceededTransferLimit=True),
                  dict(MAP, spatialReference={"wkid": 3857}), {"error": {}}):
        assert run("--json", layer=layer)["error"]["code"] == 6
    assert run("--json", fault=cli.nzfetch.Blocked("403"))["error"]["code"] == 4
    assert run("--json", fault=cli.nzfetch.FetchError("timeout"))["error"]["code"] == 5
    limited = run("--json", fault=cli.nzfetch.RateLimited("429", retry_after="20"))
    assert limited["error"]["retry_after"] == "20" and not limited["results"]


if __name__ == "__main__":
    from contract_test import run_contract_test
    check_records()
    raise SystemExit(run_contract_test(ROOT))
