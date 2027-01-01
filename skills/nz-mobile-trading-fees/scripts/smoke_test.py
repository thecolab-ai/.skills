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


def invoke(council, page, code=0, failure=None):
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli, "fetch", return_value=page, side_effect=failure):
        clock.now.return_value = datetime(2027, 6, 30, tzinfo=cli.NZ)
        assert cli.main([council, "--json"]) == code
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"]
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def check_fixtures():
    for key, count in (("timaru", 4), ("otorohanga", 3), ("mackenzie", 5)):
        page = (FIXTURES / (key + ".html")).read_text(encoding="utf-8")
        name = "Ōtorohanga" if key == "otorohanga" else key
        data = invoke(name, page)
        m, rows = data["meta"], data["results"]
        assert m["paging_complete"] and m["returned"] == m["total"] == len(rows) == count
        assert m["currency"] == "NZD" and m["latest_data"] == "2026/27" and not m["partial"]
        assert rows[0]["fee_nzd"] == "$15.25" and "GST" in m["conditions"]
        if key == "timaru":
            assert "first unit" in rows[1]["fee_nzd"] and "25%" in rows[1]["fee_nzd"]
            assert "Hawkers" in rows[-1]["charge"] and m["page_updated"] == "2026-07-01"
            assert invoke(name, page.replace("25%", ""))["meta"]["skipped_count"] == 1
            invoke(name, page.replace("Street Dining Areas", "Lost boundary"), 6)
            monthly, = re.findall(r"<tr><td>Monthly.*?</tr>", page)
            old = monthly.replace("$15.25", "$999.00")
            commented = invoke(name, page.replace(monthly, f"<!-- {old} -->"))
            assert commented["results"] == rows[:2] + rows[3:]
            assert invoke(name, page.replace(monthly, f"<!-- {old} -->" + monthly))["results"] == rows
            assert invoke(name, page.replace("$15.25", "<!-- $999.00 -->$15.25"))["results"] == rows
            for hidden in ('<table hidden', '<table style="display:none"', '<tbody hidden'):
                invoke(name, page.replace(hidden.split()[0], hidden, 1), 6)
            heading = monthly.replace("<td>", '<th scope="row">', 1).replace("</td>", "</th>", 1)
            assert invoke(name, page.replace(monthly, heading))["results"] == rows
            for replacement in (monthly.replace("<tr>", "<tr style='text-decoration:line-through'>"),
                                monthly.replace("<tr>", "<tr hidden>"),
                                monthly.replace("</tr>", "<td></td></tr>"),
                                monthly + monthly.replace("$15.25", "$21.50")):
                partial = invoke(name, page.replace(monthly, replacement))
                assert partial["results"] == rows[:2] + rows[3:]
                assert partial["meta"]["partial"]
                assert partial["meta"]["skipped_count"] == replacement.count("</tr>")
                assert all("Monthly" in skip for skip in partial["meta"]["skipped"])
        elif key == "otorohanga":
            assert "per site" in rows[0]["charge"] and "3 months per location" in rows[1]["charge"]
            assert "One Day" in rows[2]["charge"] and m["page_updated"] is None
            for damage in ("&#xfffd;", "&#65533;", "&#0;", "\ufffd"):
                damaged = invoke(name, page.replace("food trucks", damage + " trucks", 1))
                assert damaged["results"] == rows[1:]
                assert damaged["meta"]["partial"] and damaged["meta"]["skipped_count"] == 1
            invoke(name, page.replace("Fee (incl GST)", "Old fee"), 6)
            assert invoke(name, page.replace("3 months", "months"))["results"] == rows[:1] + rows[2:]
        else:
            assert "first hour" in rows[1]["charge"] and "30 minutes" in rows[2]["charge"]
            assert "Environmental Health" == rows[-1]["section"] and "25%" in rows[-1]["fee_nzd"]
            assert invoke(name, page.replace("25%", "20%", 1))["results"] == rows[:-1]
            invoke(name, page.replace("Fees 2026/27", "Old fee", 1), 6)
        missing = re.sub(r"<td\b[^>]*>\s*\$15\.25\s*</td>", "", page, count=1)
        for changed in (missing, page.replace("$15.25", "<del>$15.25</del>", 1),
                        page.replace("$15.25", "pending", 1)):
            data = invoke(name, changed)
            assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
            assert data["meta"]["skipped"][0].endswith(rows[3 if key == "mackenzie" else 0]["charge"])
            assert data["results"] == (rows[:3] + rows[4:] if key == "mackenzie" else rows[1:])
        for bad in ("", page[:-12], page.replace("2026", "2025"), page.replace("2026", "2027"),
                    page.replace("15.25", "15.25</td><td>12"), page + '<a rel="next">', page + page):
            invoke(name, bad, 6)
    invoke("unknown", "", 2)
    invoke("timaru", "", 4, cli.nzfetch.Blocked("403"))
    invoke("otorohanga", "", 5, cli.nzfetch.FetchError("timeout"))
    limited = invoke("mackenzie", "", 4, cli.nzfetch.RateLimited("429", retry_after="45"))
    assert limited["error"]["retry_after"] == "45"


def main():
    check_fixtures()
    print("[PASS] fixture permit tables, fee years and errors")
    result = cli.lookup(["timaru"])
    if result.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", result["error"]["message"])
        return 0
    assert "error" not in result and not result["meta"]["partial"], result
    assert result["meta"]["total"] == len(result["results"]) and result["results"]
    print("[PASS] live Timaru mobile trading fees", result["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
