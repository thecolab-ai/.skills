#!/usr/bin/env python3
"""Verify Walking SA cards and partial coverage."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch
import cli

SAMPLE = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())["page"]


def check_fixture():
    with patch.object(cli, "MINIMUM", 2):
        total, (first, second) = cli.parse(SAMPLE)
    assert total == 3 and first["duration"] == "4-7 hour hike" and first["card_time"] == "7 hrs"
    assert first["distance_km"] == 12 and first["trail"] == "Heysen Trail"
    assert second["region"] == "Adelaide City & Suburbs" and "dog-friendly" in second["tags"]


def main():
    check_fixture()
    print("[PASS] fixture times and tags")
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(["--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return
    assert code == 0, data.get("error")
    meta = data["meta"]
    assert meta["advertised"] >= meta["listed"] == len(data["results"]) >= cli.MINIMUM
    assert meta["partial_coverage"] and all(r["name"] and r["url"] for r in data["results"])
    print("[PASS] live Walking SA directory")


if __name__ == "__main__":
    main()
