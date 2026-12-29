#!/usr/bin/env python3
"""Check pricing columns, source age and error envelopes offline."""
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import LINES, PAGE, call, fixture
from contract_test import audit_skill


def checks():
    fixture()
    with patch.object(cli.nzfetch, "fetch_text", return_value=PAGE) as fetch:
        assert call("--option", " ")[0] == 2
        fetch.assert_not_called()
        assert call("--option", "absent")[0] == 2
        assert call("--option", " Terminal ")[1]["meta"]["returned"] == 2
        for bad in ("", PAGE[:-8], PAGE + '<a rel="next">',
                    PAGE + "<link href='/parking/2/' rel=next>", PAGE + '<a href="/parking/2/"><b>Next</b></a>', PAGE.replace("Length of Stay", "Time"),
                    PAGE.replace("2026-", "2099-"), PAGE.replace("Online Saver", "Terminal Pre-Book"),
                    PAGE.replace("</tr>", "", 1), PAGE.replace("</tbody>", ""),
                    # A browser ends "<!-->" at once, so this link is shown.
                    PAGE.replace("</html>", '<!--><a href="/two">Next</a><!-- -->' + "</html>")):
            fetch.return_value = bad
            assert call()[0] == 6
        fetch.return_value = PAGE.replace("2026-", "2001-")
        assert "stale" in call()[1]["meta"]["warnings"][1]
        for damaged in (PAGE.replace(LINES[3], ""), PAGE.replace(LINES[4], ""),
                        PAGE.replace('<td data-title="Terminal Drive Up">$285</td>', ""),
                        PAGE.replace('data-title="Online Saver">N/A', 'data-title="Terminal Pre-Book">N/A'),
                        PAGE.replace("$285", "<del>$285</del>"), PAGE.replace("6 Days", "0–60 mins")):
            fetch.return_value = damaged
            code, data = call()
            assert not code and data["meta"]["partial"] and data["meta"]["skipped_count"]
            assert all(r["price"] != "N/A" for r in data["results"][0]["rates"])
        fetch.return_value = PAGE.replace("$152.10", "")
        code, data = call()
        assert not code and "Online Saver" in data["meta"]["skipped"][0]
        assert [len(r["rates"]) for r in data["results"]] == [3, 3, 2]
        fetch.return_value = PAGE.replace('data-title="Online Saver">$152.10',
                                          'data-title="Online Saver" style="text-decoration:line-through">$152.10')
        code, data = call()
        assert not code and data["meta"]["partial"]
        assert [len(r["rates"]) for r in data["results"]] == [3, 3, 2]
        assert "6 Days" in data["meta"]["skipped"][0]
        fetch.return_value = PAGE.replace("<tr data-entry", '<tr class="row" data-entry')
        code, data = call()
        assert not code and not data["meta"]["partial"]
        fetch.return_value = PAGE.replace('<tr data-entry="3"', '<tr style="text-decoration:line-through" data-entry="3"')
        code, data = call()
        assert not code and data["meta"]["partial"]
        assert [len(r["rates"]) for r in data["results"]] == [2, 2, 2]
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="15")
        assert call()[1]["error"]["retry_after"] == "15"
        fetch.side_effect = cli.nzfetch.Blocked("403")
        assert call()[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert call()[0] == 5


if __name__ == "__main__":
    assert cli.plain("Hawke’s  Bay – Türkiye") == cli.plain("Hawkes Bay-Turkiye") == "hawkes bay turkiye"
    report = audit_skill(Path(__file__).resolve().parents[1])
    checks()
    report["checks"].append("avalon_parking")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
