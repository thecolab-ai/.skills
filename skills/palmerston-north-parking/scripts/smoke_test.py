#!/usr/bin/env python3
"""Check both mapped shapes and read one layer live."""
import json
from pathlib import Path
import subprocess
import sys

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"
POINT = json.loads((FIXTURES / "source-sample.json").read_text())
LINE = json.loads((FIXTURES / "restrictions.json").read_text())


def check_fixture():
    point = cli.parse(POINT["features"][0], "Disabled Park")
    assert point["properties"]["metered"] == "Yes" and point["properties"]["location"] == "On Street"
    assert point["geometry"]["coordinates"] == [175.6146697246287, -40.35636471125873]
    line = cli.parse(LINE["features"][0], None)
    assert line["properties"] == {"object_id": 22, "restriction": "P120"}


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture mobility and restriction features")
    run = subprocess.run([sys.executable, cli.__file__, "motorcycle", "--json"], capture_output=True, text=True, timeout=40)
    data = json.loads(run.stdout)
    if run.returncode in (4, 5):
        print(f"[SKIP] {data['error']['message']}")
    elif run.returncode:
        print(f"[FAIL] {data['error']['message']}")
        raise SystemExit(run.returncode)
    else:
        assert data["meta"]["paging_complete"] and data["meta"]["total"] == len(data["results"]) > 0
        print(f"[PASS] live {len(data['results'])} mapped motorcycle parks")
