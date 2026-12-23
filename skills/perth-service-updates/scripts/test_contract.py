#!/usr/bin/env python3
"""Offline listing contract."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import PAGE, fixtures


def check(code, *args, page=PAGE, failure=None):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=failure), redirect_stdout(out):
        assert cli.main([*args, "--json"]) == code
    result = json.loads(out.getvalue())
    assert result["meta"]["source_url"] == cli.URL and result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert not result["results"] and result["error"]["code"] == code
    return result


if __name__ == "__main__":
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    fixtures()
    match = check(0, "--service", "403")
    assert match["meta"]["matched"] == 1 and match["results"][0]["services"] == "Routes 37 and 403"
    assert not match["meta"]["update_date_known"]
    title = check(0, "--service", "sample line")
    assert title["results"][0]["matched_fields"] == ["title"]
    assert match["results"][0]["matched_fields"] == ["services", "title"]
    for service in ("29", "40", "Nowhere", " "):
        check(2, "--service", service)
    for changed in ("", PAGE[:-20], PAGE.replace("<body>", '<body><a rel="next">Next</a>'),
                    PAGE.replace("From", "Start"), PAGE.replace("Mon", "Bad"),
                    PAGE.replace("403X", "500", 1), PAGE.replace("www.transperth.", "other.")):
        check(6, page=changed)
    check(4, failure=cli.nzfetch.Blocked("blocked"))
    check(5, failure=cli.nzfetch.FetchError("timeout"))
    assert check(4, failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="15"))["error"]["retry_after"] == "15"
    print(json.dumps(audit))
