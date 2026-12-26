#!/usr/bin/env python3
"""Offline CLI contract and ATO quarterly interest checks."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import check_fixtures


def invoke(args, source, expected, *, human=False):
    def reply(url, **kwargs):
        if isinstance(source, Exception):
            raise source
        if isinstance(source, tuple):
            return source
        return source.encode(), "text/html", url

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply) as fetch, patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime(2026, 12, 23)
        output = io.StringIO()
        with redirect_stdout(output):
            code = cli.main(args if human else [*args, "--json"])
        if human:
            assert code == expected
            return output.getvalue()
        result = json.loads(output.getvalue())
        assert code == expected, result
        assert result["meta"]["retrieved_at"].endswith("Z")
        assert result["meta"]["source_url"].startswith(cli.BASE)
        if expected:
            assert not result["results"] and result["error"]["code"] == code
        if source is None:
            fetch.assert_not_called()
        else:
            fetch.assert_called_once()
        return result


def check():
    pages = check_fixtures()
    args = ["gic", "2026-12-31"]
    page = pages["gic"]
    current = invoke(args, page, 0)
    assert current["meta"]["latest_data"] == "2026-12-07"
    assert not current["meta"]["future_quarter"]
    assert current["results"][0]["daily_percent"] == "0.03153425"
    future = invoke(["sic", "2027-01-01"], pages["sic"], 0)
    assert future["meta"]["future_quarter"] and future["results"][0]["annual_percent"] == "7.93"
    assert future["meta"]["source_url"].endswith("shortfall-interest-charge-rates")
    assert invoke(["gic", "2026-06-30"], page, 0)["results"][0]["daily_percent"] == "0.03002740"
    _, old = cli.parse_page(page, "gic", "2026-12-31", cli.date(2027, 4, 30))
    assert old["possible_staleness"]
    for bad in (["foo", "2026-01-01"], ["gic", "2026-02-29"], ["sic", "20260101"], []):
        invoke(bad, None, 2)
    invoke(["gic", "2027-04-01"], page, 2)
    invoke(["sic", "2000-04-01"], pages["sic"], 2)
    quoted = invoke(["“GĪC”", "2026–07–01"], page.replace("&ndash;", "—"), 0)
    assert quoted["results"][0]["daily_percent"] == "0.03131507"
    annual = invoke(["GIC", "2026—2027"], page, 0)
    assert [r["future_quarter"] for r in annual["results"]] == [True, False, False]
    assert not annual["meta"]["complete_income_year"] and annual["meta"]["requested_income_year"] == "2026–27"
    full = invoke(["sic", "2025-26"], pages["sic"], 0)
    assert full["meta"]["complete_income_year"] and full["meta"]["first_quarter_start"] == "2025-07-01"
    invoke(["sic", "2026-28"], None, 2)
    # Verify the caption sequence before discarding individual malformed rows.
    invoke(args, page.replace("2025&ndash;26 income year", "2026&ndash;27 income year"), 6)
    invoke(args, page.replace("2025&ndash;26 income year", "2023&ndash;24 income year"), 6)
    for link in ('<link rel = "alternate next" href="/2">', '<a rel=next href="/2">Next</a>',
                 '<a href="?page=2">Next</a>'):
        invoke(args, page.replace("</html>", link + "</html>"), 6)
    for old in ("11.51%", "11.51%</p>", "October &ndash; December 2026", '<td><p class="alignRight">0.03153425%</p></td>'):
        assert old in page
        broken = page.replace(old, "")
        partial = invoke(["gic", "2026-27"], broken, 0)
        assert not partial["meta"]["complete_page"] and partial["meta"]["skipped_count"] == 1
        assert "row 2" in partial["meta"]["skipped"][0] and len(partial["results"]) == 2
        assert invoke(["gic", "2026-07-01"], broken, 0)["meta"]["skipped_count"] == 1
        invoke(args, broken, 6)
    for broken in ("", page + page, pages["sic"], page.replace("GIC daily rate", "GIC weekly rate"),
                   page.replace("11.51%", "11.51"), page.replace("0.03153425%", ""),
                   page.replace("October &ndash; December 2026", "July &ndash; September 2026"),
                   page.replace("7 December 2026", "7 December 2027"), page[:-20],
                   page.replace("</html>", '<a rel="next">Next</a></html>')):
        invoke(args, broken, 6)
    output = invoke(["gic", "2026-27"], page.replace("11.51%", ""), 0, human=True)
    assert "Partial income year" in output and "Skipped" in output and "October" in output
    assert output.count("annual ") == 2 and output.count("future quarter") == 1
    url = current["meta"]["source_url"]
    invoke(args, (page.encode(), "text/html", url + "/other"), 6)
    invoke(args, (page.encode(), "text/plain", url), 6)
    invoke(args, cli.nzfetch.Blocked("refused"), 4)
    invoke(args, cli.nzfetch.FetchError("timeout"), 5)
    limited = invoke(args, cli.nzfetch.RateLimited("HTTP 429", retry_after="45"), 4)
    assert limited["error"]["retry_after"] == "45"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check()
        report["checks"].extend(["au-tax-interest", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
