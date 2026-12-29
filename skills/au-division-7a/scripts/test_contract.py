#!/usr/bin/env python3
"""Offline repository and Division 7A contracts."""
import json
import sys
from pathlib import Path
from unittest.mock import patch

from smoke_test import fixtures

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    import cli
    from datetime import date
    page = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())["page"]
    paged = page.replace("</html>", f'<a href="{cli.URL}?page=2">Next</a></html>')
    with patch.object(cli, "fetch_text", return_value=paged):
        assert cli.lookup([])["error"]["code"] == 6
    with patch.object(cli, "fetch_text", return_value=page):
        assert cli.lookup(["2027"])["results"][0]["year_end"] == "2027-06-30"
        for year in ("2026–27", "2026-27", "2026/2027", "FY 2026–27"):
            assert cli.lookup([year])["results"] == cli.lookup(["2027"])["results"]
        for year in ("2026–28", "2027/26", "2025 26", "2026-1927"):
            assert cli.lookup([year])["error"]["code"] == 2
    today = date(2026, 7, 1)
    for bad in (page.replace("6&nbsp;June 2025", "-6&nbsp;June 2025"),
                page.replace("8.37%", '<span style="display:none">8.37%</span>'),
                page.replace("8.37%", "<span hidden>8.37%</span>")):
        rows, fields = cli.parse(bad, today, None)
        assert len(rows) == 5 and fields["skipped_years"] == [2026]
        with patch.object(cli, "fetch_text", return_value=bad):
            assert cli.lookup(["2025–26"])["error"]["code"] == 6
    curly = page.replace("'Indicator Lending Rates -", "‘Indicātor Lending Rates –").replace("rate'", "rate’")
    assert "‘Indicātor" in cli.parse(curly, today, 2026)[0][0]["ato_reference"]
    assert cli.parse(page.replace("&ndash;", "—"), today, 2027)[0][0]["year_end"] == "2027-06-30"
    for bad in (page.replace("2026</p> </th>", "unknown</p> </th>"),
                page.replace("Bank variable housing", "Other", 2).replace("Other", "Bank variable housing", 1)):
        rows, fields = cli.parse(bad, today, None)
        assert len(rows) == 5 and fields["skipped_years"] == [2026] and fields["skipped"] == 1
        with patch.object(cli, "fetch_text", return_value=bad):
            assert cli.lookup(["2026"])["error"]["code"] == 6
    for bad in ("<!--" + page + "--></html>", "<style>td {text-decoration:line-through}</style>" + page):
        with patch.object(cli, "fetch_text", return_value=bad):
            assert cli.lookup(["2027"])["error"]["code"] == 6
    rows, meta = cli.parse(page, date(2027, 7, 1), 2027)
    assert rows[0]["benchmark_rate"] == "8.77%" and "before the current" in meta["scope"]
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
