#!/usr/bin/env python3
"""Check daily SDI bulletin layout and a live table."""
import contextlib
import io
import json
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = (ROOT / "tests/fixtures/daily.html").read_text(encoding="utf-8")


def invoke(*args, day=8, hour=10, sample=SAMPLE, failure=None):
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli, "COUNT", 3), \
            patch.object(cli.nzfetch, "fetch_text", return_value=sample, side_effect=failure), \
            contextlib.redirect_stdout(io.StringIO()) as out:
        clock.now.return_value = datetime(2026, 5, day, hour, tzinfo=cli.ZoneInfo(cli.ZONE))
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.SOURCE
    assert code == data.get("error", {}).get("code", 0)
    if code:
        assert data["results"] == []
    return code, data


def fixture_checks():
    code, data = invoke("--station", "aPT")
    assert code == 0 and data["meta"]["latest_data"] == "2026-05-08" and data["meta"]["total"] == 3
    a, b = data["results"]
    assert a["ambiguous_label"] and b["ambiguous_label"] and b["source_row"] == 2
    assert a["rain_to_9am_mm"] == 0 and b["rain_to_9am_mm"] == 12.4
    assert a["soil_dryness_index_mm"] == 45.1 and b["forest_drought_factor"] == 2.1
    code, data = invoke("--station", "city", day=9, hour=11)
    assert code == 0 and data["meta"]["previous_day"] and not data["results"][0]["ambiguous_label"]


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
