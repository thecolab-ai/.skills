#!/usr/bin/env python3
"""Check historical aggregates before a single live request."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import cli

SAMPLE = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())
NAME = "Phascolarctos cinereus"


def check_fixture():
    data = cli.parse(SAMPLE, NAME, 1900, {})
    assert data["meta"]["total_records"] == 32 and data["meta"]["latest_data"] == "1900"
    assert data["results"][0] == {"state": "New South Wales", "records": 24}
    assert data["meta"]["datasets"]["Victorian Biodiversity Atlas"] == 4
    assert data["meta"]["licence_counts"]["CC-BY 4.0 (Int)"] == 32


def main():
    check_fixture()
    print("[PASS] fixture historical state, licence and provider counts")
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main([NAME, "--year", "2024", "--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return
    assert code == 0, data
    meta = data["meta"]
    assert meta["scientific_name"] == NAME and meta["latest_data"] == "2024"
    assert sum(row["records"] for row in data["results"]) == meta["total_records"] > 0
    assert meta["datasets"] and meta["licence_counts"]
    print("[PASS] live 2024 state and provider counts", meta["total_records"])


if __name__ == "__main__":
    main()
