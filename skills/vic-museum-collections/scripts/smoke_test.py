#!/usr/bin/env python3
"""Check catalogue metadata offline before one record lookup."""
import argparse
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import cli

SAMPLE = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())


def check_fixture():
    args = argparse.Namespace(type=None, id=None, page=1, per_page=10, on_display=False)
    data = cli.parse(SAMPLE, args, {})
    assert data["meta"]["paging_complete"] and data["meta"]["total_matches"] == 3
    horse, rug, article = data["results"]
    assert horse["title"].endswith("Equus caballus") and horse["registration_number"] == "C 10726"
    assert rug["museum_location"]["gallery"] == "Melbourne Gallery"
    assert article["museum_location"] is None and article["licence"]["shortName"] == "CC BY"


def main():
    check_fixture()
    print("[PASS] fixture registration, licence, gallery and missing location")
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(["--id", "items/269559", "--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return
    assert code == 0, data
    assert data["meta"]["total_matches"] == 1
    row = data["results"][0]
    assert row["id"] == "items/269559" and row["registration_number"] == "SH 880720"
    assert row["licence"]["uri"] and row["modified"] == data["meta"]["latest_data"]
    print("[PASS] live Museums Victoria registration and metadata")


if __name__ == "__main__":
    main()
