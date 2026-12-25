#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import audit_skill  # noqa: E402
from fixture_checks import check_fixtures  # noqa: E402


def main() -> int:
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        check_fixtures()
        from unittest.mock import patch
        from fixture_checks import FIXTURES, cli, run
        index = (FIXTURES / "index.html").read_text().replace(
            "</html>", f'<a href="{cli.INDEX}/Other">Exāmple</a></html>')
        page = (FIXTURES / "patrol.html").read_text()
        second = page.replace('class="example"', 'class="other"')
        report = {"shareId": "/app/discover/beaches/example", "towerStatus": [{"id": "01", "status": "Closed"}]}
        with patch.object(cli.nzfetch, "fetch_text", side_effect=[index, page, second]), \
                patch.object(cli.nzfetch, "fetch_json", return_value=[report]) as feed:
            matched = run("patrol", "Example")
        feed.assert_called_once()
        assert [r["beach"] for r in matched["results"]] == ["Example", "Exāmple"]
        assert matched["meta"]["returned"] == 2 and matched["meta"]["reported"] == 1
        assert matched["results"][1]["towers"][0]["reported_status"] is None
        result["checks"].extend(("provenance", "json_errors", "patrol_schedules", "partial_reports"))
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawkes Bay 2026-27") == plain("Hawke’s Bāy 2026–27")
    assert plain("Turkiye") == plain("Türkiye") and not plain(" ’ ")
    raise SystemExit(main())
