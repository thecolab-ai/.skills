#!/usr/bin/env python3
"""Check statewide and LLS tables and irregular dates, headings and percentages."""
from datetime import datetime
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]


def fixture_checks():
    data = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))
    page = data["nsw"]
    with patch.object(cli, "datetime", wraps=datetime) as clock, \
            patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        clock.now.return_value = datetime(2026, 12, 23)
        fetch.return_value = (page.encode(), "text/html", cli.ROOT)
        assert cli.run([])["error"]["code"] == 6
        fetch.return_value = (page.encode(), "text/html", cli.URL + "/")
        out = cli.run(["--json"])
        assert out["meta"]["latest_data"] == "2026-11-30" and not out["meta"]["partial"]
        assert out["meta"]["previous_date"] == "2026-10-31" and out["meta"]["retrieved_at"].endswith("Z")
        assert out["meta"]["total"] == len(out["results"]) == 5
        assert out["results"][2] == dict(category="Drought Affected", previous_pct=34.3, current_pct=26.4)
        assert out["results"][-1]["current_pct"] == 0.0
        assert cli.run(["--region", "unknown"])["error"]["code"] == 2
        fetch.return_value = (data["greater-sydney"].encode(), "text/html",
                              cli.ROOT + "monthly-regional-breakdown/greater-sydney-lls-region")
        out = cli.run(["--region", "Greáter–Sydney"])
        assert out["meta"]["latest_data"] == "2026-11" and out["meta"]["partial"]
        assert "100.6%" in out["meta"]["warnings"][0] and len(out["results"]) == 6
        assert out["meta"]["source_url"].endswith("/greater-sydney-lls-region")
        assert cli.run(["--region", "Hunter"])["error"]["code"] == 6
        fetch.return_value = (data["north-coast"].encode(), "text/html",
                              cli.ROOT + "monthly-regional-breakdown/north-coast-lls-region")
        out = cli.run(["--region", "north-coast"])
        assert out["meta"]["warnings"] and out["results"][2]["current_pct"] == 9.9
        for invalid in ("n/a", "<del>26.4%</del>", "<s>26.4%</s>", "<strike>26.4%</strike>",
                        '<span style="text-decoration: line-through">26.4%</span>'):
            fetch.return_value = (page.replace("26.4%", invalid).encode(), "text/html", cli.URL)
            out = cli.run([])
            assert out["meta"]["partial"] and out["results"][2]["current_pct"] is None
            assert out["results"][2]["previous_pct"] == 34.3
            assert out["meta"]["warnings"] == ["2026-11-30 Drought Affected percentage unknown"]
        struck = page.replace("<td>26.4%", '<td style="text-decoration-line:line-through;">26.4%')
        fetch.return_value = (struck.encode(), "text/html", cli.URL)
        assert cli.run([])["results"][2]["current_pct"] is None
        struck_row = page.replace("<tr><td>Recovering", '<tr style="text-decoration:line-through"><td>Recovering')
        fetch.return_value = (struck_row.encode(), "text/html", cli.URL)
        out = cli.run([])
        assert out["meta"]["partial"] and out["meta"]["skipped_count"] == 1
        assert all(r["category"] != "Recovering" for r in out["results"])
        for bad in (page.replace("30 November 2026", "31 December 9999"),
                    page.replace("<tr><th>", '<tr style="text-decoration: line-through"><th>')):
            fetch.return_value = (bad.encode(), "text/html", cli.URL)
            assert cli.run([])["error"]["code"] == 6
        fetch.return_value = (page.replace("2026", "2024").encode(), "text/html", cli.URL)
        assert "92 days" in cli.run([])["meta"]["warnings"][0]
        for bad in ("", page[:-35], page + page, page.replace("2026", "2027"),
                    page.replace("CDI Category", "Rain"), page.replace("<td>", "<th>"),
                    page.replace("31 October", "30 October"), page.replace("November", "September")):
            fetch.return_value = (bad.encode(), "text/html", cli.URL)
            assert cli.run([])["error"]["code"] == 6
        fetch.return_value = (page.encode(), "text/html", cli.URL)
        assert cli.run(["--region", "New South Wales"])["results"][0]["current_pct"] == 51.6
        for alias in ("“Grēater–Sydney” LLS", "Greater Sydney Local Land Services", "Greater Sydney LLS region"):
            fetch.return_value = (data["greater-sydney"].encode(), "text/html",
                                  cli.ROOT + "monthly-regional-breakdown/greater-sydney-lls-region")
            assert cli.run(["--region", alias])["meta"]["region"] == "greater-sydney"
        for old, new, n in [("<td>19.9%</td>", "", 1), ("Recovering", "Drought", 2),
                            ("Recovering", "Unclear", 1)]:
            fetch.return_value = (page.replace(old, new).encode(), "text/html", cli.URL)
            out = cli.run([])
            meta = out["meta"]
            assert meta["partial"] and meta["skipped_count"] == n and "row 2" in meta["skipped"][0]
            assert len(out["results"]) == 5 - n and out["results"][-1]["current_pct"] == 0
            assert not any("sum to" in message for message in meta["warnings"])
        mixed = page.replace("<td>19.9%</td>", "").replace("26.4%", "?")
        fetch.return_value = (mixed.encode(), "text/html", cli.URL)
        out = cli.run([])
        assert out["meta"]["partial"] and out["meta"]["skipped_count"] == 1
        assert out["results"][1]["current_pct"] is None
        missing = page.replace("<tr><td>Recovering</td><td>15.7%</td><td>19.9%</td></tr>", "")
        fetch.return_value = (missing.encode(), "text/html", cli.URL)
        out = cli.run(["--region", "statewide"])
        assert out["meta"]["partial"] and out["meta"]["warnings"] == ["Missing categories: Recovering"]
        variant = page.replace("Non-Drought", "Non–Drought").replace("CDI Category", "NSW–CDI Category")
        fetch.return_value = (variant.encode(), "text/html", cli.URL)
        assert cli.run([])["results"][0]["category"] == "Non–Drought"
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
