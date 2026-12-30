#!/usr/bin/env python3
"""Verify project directory cards and detail fields."""
from pathlib import Path
import cli


def fixture(name="source-sample"):
    return (Path(__file__).resolve().parents[1] / f"tests/fixtures/{name}.html").read_text(encoding="utf-8")


if __name__ == "__main__":
    rows = cli.directory(fixture())
    assert cli.detail(fixture("detail"), rows[0])["project_status"] == "Construction"
    print("[PASS] fixture")
    data = cli.lookup(["search"])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP]", data["error"]["message"])
            raise SystemExit(0)
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(1)
    assert len(data["results"]) == data["meta"]["listed"] - data["meta"]["skipped_count"] > 0
    print("[PASS] live projects", data["meta"]["total"], data["meta"]["latest_data"])
