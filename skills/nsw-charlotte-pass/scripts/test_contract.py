#!/usr/bin/env python3
"""Check lift associations, stale data and table failures."""
from datetime import date
import json
from pathlib import Path
from unittest.mock import patch
import cli
from smoke_test import DOC, check_fixture
from contract_test import audit_skill


def invoke(*args, expected=0, doc=DOC, failure=None):
    with patch.object(cli.nzfetch, "fetch_text", return_value=doc, side_effect=failure):
        result = cli.lookup(list(args), today=date(2026, 12, 23))
    assert result.get("error", {}).get("code", 0) == expected, result
    assert bool(result["results"]) == (expected == 0)
    assert result["meta"]["source_url"] and result["meta"]["retrieved_at"].endswith("Z")
    return result


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawkes Bay 2026-27") == plain("Hawke’s Bāy 2026–27")
    assert plain("Turkiye") == plain("Türkiye") and not plain(" ’ ")
    report = audit_skill(Path(__file__).resolve().parents[1])
    assert report["ok"], report
    check_fixture()
    out = invoke("--run", "STARTER", "--json")
    assert out["meta"]["total_run_rows"] == 3 and out["meta"]["returned_run_rows"] == 2
    assert out["meta"]["current_operations"] is None and out["meta"]["warnings"]
    row, = invoke("--lift", "basin", "--run", "lane")["results"]
    assert row["runs"][0]["groomed_label"] == "❌" and row["runs"][0]["rating"] == "Beginner"
    for args in (["--run", "missing"], ["--lift", " "], ["--lift", "kosi", "--run", "lane"]):
        invoke(*args, expected=2)
    for old, new in (("2026", "2099"), ("</html>", ""),
                     ("</html>", "<link href='?page=2' rel=next></html>"),
                     ("</html>", "<a href='?page=2'>Next</a></html>"), ("Run Status", "Status"),
                     ("dvmd_tm_col_4", "dvmd_tm_col_5"), ("dvmd_tm_row_last", ""),
                     ("CLOSED<br>", "<br>"), ("Basin Poma:", "Carpet:"), ("et_pb_tab_1", "et_pb_tab_0")):
        assert old in DOC
        invoke(expected=6, doc=DOC.replace(old, new, 1))
    out = invoke(doc=DOC.replace("<p>0</p>", "<p>1</p>"))
    assert any("count" in w for w in out["meta"]["warnings"])
    invoke(expected=4, failure=cli.nzfetch.Blocked("blocked"))
    invoke(expected=5, failure=cli.nzfetch.FetchError("unavailable"))
    rate = invoke(expected=4, failure=cli.nzfetch.RateLimited("429", retry_after="25"))
    assert rate["error"]["retry_after"] == "25"
    print(json.dumps(report))
