#!/usr/bin/env python3
"""Offline checks for Massey tuition tables."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, check_fixture
from contract_test import audit_skill


def invoke(page, code, *args, group="domestic", year=2026):
    out = io.StringIO()
    now = datetime(year, 1, 1, tzinfo=cli.nztime.NZ)
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[page]) as fetch, redirect_stdout(out), \
            patch.object(cli.nztime, "now", return_value=now):
        assert cli.main([group, *args, "--json"]) == code, out.getvalue()
    if fetch.called:
        assert fetch.call_args.kwargs["allowed_hosts"] == {cli.HOST}
        assert fetch.call_args.args[0] == cli.BASE.format(group)
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert not data["results"] and data["error"]["code"] == code
    return data


def checks():
    check_fixture()
    maori = SAMPLE.replace("Sample pathway", "Māori pathway")
    assert invoke(maori, 0, "--qualification", "Maori")["results"][0]["qualification"] == "Māori pathway"
    full = invoke(SAMPLE, 0)
    assert full["meta"]["fee_years"] == ["2026", "2027"]
    assert full["meta"]["parsed"] == 3 and full["meta"]["paging_complete"]
    selected = invoke(SAMPLE, 0, "--qualification", "PATH")
    assert selected["meta"]["latest_data"] == "2026" and selected["meta"]["returned"] == 1
    assert "unknown" in invoke(SAMPLE, 2, "--qualification", "none")["error"]["message"]
    # A row or section that cannot be read might be the match.
    for old, new in (("$5,200", "TBC"), ('id="Pre"', 'id="Other"')):
        invoke(SAMPLE.replace(old, new), 6, "--qualification", "none")
    assert invoke(SAMPLE, 0, year=2027)["meta"]["partial"]
    international = SAMPLE.replace("domestic", "international")
    assert invoke(international, 0, group="international")["results"][0]["source_url"].endswith("students/#Pre")
    invoke(None, 2, group="other")
    invoke(None, 2, "--qualification", " ")
    for page in ("", SAMPLE[:-10], international, SAMPLE.replace("GST", "other"),
                 SAMPLE.replace("</html>", '<a rel="next">Next</a></html>'),
                 SAMPLE.replace("</html>", "<a class='next' href='/study/2'>&rarr;</a></html>")):
        invoke(page, 6)
    for page in (SAMPLE.replace("2026", "2025", 1), SAMPLE.replace("Length of study", "Total"),
                 SAMPLE.replace("$1,200", "pending"), SAMPLE.replace("$1,200", "$1,2"),
                 SAMPLE.replace('id="Pre"', 'id="Other"'), SAMPLE.replace("$1,200", "<del>$1,200</del>")):
        result = invoke(page, 0)
        assert result["meta"]["partial"] and result["results"][-1]["qualification"] == "Example"
    bad = invoke(SAMPLE.replace("$5,200", "TBC"), 0)
    assert bad["meta"]["skipped"] == ["Tests row 2: Example"] and bad["meta"]["returned"] == 2
    invoke(cli.nzfetch.Blocked("403"), 4)
    invoke(cli.nzfetch.FetchError("timeout"), 5)
    limited = invoke(cli.nzfetch.RateLimited("429", retry_after="60"), 4)
    assert limited["error"]["retry_after"] == "60"


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawkes Bay 2026-27") == plain("Hawke’s Bāy 2026–27")
    assert plain("Turkiye") == plain("Türkiye") and not plain(" ’ ")
    checks()
    result = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["ok"] else 1)
