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
    for key, count in (("otorohanga", 34), ("waitaki", 29)):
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
            assert rows[4]["section"] == "Standard Card" and "Free fiction" in rows[4]["conditions"]
            assert rows[-1]["fee_nzd"] == "Free" and rows[-1]["section"] == "Makerspace"
            for phrase in ("replacement cost", "3 months", "Standard Card", "Free fiction"):
                invoke(name, page.replace(phrase, ""), 6)
        else:
            assert rows[16]["activity"] == "Overdues" and rows[17]["fee_nzd"] == "Variable"
            assert rows[-1]["fee_nzd"].endswith("printing charge")
            for phrase in ("charges from the lending library", " - $9.00", " per gram and $3.00 printing charge"):
                assert invoke(name, page.replace(phrase, "", 1))["meta"]["skipped_count"] == 1
            invoke(name, page.replace("2026/27", "2024/25"), 6)
            lost = re.sub(r'<tr><td rowspan="7">.*?</tr>', "", page)
            assert invoke(name, lost)["results"] == rows[:10] + rows[17:]
        invoke(name, page.replace("1 July 2026", "1 July 2025"), 6)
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
    invoke("waitaki", "", 5, cli.nzfetch.FetchError("timeout"))
    limited = invoke("waitaki", "", 4, cli.nzfetch.RateLimited("429", retry_after="45"))
    assert limited["error"]["retry_after"] == "45"


def main():
    check_fixtures()
    print("[PASS] fixture library fees, terms, periods and errors")
    result = cli.lookup(["waitaki"])
    if result.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", result["error"]["message"])
        return 0
    assert "error" not in result and result["results"] and not result["meta"]["partial"], result
    assert result["meta"]["total"] == len(result["results"])
    print("[PASS] live Waitaki library fees", result["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
