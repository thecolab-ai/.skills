#!/usr/bin/env python3
"""Offline DPMC fixture and CLI contracts."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

SKILL = Path(__file__).resolve().parents[1]
ARGS = ["month", "2026-08"]


def invoke(page, code, *args):
    output = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[page]) as request, redirect_stdout(output):
        assert cli.main([*args, "--json"]) == code
    result = json.loads(output.getvalue())
    assert result["meta"]["retrieved_at"].endswith("Z")
    assert result["meta"]["publisher"] == cli.PUBLISHER
    if code == 2 and "matches" not in result["meta"]:
        request.assert_not_called()
    else:
        assert request.call_args.args[0].endswith("requests-august-2026")
    if code:
        assert result["error"]["code"] == code and result["results"] == []
    return result


def check_fixture():
    page = (SKILL / "tests/fixtures/month.html").read_text(encoding="utf-8")
    data = invoke(page, 0, *ARGS)
    assert data["meta"]["total_rows"] == 2 and not data["meta"]["partial"]
    assert data["meta"]["latest_data"] == "2026-11-26"
    first, second = data["results"]
    assert first["date_sent"] == "2026-08-04" and first["reference"] == "OIA-2026/27-0019"
    assert second["title"] == "Index of reference numbers for Cabinet material"
    assert [f["url"].split(".")[-1] for f in second["files"]] == ["pdf", "xlsx"]
    for query in ("oia-2026/27-0093", "CABINET"):
        assert invoke(page, 0, *ARGS, "--query", query)["results"] == [second]
    import re
    heading, *rows = re.findall(r"<tr\b.*?</tr>", page, re.S)
    empty_page = page
    for row in rows:
        empty_page = empty_page.replace(row, "", 1)
    # DPMC prints no notice in an empty table, so it cannot be told from one that failed.
    assert "does not say" in invoke(empty_page, 6, *ARGS)["error"]["message"]
    for old, new in (("</main>", "<p>The table could not be loaded.</p></main>"), ("</main>", "<div></main>"),
                     ("<main>", "<main hidden><p>Unavailable"), ("</html>", ""),
                     ("</main>", '<a href="/two"><span>Next</span></a></main>')):
        assert old in empty_page
        invoke(empty_page.replace(old, new, 1), 6, *ARGS)
    empty = invoke(page, 2, *ARGS, "--query", "OIA-0000/00-9999")
    assert "2026-08" in empty["error"]["message"] and not empty["meta"]["partial"]
    assert empty["results"] == [] and empty["meta"]["matches"] == 0
    for bad in (page.replace("4 Aug", "4 Jul"), page.replace("/sites/", "//example.invalid/", 1)):
        missing = invoke(bad, 6, *ARGS, "--query", first["reference"])
        assert missing["meta"]["partial"] and missing["meta"]["skipped_count"] == 1
        partial = invoke(bad, 0, *ARGS)
        assert partial["meta"]["partial"] and partial["results"] == [second]
        assert partial["meta"]["skipped"][0]["reference"] == first["reference"]
    for change in (("Title", "Summary"), ("</table>", ""), ("August", "May"),
                   ("26 November 2026", "26 November 2024"), ("</main>", 'rel="next"</main>'),
                   ("</main>", '<a href="/two"><span>Next</span></a></main>')):
        invoke(page.replace(*change), 6, *ARGS)
    for args in (["month", "2026-13"], ["month", "2999-01"], [*ARGS, "--query", " "], ["bad"]):
        invoke(page, 2, *args)
    invoke(cli.nzfetch.FetchError("timeout"), 5, *ARGS)
    invoke(cli.nzfetch.Blocked("403"), 4, *ARGS)
    limited = invoke(cli.nzfetch.RateLimited("429", retry_after="120"), 4, *ARGS)
    assert limited["error"]["retry_after"] == "120"


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert not cli.plain(" ’ ")
    check_fixture()
    audit = audit_skill(SKILL)
    print(json.dumps(audit))
    raise SystemExit(0 if audit["ok"] else 1)
