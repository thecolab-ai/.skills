#!/usr/bin/env python3
"""Check an offline sample and the live rate pages."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLES = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())


def call(airport, *args):
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(["--airport", airport, *args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"]
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def fixture():
    for airport, sample in SAMPLES.items():
        with patch.object(cli, "fetch_page", return_value=sample):
            code, data = call(airport)
        assert not code and not data["meta"]["partial"]
        park, = data["results"]
        rates = [r["price"] for r in park["rates"]]
        if airport == "DRW":
            assert rates == ["$45.00", "$75.00", "$75.00", "$24.00"]
        else:
            assert park["car_park"] == "Short Term" and len(rates) == 6
            assert rates[0] == "$0.00" and "1-2 hrs" in park["warnings"][0]


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture layouts for two airports")
    for airport in SAMPLES:
        code, data = call(airport)
        if code in (4, 5):
            print("[SKIP] live", airport, data["error"]["message"])
            continue
        assert code == 0 and not data["meta"]["partial"], data.get("error", data["meta"])
        assert data["results"] and all(p["rates"] for p in data["results"])
        print("[PASS] live", airport, len(data["results"]), "parks")
