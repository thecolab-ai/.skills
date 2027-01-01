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


def invoke(council, page, code=0, failure=None, final=None):
    key = cli.plain(council).replace(" ", "-")
    url = cli.SOURCES.get(key, ("", ""))[1]
    reply = (page.encode(), "text/html", final or url)
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=reply, side_effect=failure):
        clock.now.return_value = datetime(2027, 6, 30, tzinfo=cli.NZ)
        assert cli.main([council, "--json"]) == code
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"]
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def check_fixtures():
    for name, file, count in (("Upper Hutt", "upper", 6), ("Whangārei", "wdc", 4), ("tasman", "tas", 4)):
        page = (FIXTURES / (file + ".html")).read_text(encoding="utf-8")
        url = cli.SOURCES[cli.plain(name).replace(" ", "-")][1]
        invoke(name, page, 6, final=url + "/archive")
        data = invoke(name, page, final=url + "/")
        m, rows = data["meta"], data["results"]
        assert m["paging_complete"] and m["returned"] == m["total"] == len(rows) == count
        assert rows[0]["fee_nzd"] == "$11.25" and rows[2]["fee_nzd"] == "$13.25"
        if file == "upper":
            assert "12 month" in rows[0]["charge"] and rows[4]["fee_nzd"] == "$15.25"
            assert rows[-1] == {"charge": "Transport to pound", "fee_nzd": "$19.25"}
        elif file == "wdc":
            assert "subsequent" in rows[2]["charge"] and "per day" in rows[3]["charge"]
            assert rows[3]["fee_nzd"] == "$14.25"
            invoke(name, page.replace("Current fee", "Previous fee"), 6)
        else:
            assert m["latest_data"] == "From 1 July 2026" and "time unit" in m["conditions"]
            assert rows[-1] == {"charge": "Sustenance", "fee_nzd": "$14.25"}
        partial = invoke(name, page.replace("$11.25", ""))
        assert partial["meta"]["skipped_count"] == 1 and partial["results"] == rows[1:]
        for bad in ("", page[:-12], page.replace("2026", "unknown"),
                    page.replace("impound", "stock"),
                    page + '<a rel="next">', page + '<a rel="nofollow next">More</a>', page + page):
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
    print("[PASS] live Whangārei dog fees", result["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
