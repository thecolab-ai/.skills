#!/usr/bin/env python3
"""Verify four layouts then check a live Franz Josef tour."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
PAGES = {p.stem: p.read_text(encoding="utf-8") for p in (ROOT / "tests" / "fixtures").glob("*.html")}


def invoke(name):
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main([name, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith("https://")
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return code, data


def run(name, expected=0, page=None, terms=PAGES["terms"], now=datetime(2026, 12, 24)):
    pages = [PAGES.get(name) if page is None else page, terms]
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(
            cli, "fetch_text", side_effect=pages):
        clock.now.return_value = now
        code, data = invoke(name)
        assert code == expected, data.get("error")
        return data


def fixtures():
    for name, fare, groups in (("landing", 699, 0), ("hike", 899, 1),
                               ("adventure", 1549, 2), ("climb", 1249, 2)):
        data = run(name)
        row, = data["results"]
        assert row["price_nzd"] == fare and len(row["group_conditions"]) == groups
        assert data["meta"]["latest_data"] == row["valid_until"] == "2027-09-30"
        assert ("boundary unknown" in row["warning"]) == (name != "landing")
        assert "Glacier Base" in row["check_in"] and "under 18" in row["accompanied"]
        assert "NZD" in row["currency_statement"]
    assert "briefing" in run("climb")["results"][0]["warning"]
    assert "Summer" in run("landing")["results"][0]["times_label"]


if __name__ == "__main__":
    fixtures()
    print("[PASS] tour prices, validity, check-in and conditions")
    code, data = invoke("hike")
    if code in (4, 5):
        print("[SKIP] live", data["error"]["message"])
    elif code:
        print("[FAIL] live", data["error"]["message"])
        raise SystemExit(code)
    else:
        row, = data["results"]
        assert row["price_nzd"] and row["times"] and row["check_in"]
        print("[PASS] live", row["tour"], row["valid_until"])
