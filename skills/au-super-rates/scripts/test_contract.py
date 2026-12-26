#!/usr/bin/env python3
"""Offline CLI contract and ATO super checks."""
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
    page, caps = pages["guarantee"], pages["caps"]
    args = ["guarantee", "2026-27"]
    result = invoke(args, page, 0)
    assert result["meta"]["latest_data"] == "2026-04-17"
    assert result["results"][0]["earnings_basis"] == "qualifying earnings"
    assert invoke(["caps", "2025–26"], caps, 0)["results"][0]["general_non_concessional_cap_aud"] == "$120,000"
    invoke(["caps", "2016-17"], None, 2)
    old = invoke(["guarantee", "2020-21"], page, 0)
    assert old["results"][0]["norfolk_island_percent"] == "5" and not old["meta"]["complete"]
    old = invoke(["guarantee", "2020-21"], page.replace("$62,500", "?"), 0)
    assert old["results"][0]["general_percent"] == "9.50" and old["meta"]["skipped_count"] == 1
    old = invoke(["guarantee", "2010/11"], page, 0)["results"][0]
    assert old["general_percent"] == "9.00" and "2016" in old["norfolk_island_note"]
    invoke(["guarantee", "2001-02"], None, 2)
    invoke(["guarantee", "2026-28"], None, 2)
    next_year = invoke(["guarantee", "2027-28"], page, 0)["results"][0]
    assert next_year["norfolk_island_percent"] == "12" and next_year["maximum_contribution_base_aud"] is None
    assert "Percentage only" in next_year["base_note"] and next_year["percentage_period"].endswith("onwards")
    invoke(["guarantee", "2028-29"], page, 2)
    assert invoke(["“Cāps”", "2025—2026"], caps, 0)["results"][0]["lifetime_cgt_cap_aud"] == "$1,865,000"
    invoke(["caps", "2025–2126"], None, 2)
    for k, body, old, name in (("guarantee", page, "11.50", "2024"), ("caps", caps, "$30,000", "2025")):
        data = invoke([k, "2026-27"], body.replace(old, "", 1), 0)
        assert not data["meta"]["complete"] and data["meta"]["skipped_count"] == 1
        assert name in data["meta"]["skipped"][0]
    invoke(args, page.replace("<h1>Super guarantee", "<h1>Unavailable"), 6)
    invoke(args, page.replace("</html>", ""), 6)
    invoke(["caps", "2026-27"], caps.replace("during your lifetime", "annually"), 6)
    missing_cgt = caps.split("<p>Under the CGT cap")[0] + "</html>"
    duplicate_cgt = caps.replace("2025&ndash;26</td><td>$1,865,000", "2026&ndash;27</td><td>$1,865,000")
    damaged_cgt = caps.replace("<th>Amount of cap</th>", "<th>Other amount</th>")
    for damaged in (damaged_cgt, missing_cgt, duplicate_cgt):
        partial = invoke(["caps", "2026-27"], damaged, 0)
        row, = partial["results"]
        assert row["general_non_concessional_cap_aud"] == "$130,000" and "nil" in row["balance_condition"]
        assert row["lifetime_cgt_cap_aud"] is None and not partial["meta"]["complete"]
        assert "CGT" in partial["meta"]["skipped"][0]
    for link in ('<link rel = "alternate next" href="/2">', '<a rel=next href="/2">Next</a>',
                 '<a href="?page=2">Next</a>'):
        invoke(args, page.replace("</html>", link + "</html>"), 6)
    for damaged in (caps.replace("$1,935,000", "0"), caps.replace("<tr><td>2026&ndash;27</td><td>$1,935,000</td></tr>", "")):
        partial = invoke(["caps", "2026-27"], damaged, 0)
        assert partial["results"][0]["lifetime_cgt_cap_aud"] is None and partial["meta"]["skipped_count"] == 1
        assert "CGT" in partial["meta"]["skipped"][0] and partial["results"][0]["general_concessional_cap_aud"] == "$32,500"
    invoke(["unknown", "2026-27"], None, 2)
    for broken in ("", page + page, page.replace("annual", "quarterly"), page.replace("Norfolk", "Christmas"),
                   page.replace("$270,830", "n/a"), page.replace("12.00", "12%"), page.replace("April 2026", "April 2030"),
                   page.replace("qualifying earnings", "taxable earnings"), page.split("</table>")[0],
                   page + '<a rel="next">Next</a>'):
        invoke(args, broken, 6)
    for broken in (caps.replace("All ages", "Under 45"), caps.replace("Note&nbsp;1", "Note&nbsp;3"),
                   caps.replace("is nil", "is higher"), caps.replace("$32,500", "-"), caps.replace("Amount of cap", "Tax")):
        invoke(["caps", "2026-27"], broken, 6)
    output = invoke(["guarantee", "2027-28"], page.replace("11.50", ""), 0, human=True)
    assert "Percentage only" in output and "Skipped" in output and "2024" in output and "None" not in output
    url = result["meta"]["source_url"]
    invoke(args, (page.encode(), "text/html", url + "/other"), 6)
    invoke(args, (page.encode(), "text/plain", url), 6)
    invoke(args, cli.nzfetch.Blocked("blocked"), 4)
    invoke(args, cli.nzfetch.FetchError("timeout"), 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert invoke(args, limited, 4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check()
        report["checks"].extend(["au-super-rates", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
