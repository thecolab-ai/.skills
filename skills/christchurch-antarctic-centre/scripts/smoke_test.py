#!/usr/bin/env python3
"""Verify offline ticket pairings before a live check."""
from contextlib import redirect_stdout
from datetime import datetime, timezone
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
PAGES = [(ROOT / f"tests/fixtures/{name}.html").read_text(encoding="utf-8")
         for name in ("general", "guided", "terms")]


def invoke(*args):
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] in (cli.GENERAL, cli.GUIDED, cli.TERMS)
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return code, data


def run(pages, expected, *args):
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(
            cli.nzfetch, "fetch_text", side_effect=pages):
        clock.now.return_value = datetime(2026, 12, 23, tzinfo=timezone.utc)
        code, data = invoke(*args)
        assert code == expected, data.get("error")
        return data


def fixture():
    data = run(PAGES, 0)
    meta = data["meta"]
    row, = data["results"]
    assert meta["latest_data"].startswith("2026-12-10") and len(meta["page_edits"]) == 3
    assert not meta["partial"] and meta["price_rows"] == 7 and meta["paging_complete"]
    general = row["general_admission"]
    assert "except Christmas Day" in general["regular_hours"]
    assert [r["price_nzd"] for r in general["prices"].values()] == [
        "NZ $71", "NZ $43", "Free", "NZ $57", "NZ $192", "NZ $23"]
    tour = row["guided_tour"]
    assert tour["price_nzd"].startswith("$95") and "under 16" in tour["age_note"]
    assert "2 hours" in tour["tour_duration"] and tour["suggested_visit"] == "3–4 hours"
    assert "paying adult" in row["booking_terms"]["child_pricing"]


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture tickets and terms")
    code, data = invoke()
    if code in (4, 5):
        print("[SKIP] live", data["error"]["message"])
    elif code:
        print("[FAIL] live", data["error"]["message"])
        raise SystemExit(code)
    else:
        assert data["results"][0]["guided_tour"]["price_nzd"]
        print("[PASS] live", data["meta"]["latest_data"], "prices", data["meta"]["price_rows"],
              "skipped", data["meta"]["skipped"])
