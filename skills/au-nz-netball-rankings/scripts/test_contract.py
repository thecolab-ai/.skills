#!/usr/bin/env python3
"""Check team selection and ranking table integrity offline."""
from datetime import datetime, timezone
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())["html"]
NOW = datetime(2026, 8, 3, tzinfo=timezone.utc)


def checks():
    with patch.object(cli.nzfetch, "fetch_text") as fetch:
        def query(team="Example B", page=PAGE, now=NOW):
            fetch.return_value = page
            return cli.lookup(["--team", team, "--json"], now)

        out = query(" example    A ")
        assert out["meta"]["latest_data"] == "2026-08-02T23:59:00+00:00"
        assert out["meta"]["total"] == 3 and not out["meta"]["partial"]
        assert out["results"] == [dict(rank=1, team="Example A", matches_played=15,
                                       weighted_matches=10, points=1210, rating=121)]
        for team in ("Example B", "Example C"):
            row, = query(team)["results"]
            assert row["points"] == row["rating"] == 0 and row["rank"] == 2
        for term in (" ", "Example"):
            assert query(term)["error"]["code"] == 2
        for old, new in [("Rating", "Other"), ("</table>", ""), ("Points:", ""),
                         ("<table", '<table data-paging="true"'), ("GMT", "BST")]:
            assert query(page=PAGE.replace(old, new))["error"]["code"] == 6
        for link in ("<link href='?page=2' rel=next>", '<a href="?page=2"><span>Next</span></a>'):
            assert query(page=PAGE.replace("</html>", link + "</html>"))["error"]["code"] == 6
        assert query(page=PAGE.replace("</html>", ""))["error"]["code"] == 6
        assert query(now=NOW.replace(year=2025))["error"]["code"] == 6
        assert "120 days" in query("Éxample-B", now=NOW.replace(year=2027))["meta"]["warning"]
        for old, new in [("1,210", "12,10"), ("15", ""), ("121</td>", "<del>121</del></td>"),
                         ("<tbody><tr>", "<tbody><tr hidden>")]:
            broken = PAGE.replace(old, new)
            meta = query(page=broken)["meta"]
            assert meta["partial"] and meta["skipped_count"] == 1 and meta["skipped"][0]["row"] == 1
            assert query("Example A", broken)["error"]["code"] == 6
        assert query(page=PAGE.replace("Example A", "Example C"))["meta"]["skipped_count"] == 2
        fetch.return_value = PAGE.replace("Example A", "Australia").replace("Example B", "New Zealand")
        assert len(cli.lookup([], NOW)["results"]) == 2
        for failure, code in [(cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("503"), 5),
                              (cli.nzfetch.RateLimited("429", retry_after="25"), 4)]:
            fetch.side_effect = failure
            error = query()["error"]
            assert error["code"] == code
            if failure.retry_after:
                assert error["retry_after"] == "25"


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert not cli.plain(" ’ ")
    report = audit_skill(ROOT)
    checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
