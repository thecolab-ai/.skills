#!/usr/bin/env python3
"""Check one fixed object ID after the offline catalogue sample."""
import argparse
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import cli

SAMPLE = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())


def check_fixture():
    args = argparse.Namespace(limit=1, offset=0, id=None, media=True, query="bicycle")
    data = cli.parse(SAMPLE, args, {})
    row, = data["results"]
    assert row["accession"] == "2007.0101.0012" and row["extent"]["unitText"] == "mm"
    assert row["media"][0]["rights_title"] == "CC BY-SA 4.0" and "by-nc" in row["licence"]
    assert data["meta"]["next_offset"] == 1 and not data["meta"]["paging_complete"]


def main():
    check_fixture()
    print("[PASS] fixture object, dimensions, media and record licences")
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(["--id", "107894", "--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return
    assert code == 0, data
    row, = data["results"]
    assert data["meta"]["paging_complete"] and row["id"] == "107894"
    assert row["accession"] == "2007.0101.0012" and row["modified"] and row["licence"]
    print("[PASS] live National Museum object and accession number")


if __name__ == "__main__":
    main()
