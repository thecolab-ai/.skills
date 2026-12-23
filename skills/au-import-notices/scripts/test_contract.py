#!/usr/bin/env python3
"""Exercise notice lookup against trimmed DAFF tables offline."""
import io
import json
from contextlib import redirect_stdout
from unittest.mock import patch

import cli
from smoke_test import TODAY, ROOT, check_fixture, sample
from contract_test import audit_skill


def invoke(source, code, *args):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[source]), redirect_stdout(out):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    payload = json.loads(out.getvalue())
    assert payload["meta"]["source_url"].startswith(cli.BASE)
    assert payload["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert payload["results"] == [] and payload["error"]["code"] == code
    return payload


def check_cli():
    page = sample(2026)
    with patch.object(cli, "today", return_value=TODAY):
        args = ["--search", "bmsb", "--limit", "1"]
        first = invoke(page, 0, *args)
        assert first["meta"]["total"] == 2 and first["meta"]["next_offset"] == 1
        assert first["results"][0]["number"] == "151-2026" and first["meta"]["partial"]
        last = invoke(page, 0, *args, "--offset", "1")
        assert last["meta"]["paging_complete"] and last["meta"]["next_offset"] is None
        assert last["results"][0]["number"] == "141-2026"
        old = invoke(sample(2025), 0, "--number", "207-2025")
        assert old["meta"]["unlinked"] == ["207-2025"] and old["meta"]["date_conflicts"] == ["85-2025"]
        for invalid in [("--year", "2024"), ("--year", "2027"), ("--search", ""),
                        ("--number", "1"), ("--number", "01-2026", "--year", "2025"),
                        ("--offset", "4"), ("--limit", "0"), ("--search", "not present")]:
            invoke(page, 2, *invalid)
        for bad in ("", sample(2025), page.split("</table>")[0], page.replace("No.", "Type"),
                    page.replace("209-2026", "151-2026"), page.replace("/209-2026", "/other"),
                    page.replace("17 December", "17 June"), page.replace("01-2026", "02-2026"),
                    page.replace("2026-12-17", "2026-12-31"), page + '<a rel="next">'):
            invoke(bad, 6)
        invoke(cli.nzfetch.Blocked("blocked"), 4)
        invoke(cli.nzfetch.FetchError("timeout"), 5)
        limited = invoke(cli.nzfetch.RateLimited("HTTP 429", retry_after="30"), 4)
        assert limited["error"]["retry_after"] == "30"


if __name__ == "__main__":
    result = audit_skill(ROOT)
    check_fixture()
    check_cli()
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
