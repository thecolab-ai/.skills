#!/usr/bin/env python3
"""Test merchant restrictions, completeness and failure handling offline."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from unittest.mock import patch

import cli
from smoke_test import PAGE, NOW, ROOT, fixture
from contract_test import run_contract_test

KIDS = ["--card", "KIDS"]


def run(args, code, sources):
    out = io.StringIO()
    with (patch.object(cli.nzfetch, "fetch_text", side_effect=sources),
          patch.object(cli, "MIN_RETAILERS", 2), patch.object(cli, "MIN_CARDS", 2),
          patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out)):
        clock.now.return_value = NOW
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def checks():
    fixture()
    old = run(["--card", "Kíds", "--retailer", "Exámple"], 0, [PAGE.replace("2026", "2024")])
    assert "365 days" in old["meta"]["warning"]
    data = run(KIDS + ["--method", "exchange", "--retailer", "EXAMPLE"], 0, [PAGE])
    assert data["meta"]["paging_complete"] and data["meta"]["total"] == 2 and data["meta"]["returned"] == 1
    assert data["results"][0]["retailer"] == "Example & Co"
    row, = run(["--card", "Shopping", "--method", "in-store"], 0, [PAGE])["results"]
    assert row["restriction"] and row["methods"] == ["online", "in-store"]
    for args in ([], ["--method", "web"], ["--retailer", ""], ["--card", "1234"], ["--page", "2"]):
        run(args, 2, [])
    for args in (["--card", "kid"], ["--retailer", "unknown"], KIDS + ["--method", "online"]):
        run(args, 2, [PAGE])
    for bad in ("", PAGE[:-10], PAGE.replace("2026", "2099"),
                PAGE.replace("</html>", "<link href='?page=2' rel=next></html>"),
                PAGE.replace("</html>", '<a href="?page=2"><span>Next</span></a></html>'),
                PAGE.replace("+00:00", ""), PAGE.replace("<html>", '<html><link rel="next">'),
                PAGE.replace("Sample", "Example &amp; Co"), PAGE.replace("exchange-card", "online"),
                PAGE.replace("exchange card", "online"), PAGE.replace("/card/style/", "/card/kids/"),
                PAGE.replace("available-wrap", "cards"), PAGE.replace("blockContent_brands--item", "merchant", 1),
                PAGE.replace('data-title="Kids"', 'data-title="Other"'), PAGE.replace(".kids", ".unknown")):
        run(KIDS, 6, [bad])
    run(KIDS, 5, [cli.nzfetch.FetchError("timeout")])
    run(KIDS, 4, [cli.nzfetch.Blocked("403")])
    limited = cli.nzfetch.RateLimited("429", retry_after="20")
    assert run(KIDS, 4, [limited])["error"]["retry_after"] == "20"


if __name__ == "__main__":
    checks()
    raise SystemExit(run_contract_test(ROOT))
