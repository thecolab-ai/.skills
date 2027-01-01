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
    with patch.object(cli, "fetch_text", side_effect=[page]), redirect_stdout(stream):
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
    assert check("--project", "26–xxx‑001")["results"] == [row]
    assert check("--panel", "xyz")["results"] == [row]
    check("--panel", "xy", code=2)
    assert check("--title", "Rain clouds")["results"][0]["panel"] is None
    old = PAGE.replace("2026", "2025").replace("26-XXX", "25-XXX").replace("ex GST", "exc GST")
    old = old.replace("14 December", "on 6 Whiringa-ā-rangi November")
    info = check("--title", "soil", year="2025", page=old)["meta"]
    assert info["latest_data"] == "2025-11-06" and not info["independent_total"]


def hostile():
    for args in (["--project", "26-XXX"], ["--organisation", " "], ["--title", "missing"]):
        check(*args, code=2)
    for url, code in ((cli.PAGES["2026"] + "/", 0), (cli.INDEX, 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(PAGE.encode(), "text/html", url)):
            assert cli.run(["2026", "--title", "soil"]).get("error", {}).get("code", 0) == code
    header = PAGE.split("</tr>")[0] + "</tr></tbody>" + PAGE.split("</tbody>")[1]
    check("--title", "soil", page=header, code=6)
    check("--title", "soil", page=PAGE.replace("<table>", "<!--<table>").replace("</table>", "</table>-->"), code=6)
    check("--title", "soil", page=PAGE.replace("</html>", "<a rel = next>Next</a></html>"), code=6)
    check("--title", "soil", code=2, year="2022")
    for bad in (PAGE.replace("<td>AI</td>", "", 1), PAGE.replace("Example B", "", 1)):
        partial = check("--title", "soil", page=bad)
        assert partial["meta"]["skipped"] == ["26-XXX-001 (table row 3)"]
        assert partial["meta"]["skipped_count"] == 1 and partial["meta"]["funding_total_checked"]
        assert partial["results"][0]["organisations"] == ["Example A", "Example B"]
    odd = check("--title", "Rain", page=PAGE.replace("</tbody>", "<tr></tr></tbody>"))
    assert odd["meta"]["skipped"] == ["26-XXX-002 (table row 6)"]
    # Losing a leading blank in a continuation shifts the investigator into column three.
    shifted_continuation = PAGE.replace("<td>&nbsp;</td>", "", 1)
    remaining = check("--title", "Rain", page=shifted_continuation)
    assert remaining["meta"]["total"] == 2 and remaining["meta"]["skipped_count"] == 2
    broken = PAGE.replace("$925,000", "unknown")
    partial = check("--title", "Rain", page=broken)
    assert partial["meta"]["skipped_count"] == 3 and not partial["meta"]["funding_total_checked"]
    assert partial["results"][0]["organisations"] == ["Example C"]
    check("--title", "soil", page=broken, code=6)
    # A bad project and its continuation must not extend the preceding project.
    continuation = PAGE.splitlines()[5].replace("Example B", "Extra")
    extra = PAGE.replace("26-XXX-002", "invalid").replace("</tbody>", continuation + "</tbody>")
    partial = check("--title", "soil", page=extra)
    assert "Extra" not in partial["results"][0]["organisations"]
    assert partial["meta"]["skipped_count"] == 2 and partial["meta"]["funding_total_checked"]
    # Never echo an arbitrary cell (for example a misplaced investigator) as a project ID.
    shifted = PAGE.replace("26-XXX-002", "Omitted")
    meta = check("--title", "soil", page=shifted)["meta"]
    assert meta["skipped"] == ["unidentified (table row 5)"], meta["skipped"]
    # A short project row without an amount still starts a new project in older rounds.
    short = shifted.replace("2026", "2025").replace("26-XXX", "25-XXX").replace("<td>$200,000</td>", "")
    meta = check("--title", "soil", year="2025", page=short)["meta"]
    assert meta["total"] == 2 and meta["skipped"] == ["unidentified (table row 5)"], meta
    for page in ("", PAGE[:-60], PAGE.replace("ex GST", "incl GST"), PAGE.replace("Panel", "Category"),
                 PAGE.replace("2026", "2025"), PAGE.replace("002", "001"), PAGE.replace("925,000", "950,000"),
                 PAGE.replace("2 projects", "3 projects"),
                 PAGE.replace("26-XXX-001", ""),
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
