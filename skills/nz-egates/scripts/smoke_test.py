#!/usr/bin/env python3
"""Check a trimmed multi-column page, then the official list and notice."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE, NOTICE = [(ROOT / "tests/fixtures" / (key + ".html")).read_text(encoding="utf-8") for key in ("list", "notice")]


def run(page=PAGE, notice=NOTICE, expected=0, args=()):
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(
            cli, "read_source", side_effect=[page, notice]), redirect_stdout(io.StringIO()) as out:
        clock.now.return_value = datetime(2026, 12, 24, tzinfo=cli.NZ)
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data.get("error")
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.BASE)
    if expected:
        assert data["error"]["code"] == code and not data["results"]
    return data


def fixture():
    doc = run()
    meta = doc["meta"]
    assert meta["returned"] == meta["total"] == 11 and meta["paging_complete"] and not meta["partial"]
    assert meta["latest_data"].endswith("13:28:00+12:00") and meta["advisory_updated"].endswith("08:55:00+13:00")
    assert "stale" in str(meta["warnings"]) and "CC BY" in meta["licence"]
    assert meta["conditions"]["minimum_age_years"] == 12 and len(meta["replacements"]) == 2
    assert doc["results"][-1] == dict(region="Europe", issuer="Vatican City")
    assert doc["results"][-4]["region"] == "Africa"


if __name__ == "__main__":
    fixture()
    print("[PASS] eGate fixtures")
    data = cli.lookup([])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", data["error"]["message"])
    elif "error" in data:
        print("[FAIL] live", data["error"]["message"])
        raise SystemExit(6)
    else:
        meta = data["meta"]
        assert meta["returned"] and meta["replacements"]
        print("[PASS] live", meta["latest_data"], meta["returned"], meta["replacement_rows"], meta["skipped"])
