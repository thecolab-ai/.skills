#!/usr/bin/env python3
"""Offline checks for the River Murray ferry notices."""
from contextlib import redirect_stdout
import io
import json
from unittest.mock import patch

import cli
from contract_test import run_contract_test
from smoke_test import NOW, PAGE, SKILL, fixture


def invoke(*args, page=PAGE, failure=None, code=0):
    with patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=failure), redirect_stdout(io.StringIO()) as out:
        assert cli.main([*args, "--json"]) == code
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"]
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def checks():
    fixture()
    data = invoke("--crossing", "MANNUM")
    assert data["meta"]["returned"] == 2 and data["meta"]["total_crossings"] == 12
    assert data["meta"]["source_url"] in data["meta"]["attribution"]
    assert data["results"][1]["crossing"] == "Mannum #2 upstream"
    assert "unknown" in data["meta"]["note"]
    winter = PAGE.replace("2.49 pm, 3 December 2026", "12:04 am, 3 June 2020")
    assert cli.parse_page(winter, NOW)[0] == "2020-06-03T00:04:00+09:30"
    assert "unknown" in invoke(page=winter)["meta"]["note"]
    invoke("--crossing", "zzz", code=2)
    invoke("--crossing", "   ", code=2)
    for bad in ("", PAGE[:-30], PAGE.replace("2026", "2099"), PAGE.replace("Last updated", "Archived"),
                PAGE.replace("Lyrup", "Cadell"), PAGE.replace("Operational status", "Time"),
                PAGE.replace("Below lock 1", "Other"), PAGE.replace("Currently operational", "", 1),
                PAGE.replace("</td>", "", 1), PAGE.replace("<tr>", "", 1)):
        invoke(page=bad, code=6)
    invoke(failure=cli.nzfetch.Blocked("403"), code=4)
    invoke(failure=cli.nzfetch.FetchError("timeout"), code=5)
    limited = invoke(failure=cli.nzfetch.RateLimited("429", retry_after="20"), code=4)
    assert limited["error"]["retry_after"] == "20"


if __name__ == "__main__":
    checks()
    raise SystemExit(run_contract_test(SKILL))
