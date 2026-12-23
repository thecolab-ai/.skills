#!/usr/bin/env python3
"""Check NSW table parsing and a live annual table."""
import contextlib
import io
import json
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/declarations.html").read_text(encoding="utf-8")
NOW = datetime(2026, 12, 23, tzinfo=cli.ZONE)


def invoke(*args):
    with contextlib.redirect_stdout(io.StringIO()) as out:
        code = cli.main(list(args))
    return code, json.loads(out.getvalue())


def fixture_checks():
    with patch.object(cli.nzfetch, "fetch_text", return_value=SAMPLE), patch.object(cli, "datetime") as clock:
        clock.now.return_value = NOW
        code, result = invoke("--lga", "inVERell", "--json")
        row, = result["results"]
        assert code == 0 and result["meta"]["total"] == 3 and result["meta"]["latest_data"] == "2026-12-07"
        assert row["agrn"] == "1298" and row["lga_text"] == "Tenterfield Inverell"
        assert row["assistance_lines"][3] == "Freight subsidies up to $15,000"
        code, result = invoke("--agrn", "1295", "--json")
        row, = result["results"]
        assert code == 0 and row["name"].startswith("Southern & Western") and len(row["lga_text"].splitlines()) == 5
        for args in (["--year", "2000-01"], ["--agrn", "9999"], ["--lga", "Missing"], ["--lga", " "]):
            assert invoke(*args, "--json")[0] == 2
        assert invoke("--year", "2025-26", "--json")[0] == 6


if __name__ == "__main__":
    fixture_checks()
    print("[PASS] fixture references, financial years, areas and assistance")
    code, data = invoke("--json")
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(code)
    else:
        assert data["results"] and len(data["results"]) == data["meta"]["total"]
        assert data["meta"]["latest_data"] and data["meta"]["retrieved_at"].endswith("Z")
        print("[PASS] live", data["meta"]["total"], data["meta"]["latest_data"])
