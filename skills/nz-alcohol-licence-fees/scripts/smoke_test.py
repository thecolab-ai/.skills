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
            patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=failure):
        clock.now.return_value = datetime(2027, 6, 30, tzinfo=cli.NZ)
        assert cli.main([council, "--json"]) == code
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"]
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def check_fixtures():
    for key, name, count in (("horowhenua", "Horowhenua", 18), ("whangarei", "Whangārei", 16),
                             ("palmerston-north", "Palmerston North", 17)):
        page = (FIXTURES / (key + ".html")).read_text(encoding="utf-8")
        data = invoke(name, page)
        m, rows = data["meta"], data["results"]
        assert m["paging_complete"] and m["returned"] == m["total"] == len(rows) == count
        assert m["currency"] == "NZD" and m["latest_data"] == "2026/27" and not m["partial"]
        assert "application" in rows[0]["section"].lower() and rows[0]["fee_nzd"] == "$11.25"
        assert "annual" in rows[5]["section"].lower() and rows[5]["fee_nzd"] == "$16.25"
        special = [r for r in rows if r["section"].startswith("Special")]
        assert len(special) == 3 and special[2]["charge"].startswith("Class 3")
        manager, = [r for r in rows if "manager" in r["charge"].lower()]
        if key == "whangarei":
            assert manager["fee_nzd"] == "$26.25" and special[0]["fee_nzd"] == "$21.25"
            assert "bylaw" in rows[5]["section"] and "regulations" in m["conditions"]
            invoke(name, page.replace("alcohol annual fee.", "alcohol application fee."), 6)
        else:
            assert manager["fee_nzd"] == "$22.25" and "100" in m["special_conditions"]
            assert "anniversary" in rows[5]["section"] + m["conditions"]
            invoke(name, page.replace("similar", "different"), 6)
        partial = invoke(name, page.replace("$16.25", "pending"))["meta"]
        assert partial["partial"] and rows[5]["charge"] in partial["skipped"][0]
        assert partial["returned"] == count - 1
        missing = re.sub(r"<td[^>]*>(?:(?!</td>).)*?\$12\.25.*?</td>", "", page, count=1)
        for changed in (missing, page.replace("$12.25", "<del>$12.25</del>"),
                        page.replace("$12.25", "<s>$12.25</s>"),
                        page.replace("$12.25", '<span style="text-decoration:line-through">$12.25</span>')):
            result = invoke(name, changed)
            meta = result["meta"]
            assert meta["partial"] and meta["returned"] == count - 1 and meta["total"] == count
            assert meta["skipped"] == [rows[1]["section"] + " / " + rows[1]["charge"]]
            assert result["results"] == rows[:1] + rows[2:]
        for bad in ("", page[:-12], page.replace("2026", "2025"), page.replace("2026", "2027"),
                    page.replace("11.25", "11.25</td><td>12"), page.replace("Class 3", "Class 1"),
                    page + '<a rel="next">', page + page):
            invoke(name, bad, 6)
    invoke("unknown", "", 2)
    invoke("whangarei", "", 4, cli.nzfetch.Blocked("403"))
    invoke("horowhenua", "", 5, cli.nzfetch.FetchError("timeout"))
    limited = invoke("horowhenua", "", 4, cli.nzfetch.RateLimited("429", retry_after="45"))
    assert limited["error"]["retry_after"] == "45"


def main():
    check_fixtures()
    print("[PASS] fixture council tables, fee years and errors")
    result = cli.lookup(["whangarei"])
    if result.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", result["error"]["message"])
        return 0
    assert "error" not in result and not result["meta"]["partial"], result
    assert result["meta"]["total"] == len(result["results"]) and result["results"]
    print("[PASS] live Whangārei licence fees", result["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
