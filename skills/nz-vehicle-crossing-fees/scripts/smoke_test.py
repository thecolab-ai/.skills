#!/usr/bin/env python3
"""Offline council schedule checks and one live lookup."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
import unicodedata
from unittest.mock import patch

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"


def invoke(council, page, code=0, failure=None, redirect=None):
    def reply(url, **kwargs):
        return page.encode(), "text/html", redirect or url.rstrip("/") + "/"
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=failure or reply):
        clock.now.return_value = datetime(2027, 6, 30, tzinfo=cli.NZ)
        assert cli.main([council, "--json"]) == code
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"]
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def check_fixtures():
    for key, count in (("waitaki", 2), ("palmerston-north", 3), ("manawatu", 1), ("mackenzie", 1), ("kapiti", 1)):
        page = (FIXTURES / (key + ".html")).read_text(encoding="utf-8")
        name = {"kapiti": "Kāpiti Coast", "manawatu": "Manawatū", "palmerston-north": "Palmerston North"}.get(key, key)
        invoke(name, page.replace("</html>", '<a href="/more" REL = "nofollow NEXT">More</a></html>'), 6)
        data = invoke(name, page)
        if not name.isascii():
            assert invoke(unicodedata.normalize("NFD", name), page)["results"] == data["results"]
        invoke(name, page, 6, redirect=cli.SOURCES[key][1] + "/archive")
        m, rows = data["meta"], data["results"]
        assert m["paging_complete"] and m["returned"] == m["total"] == len(rows) == count
        assert m["currency"] == "NZD" and m["latest_data"] == "2026/27" and not m["partial"]
        assert rows[0]["fee_nzd"] == "$15.25"
        if key == "waitaki":
            assert "2 years" in rows[1]["basis"] and "30%" in rows[1]["fee_nzd"]
            invoke(name, page.replace("Basis for charge", "Unit"), 6)
        elif key == "palmerston-north":
            assert rows[1]["charge"].startswith("T2 New") and rows[2]["basis"] == "Fee per inspection"
            assert invoke(name, page.replace("T3", "T2"))["results"] == rows[:1]
        elif key == "kapiti":
            assert "upgrade" in rows[0]["basis"] and m["page_updated"] == "2026-06-30"
        elif key == "manawatu":
            assert "Corridor Access" in rows[0]["charge"]
        else:
            assert m["page_updated"] == "2022-11-21" and "predate" in m["conditions"]
        if count > 1:
            changes = [
                ("<td>Application fee</td>", "", 0),
                ("<td>$15.25</td>", "", 0),
                ("Vehicle crossing bond", "Crossing bond", 1),
                ("Refundable bond", "Bond", 1),
            ] if key == "waitaki" else [
                ("New vehicle crossing</td> <td>$15.25</td>", "New vehicle crossing</td>", 1),
                ("New vehicle crossing", "New crossing", 1),
                ("<td>&nbsp;T2</td>", "", 1),
                ("T3", "T4", 2),
            ]
            for before, after, index in changes:
                result = invoke(name, page.replace(before, after))
                assert result["meta"]["partial"] and result["meta"]["skipped"] == [rows[index]["charge"]]
                assert result["results"] == rows[:index] + rows[index+1:]
        broken = page.replace("15.25", "pending", 1)
        if count > 1:
            partial = invoke(name, broken)["meta"]
            assert partial["partial"] and partial["skipped"] == [rows[0]["charge"]]
            assert partial["returned"] == count - 1
        else:
            invoke(name, broken, 6)
        if count == 1:
            invoke(name, page.replace("15.25", "15.25</td><td>12"), 6)
        for bad in ("", page[:-12], page.replace("2026", "2025"), page.replace("2026", "2027"),
                    page + '<a rel="next">', page + page):
            invoke(name, bad, 6)
    invoke("unknown", "", 2)
    invoke("kapiti", "", 4, cli.nzfetch.Blocked("403"))
    invoke("manawatu", "", 5, cli.nzfetch.FetchError("timeout"))
    limited = invoke("waitaki", "", 4, cli.nzfetch.RateLimited("429", retry_after="45"))
    assert limited["error"]["retry_after"] == "45"


def main():
    check_fixtures()
    print("[PASS] fixture council tables, fee years and errors")
    result = cli.lookup(["waitaki"])
    if result.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", result["error"]["message"])
        return 0
    assert "error" not in result and not result["meta"]["partial"], result
    assert result["meta"]["total"] == len(result["results"]) and result["results"]
    print("[PASS] live Waitaki crossing fees", result["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
