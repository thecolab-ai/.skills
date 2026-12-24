#!/usr/bin/env python3
"""Check both schedule directions and a bounded live stop search."""
import json
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())
DAILY = "\n".join(SAMPLE["daily"])
HOME = SAMPLE["home"]


def check(*args, daily=DAILY, home=HOME, code=0):
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[daily, home]) as fetch:
        data = cli.lookup(args)
    assert data.get("error", {}).get("code", 0) == code, data
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert not data["results"] and fetch.call_count <= 1
    else:
        assert [x.args[0] for x in fetch.call_args_list] == [cli.URL, cli.HOME]
    return data


def fixtures():
    d = check("--stop", "Airport")
    m = d["meta"]
    assert m["returned"] == 2 and m["total"] == 10 and not m["partial"]
    assert [r["time"] for r in d["results"]] == ["9.15am", "6.15pm"]
    assert "booking" in m["booking_condition"] and "$20" in m["airport_condition"]
    assert "$80 Adult Return" in m["advertised_adult_return"]
    assert m["fare_source_url"] == cli.HOME and m["fare_retrieved_at"].endswith("Z")


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture")
    data = cli.lookup(["--stop", "Airport"])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", data["error"]["message"])
    else:
        assert len(data["results"]) == 2 and not data["meta"]["partial"], data["meta"]
        print("[PASS] live airport in both directions")
