#!/usr/bin/env python3
"""Test table boundaries, fee units, malformed prices and failures."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import fixture


def check(pages, expected, *args):
    with patch.object(cli, "fetch_text", side_effect=pages) as fetch:
        with redirect_stdout(io.StringIO()) as output:
            assert cli.main([*args, "--json"]) == expected, output.getvalue()
        data = json.loads(output.getvalue())
        assert data["meta"]["retrieved_at"].endswith("Z") and fetch.call_count == len(pages)
        if expected:
            assert data["error"]["code"] == expected and not data["results"]
        return data


@patch.object(cli, "COUNTS", (2, 2, 3))
def checks():
    page = fixture()
    url = cli.URL
    alternate = url.removesuffix("/")
    for final, expected in ((alternate, 0), (url.rstrip("/") + "/other", 6)):
        reply = (page.encode(), "text/html", final)
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply):
            result = cli.lookup([])
        assert result.get("error", {}).get("code", 0) == expected, result

    check([], 2, "--centre", " ")
    miss = check([page], 2, "--item", "not here", "--centre", "one")
    assert "Pool admission prices" in miss["error"]["message"]
    assert check([page], 0, "--item", "10–visit pass")["meta"]["total"] == 2
    assert check([page], 0, "--item", "price per session")["results"] == check([page], 0, "--centre", "two")["results"]
    check([page], 2, "--centre", "other")
    check([page], 0, "--centre", "O’ne", "--item", "Admis’sion")
    result = check([page], 0, "--centre", "one", "--item", "admission")
    assert result["meta"]["total"] == 2 and result["meta"]["listed"] == 3
    assert result["meta"]["latest_data"] is None and result["meta"]["paging_complete"]
    assert result["results"][0]["table_note"] == "*Test conditions."
    assert result["results"][1]["prices"] == {"Casual": "Free", "10 visit pass": "-"}
    row = check([page], 0, "--centre", "two")["results"][0]
    assert row["prices"]["Price per session"] is None and len(row["warnings"]) == 2
    assert "$4..80" in row["warnings"][0] and row["table_note"] is None
    assert check([page], 0, "--item", "adult swim")["meta"]["total"] == 2
    for odd in (page.replace("$4.50", "<del>$4.50</del>"), page.replace("$4.50", ""),
                page.replace("<td>Adult Swim*</td>", "", 1), page.replace("reflow-header", "name", 1)):
        data = check([odd], 0)
        assert [r["entry"] for r in data["results"]] == ["Child", "Adult Swim*"]
        meta = data["meta"]
        assert meta["skipped_count"] == 1 and not meta["paging_complete"] and meta["listed"] == 3
        assert "Ōne Pool / Pool admission prices / " in meta["skipped"][0]
        assert "Skipped 1" in meta["warnings"][1]
        check([odd], 6, "--centre", "one", "--item", "adult swim")
    with patch.object(cli, "fetch_text", return_value=page.replace("$4.50", "")), redirect_stdout(io.StringIO()) as out:
        assert cli.main([]) == 0
    assert "Skipped 1" in out.getvalue() and "Ōne Pool / Pool admission prices / Adult Swim*" in out.getvalue()
    check([page.replace("<tbody>", "<tbody><del>").replace("</tbody>", "</del></tbody>")], 6)
    check([page.replace("*Test conditions.", "<del>*Test conditions.</del>")], 6)
    check([page.replace('</html>', '<a href="/prices?tab=casual&amp;page=2">2</a></html>')], 6)
    check([page.replace("<th>Casual", '<th scope="col">Casual')], 6)
    shifted = page.replace("<td>Child</td>", "<th>Family</th><td>Child</td>")
    assert check([shifted], 0)["meta"]["skipped"] == ["Ōne Pool / Pool admission prices / Child"]
    for bad in ("", page[:-35], page + page, page.replace("Two Pool", "Ōne Pool"),
                page.replace("Pool admission prices", "Unknown", 1), page.replace("Child", "Adult Swim*"),
                page.replace("Casual", "Unknown", 1),
                page.replace("reflow-header", "name"), page.replace("</html>", '<a rel = "alternate next">Next</a></html>')):
        check([bad], 6)
    check([cli.nzfetch.Blocked("403")], 4)
    check([cli.nzfetch.FetchError("timeout")], 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert check([limited], 4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].extend(["table headers", "fee units", "malformed fees", "outages"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
