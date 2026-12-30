#!/usr/bin/env python3
"""Check NSW RFS flags and a live table."""
import contextlib
import io
import json
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = (ROOT / "tests/fixtures/permits.html").read_text(encoding="utf-8")


def invoke(*args, year=2026, sample=SAMPLE, failure=None):
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli, "COUNT", 2), \
            patch.object(cli, "fetch", return_value=sample, side_effect=failure), \
            contextlib.redirect_stdout(io.StringIO()) as out:
        clock.now.return_value = datetime(year, 12, 23, 12, tzinfo=cli.ZoneInfo(cli.ZONE))
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.SOURCE
    assert code == data.get("error", {}).get("code", 0)
    if code:
        assert data["results"] == []
    return code, data


def fixture_checks():
    code, data = invoke("--council", "EXAMPLE")
    assert code == 0 and data["meta"]["latest_data"] == "2026-11-01" and data["meta"]["total"] == 2
    assert data["results"] == [dict(council="Example", rfs_district_fire_permit_required="Yes")]
    code, data = invoke()
    assert code == 0 and data["meta"]["returned"] == 2 and "Fire and Rescue" in data["meta"]["warning"]
    assert data["results"][1]["rfs_district_fire_permit_required"] == "No"
    assert "permission" in data["meta"]["warning"]


if __name__ == "__main__":
    fixture_checks()
    print("[PASS] fixture")
    with contextlib.redirect_stdout(io.StringIO()) as out:
        code = cli.main(["--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(code)
    else:
        assert data["results"] and len(data["results"]) == data["meta"]["total"]
        assert data["meta"]["latest_data"] and data["meta"]["retrieved_at"].endswith("Z")
        print("[PASS] live", len(data["results"]), data["meta"]["latest_data"])
