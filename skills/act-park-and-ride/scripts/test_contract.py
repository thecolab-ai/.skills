#!/usr/bin/env python3
"""Offline tests for districts, count, permit labels and network failures."""
import io
import json
import re
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, fixtures


def check(code, *argv, page=SAMPLE, failure=None):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=failure), redirect_stdout(out):
        assert cli.main([*argv, "--json"]) == code, out.getvalue()[:360]
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.URL
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


if __name__ == "__main__":
    assert cli.plain("Hawke’s  Bay–Ōtaki") == cli.plain("Hawkes Bay-Otaki") == "hawkes bay otaki"
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    fixtures()
    blank = re.sub(r"<li>.*?</li>", "", SAMPLE).replace("are 3", "are 0")
    assert "cannot be confirmed" in check(6, page=blank)["error"]["message"]
    check(6, "--search", "alpha", page=blank)
    check(6, page=SAMPLE.replace("</html>", "<p>Unable to load more locations</p></html>"))
    assert check(0, "--search", "EXAMPLE")["meta"]["returned"] == 3
    assert check(0, "--search", "street")["meta"]["returned"] == 2
    assert check(0, "--search", "alpha", "--marking", "unmarked")["meta"]["total"] == 3
    assert check(0, page=SAMPLE.replace("2026", "2020"))["meta"]["page_over_year_old"]
    check(2, "--search", "unknown")
    check(2, "--search", "")
    check(2, "--marking", "free")
    check(2, "--search", "Alpha", "--marking", "required")
    for old, new in (("permit required", "permit optional"), ("Alpha", "Beta"),
                     ("<strong>", ""), ("2026", "2099"), ("are 3", "are 4"),
                     ("first come", "last come"), ("Alpha: ", ""), ("2383555", "other"),
                     ("</html>", '<a rel="next">Next</a></html>')):
        check(6, page=SAMPLE.replace(old, new, 1))
    check(6, page=SAMPLE.replace("</html>", "<a class='next' href='?page=2'>2</a></html>"))
    check(6, page=SAMPLE[:-10])
    check(6, page="")
    assert "home connection" in check(4, failure=cli.nzfetch.Blocked("403"))["error"]["message"]
    check(5, failure=cli.nzfetch.FetchError("timeout"))
    limited = check(4, failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="50"))
    assert limited["error"]["retry_after"] == "50"
    print(json.dumps(audit))
