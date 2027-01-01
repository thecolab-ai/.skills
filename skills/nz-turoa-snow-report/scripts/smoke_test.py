#!/usr/bin/env python3
"""Check a trimmed report and the live published snapshot."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/report.html").read_text(encoding="utf-8")


def run(page=PAGE, expected=0, args=()):
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(
            cli, "read_source", side_effect=[page]), redirect_stdout(io.StringIO()) as out:
        clock.now.return_value = datetime(2026, 7, 17, 15, tzinfo=cli.NZ)
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data.get("error")
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.URL
    if expected:
        assert data["error"]["code"] == code and not data["results"]
    return data


def fixture():
    doc = run()
    meta = doc["meta"]
    assert meta["returned"] == meta["total"] == 5 and meta["paging_complete"]
    assert meta["latest_data"] == "2026-07-17T11:07:00+12:00" and not meta["stale"] and not meta["partial"]
    assert meta["reported_snow_cm"] == dict(zip(cli.SNOW, [0, 14, 28, 42]))
    assert meta["reported_ski_area"]["note"] == "Limited"
    assert doc["results"][1]["reported_label"] == "On Hold" and doc["results"][1]["note"] == "Wind"
    assert doc["results"][-1]["note"] is None


if __name__ == "__main__":
    fixture()
    print("[PASS] report fixture")
    data = cli.lookup([])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", data["error"]["message"])
    elif "error" in data:
        print("[FAIL] live", data["error"]["message"])
        raise SystemExit(6)
    else:
        meta = data["meta"]
        assert meta["section_totals"]["Lifts"] is not None and meta["latest_data"]
        print("[PASS] live", meta["latest_data"], meta["warning"], meta["returned"], meta["skipped"])
