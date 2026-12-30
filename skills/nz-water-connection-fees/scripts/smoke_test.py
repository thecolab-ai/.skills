#!/usr/bin/env python3
"""Offline council schedule checks and one live lookup."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
import re
from pathlib import Path
from unittest.mock import patch

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"


def invoke(council, page, code=0, failure=None, redirect=""):
    def fetch(url, **kwargs):
        if failure:
            raise failure
        return page.encode(), "text/html", url + redirect

    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch):
        clock.now.return_value = datetime(2027, 6, 30, tzinfo=cli.NZ)
        assert cli.main([council, "--json"]) == code
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"]
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def check_fixtures():
    for key, count in (("otorohanga", 24), ("mackenzie", 12)):
        page = (FIXTURES / (key + ".html")).read_text(encoding="utf-8")
        name = "Ōtorohanga" if key == "otorohanga" else key
        invoke(name, page, redirect="/")
        invoke(name, page, 6, redirect="/archive")
        invoke(name, page.replace("</html>", '<link rel="alternate next"></html>'), 6)
        data = invoke(name, page)
        if key == "otorohanga":
            assert invoke("O\u0304torohanga", page)["results"] == data["results"]
        m, rows = data["meta"], data["results"]
        assert m["returned"] == m["total"] == len(rows) == count and m["paging_complete"]
        assert m["latest_data"] == "2026/27" and "GST" in m["conditions"] and not m["partial"]
        assert rows[0]["fee_nzd"] == "$12.00"
        if key == "otorohanga":
            assert "contractors" in rows[0]["conditions"] and rows[2]["area"].startswith("Outside")
            assert rows[5]["service"] == "Stormwater" and rows[6]["fee_nzd"].startswith("Fixed price")
            assert rows[14]["area"] == "Within Kāwhia Community" and rows[14]["fee_nzd"] == "Quote"
            assert "Stock Only" in rows[18]["area"] and "approval" in rows[18]["conditions"]
            assert rows[-1]["fee_nzd"] == "$30.00" and m["page_updated"] is None
            for phrase in ("1 July 2026", "30 June 2027", "Stock Only", "other approved contractors",
                           "Within Kāwhia Community", "Taking Water from a Fire Hydrant"):
                invoke(name, page.replace(phrase, ""), 6)
            assert invoke(name, page.replace("5m of", "m of"))["meta"]["skipped_count"] == 2
        else:
            assert m["page_updated"] == "2026-09-10" and rows[0]["service"] == "Wastewater Supply"
            assert rows[4]["fee_nzd"] == "$2,500.00 + reinstatement" and rows[5]["fee_nzd"] == "Actual Cost +10%"
            assert rows[6]["charge"].startswith("Re-allocation")
            for phrase in (" + reinstatement", "+10%"):
                assert invoke(name, page.replace(phrase, "", 1))["meta"]["skipped_count"] == 1
            invoke(name, page.replace("2026-09-10", "2027-07-01"), 6)
            invoke(name, page.replace("2026/27", "2025/26", 1), 6)
        first = next(r for r in re.findall(cli.ROW, page, re.S) if "$12.00" in r)
        for replacement in ("", first.replace("<tr>", "<tr hidden>"), first.replace("<td>$12.00</td>", ""),
                            first.replace("$12.00", "<del>$12.00</del>"), first.replace("$12.00", "TBC"),
                            first.replace("$12.00", '<span style="display:none">$12.00</span>')):
            changed = invoke(name, page.replace(first, replacement, 1))
            assert changed["meta"]["partial"] and changed["meta"]["skipped_count"] == 1
            assert changed["results"] == rows[1:]
        duplicate = invoke(name, page.replace(first, first + first, 1))
        assert duplicate["meta"]["skipped_count"] == 2 and duplicate["results"] == rows[1:]
        for bad in ("", page[:-10], page + page, page.replace("<table>", "<table hidden>", 1),
                    page.replace("<th>", "<th>Changed", 1), page + '<a rel="next">'):
            invoke(name, bad, 6)
    invoke("unknown", "", 2)
    invoke("otorohanga", "", 4, cli.nzfetch.Blocked("403"))
    invoke("mackenzie", "", 5, cli.nzfetch.FetchError("timeout"))
    limited = invoke("mackenzie", "", 4, cli.nzfetch.RateLimited("429", retry_after="45"))
    assert limited["error"]["retry_after"] == "45"


def main():
    check_fixtures()
    print("[PASS] fixture connection fees, terms, periods and errors")
    result = cli.lookup(["mackenzie"])
    if result.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", result["error"]["message"])
        return 0
    assert "error" not in result and result["results"] and not result["meta"]["partial"], result
    assert result["meta"]["total"] == len(result["results"])
    print("[PASS] live Mackenzie connection fees", result["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
