#!/usr/bin/env python3
"""Deterministic product and price checks."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, SLUG, check_fixture


def run(args, code, page=SAMPLE):
    output = StringIO()
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[page]), redirect_stdout(output):
        assert cli.main([*args, "--json"]) == code
    result = json.loads(output.getvalue())
    assert result["meta"]["source_url"].startswith(cli.BASE)
    assert result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["results"] == [] and result["error"]["code"] == code
    return result


def check_cli():
    check_fixture()
    with patch.object(cli.nztime, "now", wraps=cli.nztime.now) as clock:
        run([SLUG], 0)
        clock.assert_called_once()
    item = run([cli.BASE + SLUG], 0)
    assert item["meta"]["source_url"] == cli.BASE + SLUG
    assert item["results"][0]["availability"][0]["label"] == "In Stock"
    for blank_notice in ('"text":""', '"text":null'):
        label_only = run([SLUG], 0, SAMPLE.replace('"text":"Example shipping message"', blank_notice))
        assert label_only["results"][0]["availability"] == [{"label": "In Stock", "text": None}]
    no_text = run([SLUG], 0, SAMPLE.replace(',"text":"Example shipping message"', ""))
    assert no_text["results"][0]["availability"] == [{"label": "In Stock", "text": None}]
    with patch.object(cli.nzfetch, "fetch_text", return_value=SAMPLE.replace('"text":"Example shipping message"', '"text":""')), \
            redirect_stdout(StringIO()) as text_out:
        assert cli.main([SLUG]) == 0
    assert "In Stock\n" in text_out.getvalue() and "None" not in text_out.getvalue()
    for args in (["//example.org"], ["https://example.org/" + SLUG], ["../admin"], [SLUG + "?q=1"],
                 [" "], [SLUG, "--page", "2"]):
        run(args, 2)
    for old, new in (("TEST1", "TEST2"), ("1,200", "0"), ("NZD", "AUD"), ("</html>", ""),
                     ("specs", "other"), ("1200.00", "1201.00"), ("availability", "stock"),
                     ('"unitprice"', '"price"'), ('"price":', '"priceValidUntil":"2020-01-01","price":')):
        run([SLUG], 6, SAMPLE.replace(old, new, 1))
    run([SLUG], 6, SAMPLE.replace('{"style"', '{"error":"Pricing service timed out","style"', 1))
    run(["wrong-product"], 6)
    run([SLUG], 6, "")
    run([SLUG], 4, "<title>Client Challenge</title>")
    run([SLUG], 5, cli.nzfetch.FetchError("timeout"))
    run([SLUG], 4, cli.nzfetch.Blocked("blocked"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert run([SLUG], 4, limited)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_cli()
        report["checks"].extend(["specifications", "offer consistency", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
