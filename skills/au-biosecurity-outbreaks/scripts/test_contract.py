#!/usr/bin/env python3
"""Offline checks for the response index and filters."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, TODAY, check_fixture
from contract_test import audit_skill


def invoke(page, code, *args):
    out = io.StringIO()
    with patch.object(cli, "local_date", return_value=TODAY), redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_text", side_effect=[page]):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.SOURCE_URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_cli():
    page = SAMPLE.read_text(encoding="utf-8")
    data = invoke(page, 0, "--state", "nsw")
    assert data["meta"]["total_listed"] == 3 and data["meta"]["paging_complete"]
    assert [r["kind"] for r in data["results"]] == ["Pest", "Disease"]
    result = invoke(page, 0, "--state", "qld", "--search", "WHITE SPOT")
    assert result["meta"]["returned"] == 1 and result["results"][0]["over_90_days_old"]
    for args in (("--state", "unknown"), ("--state", "SA"), ("--search", "  "),
                 ("--state", "WA", "--search", "ant"), ("--page", "2")):
        invoke(page, 2, *args)
    for bad in ("", page[:-20], page.replace("3</b>", "4</b>"), page.replace("Pest", "Unknown"),
                page.replace("Queensland", "Other"), page.replace("2026-11", "2025-11"),
                page.replace("2026", "2027"), page.replace("/current-", "https://invalid.example/"),
                page.replace("white-spot-disease", "red-imported-fire-ant"),
                page.replace("</main>", '<a rel="next">Next</a></main>')):
        invoke(bad, 6)
    invoke(cli.nzfetch.Blocked("blocked"), 4)
    invoke(cli.nzfetch.FetchError("timeout"), 5)
    limited = invoke(cli.nzfetch.RateLimited("HTTP 429", retry_after="30"), 4)
    assert limited["error"]["retry_after"] == "30"


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    check_fixture()
    check_cli()
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
