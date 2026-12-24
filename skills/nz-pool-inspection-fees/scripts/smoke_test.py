#!/usr/bin/env python3
"""Offline council schedule checks and one live lookup."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"


def invoke(council, page, code=0, failure=None):
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=failure):
        clock.now.return_value = datetime(2027, 6, 30, tzinfo=cli.NZ)
        assert cli.main([council, "--json"]) == code
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"]
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def check_fixtures():
    for name, file, count in (("Whangārei", "wdc", 2), ("tasman", "tas", 4), ("Kāpiti Coast", "kdc", 3)):
        page = (FIXTURES / (file + ".html")).read_text(encoding="utf-8")
        data = invoke(name, page)
        m, rows = data["meta"], data["results"]
        assert m["paging_complete"] and m["returned"] == m["total"] == len(rows) == count
        assert m["currency"] == "NZD" and m["timezone"] == "Pacific/Auckland"
        if file == "wdc":
            assert rows[0]["fee_nzd"] == "$13.25" and "actual cost" in rows[1]["fee_nzd"]
            assert rows[1]["fee_nzd"].endswith("$14.25 per hour")
            invoke(name, page.replace("per hour", "per day"), 6)
        elif file == "tas":
            assert m["latest_data"] == "From 1 July 2026" and "plus hourly" in rows[0]["fee_nzd"]
            assert "15-minute" in rows[1]["charge"] and rows[1]["fee_nzd"] == "$12.25/hr"
            assert "access is denied" in rows[2]["charge"] and "IQPI" in rows[3]["charge"]
            invoke(name, page.replace("/hr", ""), 6)
        else:
            assert m["page_updated"] == "2026-10-08" and "unspecified" in m["conditions"]
            assert rows[0]["fee_nzd"] == "$11" and "per hour" in rows[0]["charge"]
            assert "24 hours" in rows[2]["charge"] and rows[2]["fee_nzd"] == "$13"
            invoke(name, page.replace("October 2026", "October 2027"), 6)
        for bad in ("", page[:-12], page.replace("2026", "2025"), page.replace("2026", "2027"),
                    page.replace("$13", ""), page.replace("$13", "$13</td><td>$13"),
                    page.replace("inspection", "booking"), page + '<a rel="next">', page + page):
            invoke(name, bad, 6)
    invoke("unknown", "", 2)
    invoke("tasman", "", 4, cli.nzfetch.Blocked("403"))
    invoke("tasman", "", 5, cli.nzfetch.FetchError("timeout"))
    limited = invoke("tasman", "", 4, cli.nzfetch.RateLimited("429", retry_after="45"))
    assert limited["error"]["retry_after"] == "45"


def main():
    check_fixtures()
    print("[PASS] fixture council tables, fee years and errors")
    result = cli.lookup(["whangarei"])
    if result.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", result["error"]["message"])
        return 0
    assert "error" not in result, result
    assert result["meta"]["total"] == len(result["results"]) and result["results"]
    print("[PASS] live Whangārei pool fees", result["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
