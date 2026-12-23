#!/usr/bin/env python3
"""Offline hospital export, search and error checks."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import ARGS, PUBLIC, PRIVATE, fixture


def invoke(code, body=PUBLIC, args=ARGS, error=None):
    out = io.StringIO()

    def fetch(url, **kwargs):
        if error:
            raise error
        return body, "text/csv; charset=utf-8", url

    with redirect_stdout(out), patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    payload = json.loads(out.getvalue())
    assert payload["meta"]["retrieved_at"].endswith("Z") and payload["meta"]["publisher"] == "Ministry of Health"
    assert payload["meta"]["source_url"].startswith("https://www.health.govt.nz/")
    if code:
        assert payload["error"]["code"] == code and not payload["results"]
    return payload


def check_search():
    fixture()
    result = invoke(0, args=["public", "--city", "Hāmilton", "--service", "Children's health"])
    assert result["meta"]["total_in_file"] == 2 and result["meta"]["returned"] == 1
    assert result["results"][0]["name"] == "Waikato Hospital" and result["meta"]["paging_complete"]
    args = ["private", "--name", "birthcare"]
    old = invoke(0, PRIVATE.replace(b"27-3-2027", b"27-3-2000"), args)
    assert old["results"][0]["end_date_passed"] and "NGOHospital.csv" in old["meta"]["source_url"]
    for bad in (b"", PUBLIC.splitlines(True)[0], PUBLIC[:-10], PUBLIC[:-6] + b"\n", PRIVATE,
                PUBLIC.replace(b"Total Beds", b"Free Beds"), PUBLIC.replace(b"835", b"na"),
                PUBLIC.replace(b"1-5-2029", b"31-2-2029"), PUBLIC + PUBLIC.splitlines(True)[1]):
        invoke(6, bad)
    for args in (["public"], ["other", "--name", "Waikato"], ["private", "--city", ""],
                 ["public", "--name", "unknown"], ["public", "--service", "other"], [*ARGS, "--page", "2"]):
        invoke(2, args=args)
    invoke(4, error=cli.nzfetch.Blocked("challenge"))
    limited = invoke(4, error=cli.nzfetch.RateLimited("HTTP 429", retry_after="35"))
    assert limited["error"]["retry_after"] == "35"
    invoke(5, error=cli.nzfetch.FetchError("timeout"))


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    check_search()
    print(json.dumps(result, ensure_ascii=False))
    raise SystemExit(0 if result["ok"] else 1)
