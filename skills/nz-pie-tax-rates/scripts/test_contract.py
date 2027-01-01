#!/usr/bin/env python3
"""Check published PIE tables, legislation dates and source failures."""
from datetime import date
import json
import re
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/schedule.html").read_text()


def run(*args, page=PAGE, day=date(2026, 12, 24), code=0, final=cli.URL):
    reply = (page.encode(), "text/html", final) if isinstance(page, str) else page
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]) as request:
        data = cli.lookup([*args, "--json"], day)
    assert data.get("error", {}).get("code", 0) == code, data
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code == 2:
        request.assert_not_called()
    if code:
        assert data["results"] == []
    return data


def check_fixtures():
    data = run()
    meta, rows = data["meta"], data["results"]
    assert meta["paging_complete"] and not meta["partial"] and meta["total"] == meta["returned"] == 20
    assert meta["latest_data"] == "2026-09-04" and meta["tables"] == ["1", "1B"]
    assert run("--table", "1")["results"] == rows[:11]
    assert run("--table", "1B")["results"] == rows[11:]
    assert rows[3]["rate_percent"] == "17.5" and "$78,100" in rows[3]["condition"]
    assert rows[5]["rate_per_dollar"] == "0.105" and "$15,600" in rows[5]["condition"]
    assert rows[7]["rate_percent"] is None and rows[7]["rate_per_dollar"] == "variable"
    assert rows[16]["rate_percent"] == "1.44" and rows[16]["clause_url"].endswith("#DLM4063609")
    assert rows[19]["rate_percent"] == "0"
    run(final=cli.URL.replace("/latest/", "/previous/"), code=6)
    for pos, original, changed in (
        (0, ", other than a person described in row 4 or 6", ""),
        (1, "non-resident", "non-\ufffdesident"),
        (1, " other than a person described in row 7B or 9", ""),
        (2, "other than a trust with income that is exempt income under ", ""),
        (3, "and is not a person described in row 6 ", ""),
        (5, "resident in New Zealand and who, in either", "in either"),
        (6, "section HC 37", ""),
        (12, " other than an amount referred to in rows 1, 3 to 7, and 9", ""),
        (16, "0.0144", "<script>0.0144</script>"),
        (16, "0.0144", "<style>0.0144</style>"),
        (17, ", other than a dividend in relation to which a supplementary dividend is paid", ""),
        (19, ' other than an <span class="insertwords">amount of interest referred to in row 6</span>', ""),
    ):
        damaged = run(page=PAGE.replace(original, changed, 1))
        assert damaged["results"] == rows[:pos] + rows[pos+1:]
        assert damaged["meta"]["skipped_count"] == 1
        assert f"Table {rows[pos]['table']} row {rows[pos]['row']} " in damaged["meta"]["skipped"][0]
    run("--table", "2", code=2)
    run("--page", "2", code=2)
    run(day=date(2026, 9, 3), code=6)
    records = re.findall(r'<tr>\s*<td headers=.*?</tr>', PAGE, re.S)
    assert len(records) == len(rows)
    for i, record in enumerate(records):
        for bad in ("", record * 2, record.replace('headers="col3"', 'headers="col3" hidden'),
                    re.sub(r'<td headers="col3">.*?</td>', "", record),
                    re.sub(r'<td headers="col2".*?</td>', '<td headers="col2">?</td>', record, flags=re.S),
                    record.replace('headers="col3">', 'headers="col3"><del>')):
            result = run(page=PAGE.replace(record, bad, 1))
            assert result["meta"]["partial"] and result["meta"]["skipped_count"] == (2 if bad == record * 2 else 1)
            assert f"row {rows[i]['row']} " in result["meta"]["skipped"][0]
            assert result["results"] == rows[:i] + rows[i+1:]
    for val in ("$78,100", "0.0144", "0.0000", "variable</td>", "either of the 2 income years"):
        assert run(page=PAGE.replace(val, "TBC</td>" if "</td>" in val else "TBC", 1))["meta"]["returned"] == 19
    for bad in (PAGE[:-10], PAGE.replace("In force", "Repealed"), PAGE.replace("2007 No 97", "2007 No 96"),
                PAGE.replace("Latest version", "Previous version"), PAGE.replace("Prescribed rate<", "Cents<"),
                re.sub(r'<td headers="col3">.*?</td>', "", PAGE), PAGE + '<a rel="next">'):
        run(page=bad, code=6)
    run(page=PAGE.replace("</html>", "<link rel = 'next'></html>"), code=6)
    hidden = PAGE.replace("<tr>\n<td headers=", "<tr hidden>\n<td headers=", 1)
    assert run(page=hidden)["meta"]["partial"]
    run(page="", code=4)
    run(page=cli.nzfetch.Blocked("challenge"), code=4)
    run(page=cli.nzfetch.FetchError("unavailable"), code=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert run(page=limited, code=4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
