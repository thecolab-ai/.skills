#!/usr/bin/env python3
"""Offline Sendle rates, freshness and query checks."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import NOW, fixture
from contract_test import audit_skill


def probe(expected, data, *args, failure=None):
    with patch.object(cli, "datetime", wraps=datetime) as clock, \
            patch.object(cli.nzfetch, "fetch_text", return_value=data, side_effect=failure), \
            redirect_stdout(io.StringIO()) as out:
        clock.now.return_value = NOW
        code = cli.main([*args, "--json"])
    result = json.loads(out.getvalue())
    assert code == expected, result
    assert result["meta"]["source_url"] in (cli.URL, cli.INTERNATIONAL) and result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and result["results"] == []
    return result


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    pages = fixture()
    data = pages["domestic"]
    result = probe(0, data, "rates")
    assert result["meta"]["total"] == 8 and "Tier 4" in result["meta"]["warning"]
    start = data.rindex("<tr ")
    last = data[start:data.index("</tr>", start) + 5]
    for withdrawn in (last.replace("<tr ", "<tr hidden "),
                      last.replace("<tr ", '<tr style="display: none" '),
                      f"<!--{last}-->", last.replace("$4.44", "<del>$4.44</del>"),
                      last.replace("$4.44", '<span class="line-through">$4.44</span>')):
        probe(6, data.replace(last, withdrawn), "rates")
    refreshing = data.replace("needsRefresh:!1", "needsRefresh:!0")
    snapshot = probe(0, refreshing, "rates")
    assert snapshot["results"] == result["results"]
    assert snapshot["meta"]["latest_data"] == result["meta"]["latest_data"]
    assert result["meta"]["needs_refresh"] is False
    assert snapshot["meta"]["needs_refresh"] is True
    assert "may change" in snapshot["meta"]["warning"]
    for before, after in (("needsRefresh:!0", "needsRefresh:null"),
                          ("isInvalidated:!1", "isInvalidated:!0"), ("error:null", "error:1"),
                          ('status:"success"', 'status:"error"'), ("dataUpdatedAt:", "timestamp:")):
        bad = probe(6, refreshing.replace(before, after), "rates")
        assert "rate cache state" in bad["error"]["message"]
    probe(6, refreshing.replace("1798026598248", "1790026598248"), "rates")
    assert probe(0, data, "domestic")["results"][1]["label"] == "Sendle Express"
    abroad = probe(0, pages["international"], "international")
    assert abroad["results"][0]["destinations"]["New Zealand"] == "2-6 days"
    probe(2, data, "other")
    probe(2, data, "rates", "--page", "2")
    probe(6, "", "domestic")
    for before, after in (("2-6", "6-2"), ("Remote", "Local"), ("business days", "days")):
        probe(6, data.replace(before, after), "domestic")
    for before, after in (("1798026598248", "1790026598248"), ("1798026598248", "1799026598248"),
                          ("Incl GST", "Excl GST"), ("Tier 4", "Tier 5"), ("Sydney", "Perth"),
                          ("from $2", "$2"), ("250g", "3kg"), ("$1.11", "-"), ("<td ", "<th "),
                          ("</html>", ""), ("</html>", '<a rel="next"></a></html>')):
        assert before in data
        probe(6, data.replace(before, after), "rates")
    probe(4, data, "rates", failure=cli.nzfetch.Blocked("403"))
    limited = probe(4, data, "rates", failure=cli.nzfetch.RateLimited("429", retry_after="60"))
    assert limited["error"]["retry_after"] == "60"
    probe(5, data, "rates", failure=cli.nzfetch.FetchError("timeout"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
