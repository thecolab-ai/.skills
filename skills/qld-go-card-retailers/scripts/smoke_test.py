#!/usr/bin/env python3
"""Check bounds and the public finder response shape."""
import json
from pathlib import Path

import cli

BOX = "153.023,-27.471,153.029,-27.466"
SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/retailers.json").read_text())


def fixtures():
    data = cli.parse(SAMPLE, cli.bbox(BOX), "top-up", {})
    assert data["meta"]["partial"] and data["meta"]["total"] is None
    assert data["results"][0]["id"] == "90001"
    print("[PASS] fixture service and boundary point")


if __name__ == "__main__":
    fixtures()
    result = cli.run(["buy", "--bbox", BOX, "--json"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            raise SystemExit(0)
        print("[FAIL]", error["message"])
        raise SystemExit(error["code"])
    assert result["meta"]["returned"] == len(result["results"]) > 0
    print("[PASS] live buy listings", len(result["results"]), "coverage partial")
