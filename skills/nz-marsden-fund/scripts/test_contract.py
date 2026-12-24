#!/usr/bin/env python3
"""Check round selection, project grouping, money and incomplete awards offline."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
PAGE = (SKILL / "tests/fixtures/awards.html").read_text(encoding="utf-8")


def check(*args, year="2026", page=PAGE, code=0):
    stream = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[page]), redirect_stdout(stream):
        assert cli.main([year, *args, "--json"]) == code
    result = json.loads(stream.getvalue())
    assert result["meta"]["source_url"] and result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and not result["results"]
    return result


def fixtures():
    out = check("--organisation", "example B")
    meta = out["meta"]
    assert meta["paging_complete"] and meta["total"] == 2 and meta["matched"] == 1
    assert meta["latest_data"] == "2026-12-14" and meta["independent_total"]
    row, = out["results"]
    assert row["organisations"] == ["Example A", "Example B"] and row["funding_nzd_ex_gst"] == 925000
    assert row["title"] == "Soil & air" and "Omitted" not in str(out)
    assert check("--project", "26-xxx-001")["results"] == [row]
    assert check("--title", "Rain clouds")["results"][0]["panel"] is None
    old = PAGE.replace("2026", "2025").replace("26-XXX", "25-XXX").replace("ex GST", "exc GST")
    old = old.replace("14 December", "on 6 Whiringa-ā-rangi November")
    info = check("--title", "soil", year="2025", page=old)["meta"]
    assert info["latest_data"] == "2025-11-06" and not info["independent_total"]


def hostile():
    for args in (["--project", "26-XXX"], ["--organisation", " "], ["--title", "missing"]):
        check(*args, code=2)
    check("--title", "soil", code=2, year="2022")
    for page in ("", PAGE[:-60], PAGE.replace("ex GST", "incl GST"), PAGE.replace("Panel", "Category"),
                 PAGE.replace("2026", "2025"), PAGE.replace("002", "001"), PAGE.replace("925,000", "950,000"),
                 PAGE.replace("2 projects", "3 projects"), PAGE.replace("<td>AI</td>", "", 1),
                 PAGE.replace("26-XXX-001", ""), PAGE.replace("Example B", ""),
                 PAGE.replace("</html>", '<a rel="next">Next</a></html>')):
        check("--title", "soil", code=6, page=page)
    check("--title", "soil", code=4, page=cli.nzfetch.Blocked("403"))
    check("--title", "soil", code=5, page=cli.nzfetch.FetchError("timeout"))
    err = check("--title", "soil", code=4, page=cli.nzfetch.RateLimited("429", retry_after="30"))
    assert err["error"]["retry_after"] == "30"


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    fixtures()
    hostile()
    raise SystemExit(run_contract_test(SKILL))
