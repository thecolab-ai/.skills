#!/usr/bin/env python3
"""Deterministic checks for Translink RSS."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import NOW, XML, fixtures


def run(code, *args, xml=XML, failure=None):
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=cli.datetime) as clock, patch.object(
        cli.nzfetch, "fetch_bytes", return_value=(xml, "application/rss+xml", cli.SOURCE_URL),
        side_effect=failure
    ), redirect_stdout(out):
        clock.now.return_value = NOW
        assert cli.main([*args, "--json"]) == code
    result = json.loads(out.getvalue())
    assert result["meta"]["retrieved_at"].endswith("Z") and result["meta"]["source_url"] == cli.SOURCE_URL
    if code:
        assert not result["results"] and result["error"]["code"] == code
    return result


if __name__ == "__main__":
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    fixtures()
    result = run(0, "--text", "19")
    assert result["meta"]["feed_total"] == 2 and result["meta"]["matched"] == 1
    assert result["results"][0]["url"].endswith("/2")
    for hour in (b"1", b"11"):
        feed = run(0, xml=XML.replace(b" 8:25:", b" " + hour + b":25:"))
        assert "latest_data" not in feed["meta"] and len(feed["results"]) == 2
        assert feed["results"][0]["warning"] == "Published end time has passed"
    run(2, "--text", "Unknown")
    run(2, "--text", " ")
    run(2, "--bad")
    for broken in (XML[:-16], XML.replace(b"description", b"body"), b"<html/>",
                   XML.replace(b"</channel>", b'<link rel="next"/></channel>'),
                   XML.replace(b"item>", b"entry>")):
        run(6, xml=broken)
    run(4, failure=cli.nzfetch.Blocked("blocked"))
    run(5, failure=cli.nzfetch.FetchError("timeout"))
    limited = run(4, failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="120"))
    assert limited["error"]["retry_after"] == "120"
    print(json.dumps(audit))
