#!/usr/bin/env python3
"""Offline verification of survey dates, publication flags and error paths."""
from contextlib import redirect_stdout
from copy import deepcopy
from datetime import datetime
import io
import json
from unittest.mock import patch

from smoke_test import cli, fixture, INDEX, ROOT, ROWS, sample
from contract_test import run_contract_test


def invoke(code, *args, page=INDEX, blob=None, today=cli.date(2026, 12, 23)):
    if blob is None:
        blob = sample()
    output = io.StringIO()
    with patch.object(cli, "datetime", wraps=cli.datetime) as clock, \
            patch.object(cli.nzfetch, "fetch_text", side_effect=[page]), \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=[(blob, "", "")]), redirect_stdout(output):
        clock.now.return_value = datetime.combine(today, datetime.min.time())
        assert cli.main([*args, "--json"]) == code, output.getvalue()
    data = json.loads(output.getvalue())
    assert data["meta"]["source_url"].startswith("https://" + cli.HOST)
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def check():
    fixture()
    m = invoke(0)["meta"]
    assert m["survey_month"] == m["latest_data"] == "2026-11" and m["paging_complete"]
    assert not m["partial"] and m["returned"] == m["total"] == 15
    assert invoke(0, "--month", "2026-10")["results"][0]["percent"] == 51
    jan = invoke(0, "--month", "2022-01")["results"]
    assert jan[5]["small_sample"] and jan[5]["percent"] == 68 and jan[6]["percent"] is None
    assert all(r["not_published"] for r in invoke(0, "--month", "2026-01")["results"])
    for month in ("", "no", "2018-01", "2026-13", "2026-1", "2026-12"):
        invoke(2, "--month", month)
    invoke(2, "--page", "2")
    for page in ("", INDEX+INDEX, INDEX.replace("november", "october"), INDEX[:-8]):
        invoke(6, page=page)
    for attrs in ("hidden", 'style="display:none"', 'aria-hidden="true"', 'style="text-decoration:line-through"'):
        invoke(6, page=INDEX.replace("<a ", f"<a {attrs} "))
    for tag in ("del", "s", "template", "script", "div hidden", 'div style="visibility: hidden"'):
        wrapped = INDEX.replace("<a ", f"<{tag}><a ").replace("</a>", f"</a></{tag.split()[0]}>")
        invoke(6, page=wrapped)
    invoke(6, page=INDEX.replace("Download</a>", "<del>Download</del></a>"))
    invoke(6, page=INDEX.replace("<h3>", "<h3 hidden>"))
    invoke(6, page=INDEX.replace("<p ", "<p hidden "))
    invoke(0, page=INDEX.replace("<a ", '<div class="field--label-hidden"><a ').replace("</a>", "</a></div>"))
    invoke(6, today=cli.date(2026, 10, 30))
    assert invoke(0, today=cli.date(2027, 3, 1))["meta"]["stale_warning"]
    for blob in (b"bad zip", sample()[:-30]):
        invoke(6, blob=blob)
    changed = deepcopy(ROWS)
    changed["8"][5]["B7"] = "All employers"
    invoke(6, blob=sample(changed))
    for raw in ("nan", "45", "150%", "-0.2", "45%**", "0"):
        rows = deepcopy(ROWS)
        rows["2"][-1]["B84"] = raw
        result = invoke(0, blob=sample(rows))
        if raw == "0":
            assert result["results"][0]["percent"] == 0
        else:
            meta = result["meta"]
            assert meta["partial"] and meta["skipped_count"] == 1 and meta["returned"] == 14
            assert "B84" in meta["skipped"][0] and "Australia" in meta["skipped"][0]
    rows = deepcopy(ROWS)
    rows["11"][-1]["A86"] = "46296"
    assert invoke(0, blob=sample(rows))["meta"]["skipped_count"] == 5
    invoke(6, "--month", "2026-09")  # missing entirely from this trimmed fixture
    invoke(4, page=cli.nzfetch.Blocked("403"))
    data = invoke(4, page=cli.nzfetch.RateLimited("HTTP 429", retry_after="35"))
    assert data["error"]["retry_after"] == "35"
    invoke(5, page=cli.nzfetch.FetchError("timeout"))


if __name__ == "__main__":
    check()
    raise SystemExit(run_contract_test(ROOT))
