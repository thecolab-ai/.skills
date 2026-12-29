#!/usr/bin/env python3
"""Check Park and Ride permit markers and live site total."""
import argparse
from pathlib import Path

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/sites.html").read_text()


def fixtures():
    args = argparse.Namespace(search=None, marking=None)
    result = cli.parse(SAMPLE, args, {})
    unmarked, required, mixed = result["results"]
    assert unmarked["permit_label"] is None and unmarked["marking"] == "unmarked"
    assert required["marking"] == "required" and required["site"] == "Beta"
    assert mixed["access"] == "Sample Avenue" and mixed["marking"] == "mixed"
    print("[PASS] fixture permit markers")


if __name__ == "__main__":
    fixtures()
    result = cli.run(["--json"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            raise SystemExit(0)
        print("[FAIL]", error["message"])
        raise SystemExit(error["code"])
    assert result["meta"]["total"] == len(result["results"]) > 0
    print("[PASS] live Canberra sites", result["meta"]["latest_data"], result["meta"]["total"])
