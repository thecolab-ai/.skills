#!/usr/bin/env python3
"""Offline tests for fare components, dates, ticket restrictions and network failures."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, TRANSFER, fixtures


def check(code, *argv, page=SAMPLE, failure=None):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=failure), redirect_stdout(out):
        assert cli.main([*argv, "--json"]) == code, out.getvalue()[:360]
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.ROOT)
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


if __name__ == "__main__":
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    fixtures()
    data = check(0, "city", "--passenger", "child", "--period", "peak")
    assert data["meta"]["total"] == 6 and data["meta"]["returned"] == 1
    assert data["results"][0]["total_aud"] == "18.80"
    assert check(0, "city", "--period", "maximum")["results"][1]["rail_aud"] == "2.60"
    assert "six calendar" in check(0, "city", page=SAMPLE.replace("2026", "2020"))["meta"]["warning"]
    assert check(0, "transfer", page=TRANSFER)["meta"]["source_month"] is None
    check(2, "transfer", "--period", "peak")
    check(2, "city", "--passenger", "senior")
    check(2, "city", "--period", "off")
    check(2, "other")
    for old in ("$3.03", "maximum charge", "Kings Cross", "Child age", "Rail Component",
                "Opal Card", "Adult", "June", "</html>"):
        check(6, "city", page=SAMPLE.replace(old, "", 1))
    for old, new in (("19.00", "16.90"), ("21.64", "21.60"), ("Off Peak", "Peak"), ("2026", "2999"),
                     ("June", "June 2026 as at July"), ("</html>", '<a rel="next">Next</a></html>'),
                     ("</html>", "<a rel='next' href='?page=2'>More</a></html>"),
                     ("</html>", '<a href="?page=2" aria-label="Next page">2</a></html>')):
        check(6, "city", page=SAMPLE.replace(old, new, 1))
    check(6, "transfer", page=TRANSFER.replace("$10.20", "$10.20 $15.00"))
    check(6, "transfer", page=TRANSFER.replace("International", "Central"))
    check(6, "city", page="")
    check(4, "city", failure=cli.nzfetch.Blocked("403"))
    check(5, "city", failure=cli.nzfetch.FetchError("timeout"))
    limited = check(4, "city", failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="50"))
    assert limited["error"]["retry_after"] == "50"
    print(json.dumps(audit))
