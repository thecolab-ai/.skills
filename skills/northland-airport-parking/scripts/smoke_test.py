#!/usr/bin/env python3
"""Check both tariff layouts offline and one live schedule."""
import json
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLES = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())


def check(name, page, code=0):
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=lambda url, **kw: (page.encode(), "text/html", url)):
        data = cli.lookup([name])
    assert data.get("error", {}).get("code", 0) == code, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"]
    if code:
        assert data["results"] == []
    return data


def fixtures():
    k = check("Kerikeri", SAMPLES["kke"])
    assert not k["meta"]["partial"] and k["meta"]["gst"] == "inclusive"
    assert k["results"][2] == {"band": "Per/hr after 2 hrs", "rate": "$1.25 /h"}
    assert k["results"][-1]["rate"] == "$12 /day"
    w = check("Whangārei", SAMPLES["wre"])
    assert not w["meta"]["partial"] and w["meta"]["source_url"] == cli.WRE
    assert w["results"][1]["rate"].endswith("$20.00 per 24 hours")
    assert w["meta"]["access"][-1].startswith("$80") and len(w["results"]) == 4


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture tariffs")
    data = cli.lookup(["KKE"])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", data["error"]["message"])
    else:
        assert data["results"] and not data["meta"]["partial"], data["meta"]
        print("[PASS] live KKE", len(data["results"]), "bands")
