#!/usr/bin/env python3
"""Check all four tables from a single live request."""
from test_contract import check_fixture, cli, invoke

check_fixture()
print("[PASS] fixture offline shipping checks")
try:
    page = cli.nzfetch.fetch_text(cli.SOURCE_URL, allowed_hosts={"eastlandport.nz"}, timeout=15)
except cli.nzfetch.FetchError as exc:
    print("[SKIP] network error", exc)
else:
    for board in cli.TABLES:
        code, data = invoke(page, board)
        assert not code, data.get("error")
        assert data["meta"]["total"] == len(data["results"]) > 0
        print("[PASS] live", board, data["meta"]["total"], data["results"][0]["Vessel Name"])
