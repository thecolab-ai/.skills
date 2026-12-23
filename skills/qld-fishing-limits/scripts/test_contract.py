#!/usr/bin/env python3
"""Offline tests for complete Queensland rule tables."""
import io
import json
from contextlib import redirect_stdout
from unittest.mock import patch

import cli
from smoke_test import TODAY, EXPECTED, ROOT, check_fixture, sample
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
    fresh, tidal = sample("fresh"), sample("tidal")
    with patch.object(cli, "today", return_value=TODAY), patch.object(cli, "EXPECTED", EXPECTED):
        data = invoke(tidal, 0, "tidal", "MUD Crab")
        assert data["meta"]["total_tables"] == 1 and data["meta"]["paging_complete"]
        assert len(data["results"][0]["rules"]) == 4
        group = fresh.replace("</h2>", "</h2><p>Group rule</p>")
        assert invoke(group, 0, "fresh", "barramundi")["results"][0]["group_notes"] == "Group rule"
        old = fresh.replace("15 December", "15 July")
        assert invoke(old, 0, "fresh", "barramundi")["meta"]["page_over_90_days_old"]
        invoke(fresh, 2, "fresh", "missing")
        invoke(fresh, 2, "ocean", "snapper")
        invoke(fresh, 2, "fresh", " ")
        for bad in ("", tidal, fresh.split("</table>")[0], fresh.replace("Size limit", "New column"),
                    fresh.replace("Exception", "Error"), fresh.replace("2026", "2024"),
                    fresh.replace("2026", "2027"), fresh + '<a rel="next">',
                    fresh.replace("</td>", "", 1), fresh.replace("</tbody>", "")):
            invoke(bad, 6, "fresh", "barramundi")
    invoke(cli.nzfetch.Blocked("blocked"), 4, "fresh", "cod")
    invoke(cli.nzfetch.FetchError("timeout"), 5, "fresh", "cod")
    limited = invoke(cli.nzfetch.RateLimited("HTTP 429", retry_after="30"), 4, "fresh", "cod")
    assert limited["error"]["retry_after"] == "30"


if __name__ == "__main__":
    result = audit_skill(ROOT)
    check_fixture()
    check_cli()
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
