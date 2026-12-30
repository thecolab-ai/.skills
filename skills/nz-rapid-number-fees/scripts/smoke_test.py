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
            patch.object(cli, "fetch_text", return_value=page, side_effect=failure):
        clock.now.return_value = datetime(2027, 6, 30, tzinfo=cli.NZ)
        assert cli.main([council, "--json"]) == code
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"]
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def check_fixtures():
    for key, count in (("mackenzie", 2), ("far-north", 1), ("marlborough", 3)):
        page = (FIXTURES / (key + ".html")).read_text(encoding="utf-8")
        data = invoke(key, page)
        m, rows = data["meta"], data["results"]
        assert m["paging_complete"] and m["returned"] == m["total"] == len(rows) == count
        assert m["currency"] == "NZD" and "GST" in m["conditions"] and not m["partial"]
        for bad in ("", page[:-12], page + '<a rel="next">', page + page):
            invoke(key, bad, 6)
        if key == "far-north":
            assert rows[0]["fee_nzd"] == "$21" and "1 July 2025" in m["conditions"]
            assert m["latest_data"] == m["page_updated"] == "2026-07-01"
            for bad in (page.replace("2026", "2029"), page.replace("2025", "2024", 1),
                        page.replace("$21", "<s>$21</s>"), page.replace("no longer", "still"),
                        page.replace("$21", "$21 plus $10"), page.replace("$21", "")):
                invoke(key, bad, 6)
            continue
        if key == "mackenzie":
            assert "application and plate" in rows[0]["charge"] and m["latest_data"] == "2026/27"
            invoke(key, page.replace("2026/27", "2025/26"), 6)
        else:
            assert "latest_data" not in m and m["page_updated"] is None
            assert rows[-1]["fee_nzd"] == "free of charge" and "fifth RAPID" in rows[-1]["charge"]
            assert invoke(key, page.replace("fifth", "fourth"))["results"] == rows[:-1]
            qualifier = "This applies only to applications lodged before 1 April 2025."
            qualified = page.replace("fifth RAPID number.", "fifth RAPID number. " + qualifier)
            assert invoke(key, qualified)["results"][-1]["charge"].endswith(qualifier)
            invoke(key, page.replace("Service", "Old fee"), 6)
        invoke(key, page.replace("<table", "<table hidden"), 6)
        assert [x["fee_nzd"] for x in rows[:2]] == ["$21.00", "$12.00"]
        first, = re.findall(r"<tr>[^\n]*?\$21.00</td></tr>", page)
        for replacement in ("", first + first, first.replace("<tr>", "<tr hidden>"),
                            first.replace("$21.00", "<del>$21.00</del>"), first.replace("$21.00", "�"),
                            first.replace("</tr>", "<td>$45.00</td></tr>")):
            partial = invoke(key, page.replace(first, replacement))
            assert partial["results"] == rows[1:] and partial["meta"]["partial"]
            assert partial["meta"]["skipped_count"] == max(1, replacement.count("</tr>"))
            assert rows[0]["charge"] in partial["meta"]["skipped"][0]
    invoke("unknown", "", 2)
    invoke("marlborough", "", 4, cli.nzfetch.Blocked("405"))
    invoke("far-north", "", 5, cli.nzfetch.FetchError("timeout"))
    limited = invoke("mackenzie", "", 4, cli.nzfetch.RateLimited("429", retry_after="45"))
    assert limited["error"]["retry_after"] == "45"


def main():
    check_fixtures()
    print("[PASS] fixture fees, supply conditions, partial results and errors")
    result = cli.lookup(["mackenzie"])
    if result.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", result["error"]["message"])
        return 0
    assert "error" not in result and not result["meta"]["partial"], result
    assert result["meta"]["total"] == len(result["results"]) and result["results"]
    print("[PASS] live Mackenzie RAPID fees", result["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
