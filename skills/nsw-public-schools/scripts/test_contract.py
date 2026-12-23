#!/usr/bin/env python3
"""Test directory filters and source failure handling offline."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, TODAY, fixtures


def invoke(code, *args, body=SAMPLE, size=None, error=None):
    resource = dict(id=cli.RESOURCE, state="active", format="CSV", url=cli.URL,
                    size=len(body) if size is None else size)
    package = dict(success=True, result=dict(id=cli.PACKAGE, resources=[resource]))
    out = io.StringIO()
    with patch.object(cli, "datetime") as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_json", return_value=package, side_effect=error), \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "", cli.URL)):
        clock.now.return_value.date.return_value = TODAY
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    assert invoke(0, "--name", "castle HIGH")["results"][0]["School_code"] == "8509"
    assert invoke(0, "--suburb", "millers point")["results"][0]["School_code"] == "1937"
    for args in (("--postcode", "20"), ("--name", "XX"), ("--suburb", "Millers"),
                 ("--name", "no such school"), ("--bad",), ("--name", "abc", "--postcode", "2000")):
        invoke(2, *args)
    q = ("--postcode", "2000")
    for bad in (b"", SAMPLE[:-20], SAMPLE.replace(b"School_name", b"School"),
                SAMPLE.replace(b"1937", b"8147"), SAMPLE.replace(b"2026-", b"2024-"),
                SAMPLE.replace(b"2026-", b"2027-", 1), SAMPLE.replace(b"2000,", b",", 1)):
        invoke(6, *q, body=bad)
    invoke(6, *q, size=len(SAMPLE) + 10)
    invoke(4, *q, error=cli.nzfetch.Blocked("blocked"))
    invoke(5, *q, error=cli.nzfetch.FetchError("timeout"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="45")
    assert invoke(4, *q, error=limited)["error"]["retry_after"] == "45"
    report["checks"].extend(["filters", "directory_integrity", "network"])
    print(json.dumps(report))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
