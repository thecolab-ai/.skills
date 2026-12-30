#!/usr/bin/env python3
"""Check a trimmed unit card and one live zone."""
import contextlib
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/unit.html").read_text(encoding="utf-8")


def invoke(args=("--zone", "metro"), pages=(PAGE,)):
    with patch.object(cli, "fetch", side_effect=pages), contextlib.redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.ROOT)
    assert code == data.get("error", {}).get("code", 0)
    if code:
        assert data["results"] == []
    return code, data


def fixture_checks():
    code, data = invoke(["--zone", "metro", "--name", "sample", "--locality", "TESTVILLE", "--postcode", "2999"])
    row, = data["results"]
    assert code == 0 and row["unit"] == "Example & Sample Unit"
    assert row["line2"] == "Example note" and row["line1"] == "PO Box 0"
    assert data["meta"]["latest_data"] is None and data["meta"]["partial"]
    assert data["meta"]["total"] == 1 and data["meta"]["paging_complete"]
    pages = [PAGE.replace("zone/metro-zone", f"zone/{z}-zone", 1) for z in cli.ZONES]
    code, data = invoke(["--name", "sample"], pages)
    assert code == 0 and data["meta"]["returned"] == data["meta"]["total"] == len(cli.ZONES)


if __name__ == "__main__":
    fixture_checks()
    print("[PASS] fixture")
    data = cli.lookup(["--zone", "metro", "--locality", "Haberfield"])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live network error:", data["error"]["message"])
        raise SystemExit(0)
    if "error" in data:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(data["error"]["code"])
    assert data["results"] and all(r["locality"].lower() == "haberfield" for r in data["results"])
    print("[PASS] live", data["meta"]["total"], data["results"][0])
