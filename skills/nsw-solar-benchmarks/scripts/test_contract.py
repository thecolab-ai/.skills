#!/usr/bin/env python3
"""Check dates, unusual range formats, conflicting units and source failures."""
from datetime import datetime
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]


def fixture_checks():
    fixture = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
    rows = fixture["rows"]
    page = fixture["intro"] + "".join(rows) + fixture["end"]

    def query(year):
        return cli.run(["--year", year, "--json"])

    with patch.object(cli, "datetime", wraps=datetime) as clock, \
            patch.object(cli.nzfetch, "fetch_text", return_value=page) as fetch:
        clock.now.return_value = datetime(2026, 12, 23)
        out = cli.run(["--json"])
        meta = out["meta"]
        assert meta["retrieved_at"].endswith("Z") and meta["latest_data"] == "2026-27"
        assert meta["total"] == len(out["results"]) == 9 and meta["paging_complete"]
        assert meta["partial"] and not meta["skipped"] and not meta["stale"]
        current, = query("2026-27")["results"]
        assert current["unit_source"] == "summary" and current["unit_warning"]
        assert current["period"] == "current" and current["published_range"].endswith("c/kW")
        assert [current["lower"], current["upper"], current["unit"]] == ["3.4", "6.5", "c/kWh"]
        assert query("2021-22")["results"][0]["upper"] == "5.5"
        assert query("2020-21")["results"][0]["lower"] == "6.0"
        assert not query("2018-19")["meta"]["partial"]
        for term in ("2017-18", "2020", "2026-28", ""):
            assert query(term)["error"]["code"] == 2
        clock.now.return_value = datetime(2027, 7, 1)
        assert cli.run([])["meta"]["stale"]
        clock.now.return_value = datetime(2026, 6, 30)
        assert query("2026-27")["results"][0]["period"] == "future"
        for changed in (page.replace("3.4", "3.5", 1), page.replace("c/kWh", "c/kW", 1),
                        page.replace(rows[1], ""), page.replace(rows[1], rows[1]*2)):
            fetch.return_value = changed
            assert query("2026-27")["error"]["code"] == 6 and len(cli.run([])["results"]) == 8
        for opening, closing in (("<p hidden>", "</p>"), ("<p><del>", "</del></p>"),
                                 ("<div hidden><p>", "</p></div>"),
                                 ('<p><span style="text-decoration:line-through">', "</span></p>")):
            fetch.return_value = page.replace("<p>", opening).replace("</p>", closing)
            remaining = cli.run([])
            assert remaining["meta"]["summary_year"] is None, opening
            assert remaining["meta"]["partial"] and len(remaining["results"]) == 8
            assert remaining["meta"]["skipped"][0]["reason"] == "Unconfirmed table unit"
            assert query("2026-27")["error"]["code"] == 6
        for bad in ("?", "&#xfffd;", "<del>4.8</del>", "<span hidden>4.8</span>", "9.9"):
            fetch.return_value = page.replace("4.8", bad)
            meta = cli.run([])["meta"]
            assert meta["skipped_count"] == 1 and meta["missing_years"] == ["2025-26"]
        for bad in ("", page[:-10], page.replace("Year", "Date"),
                    page.replace("<html>", '<html><a rel="next">Next</a>'),
                    page.replace("<html>", '<html><a href="?p=2">Next</a>')):
            fetch.return_value = bad
            assert cli.run([])["error"]["code"] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
        assert cli.run([])["error"]["retry_after"] == "60"
        fetch.side_effect = cli.nzfetch.Blocked("403")
        assert cli.run([])["error"]["code"] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert cli.run([])["error"]["code"] == 5


if __name__ == "__main__":
    from contract_test import audit_skill
    report = audit_skill(ROOT)
    fixture_checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
