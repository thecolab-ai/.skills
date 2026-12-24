#!/usr/bin/env python3
"""Check a trimmed Court schedule and one live fee page."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/fees.html").read_text(encoding="utf-8")


def invoke(*args):
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return code, data


def fixture(page, code, *args):
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli.nzfetch, "fetch_text") as fetch:
        clock.now.return_value = datetime(2026, 12, 23)
        if isinstance(page, Exception):
            fetch.side_effect = page
        else:
            fetch.return_value = page
        actual, data = invoke(*args)
        assert actual == code, data
        return data


def fixtures():
    data = fixture(PAGE, 0)
    assert data["meta"]["total"] == 7 and data["meta"]["latest_data"] == "2026-08-11"
    assert data["meta"]["effective_from"] == "2026-07-01"
    civil, misc, copy, criminal, transcript, levy, sheriff = data["results"]
    assert "Standard Fee: $179 Corporation Fee: $358" in civil["wording"]
    assert "$135" in misc["wording"] and "$270" in misc["wording"]
    assert "$151" in criminal["wording"] and "$236" in criminal["wording"]
    assert "plus $9" in copy["wording"] and "-$14" in transcript["wording"]
    assert levy["wording"].count("3%") == 2 and "Marshal in Admiralty" in levy["wording"]
    assert "unknown" in sheriff["warning"] and "$607" in sheriff["wording"] and "$582" in sheriff["wording"]
    assert fixture(PAGE, 0, "--section", "civil", "--search", "small CLAIMS")["results"] == [civil]


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture: dates, conditions, section filters and conflicting amounts")
    code, data = invoke()
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(code)
    else:
        assert {r["section"] for r in data["results"]} == set(cli.SECTIONS)
        assert data["meta"]["total"] == len(data["results"])
        print("[PASS] live", data["meta"]["total"], "fees effective", data["meta"]["effective_from"])
