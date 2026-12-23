#!/usr/bin/env python3
"""Offline MSD provider, paging and error checks."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import ARGS, BODY, fixture


def invoke(code, body=BODY, args=ARGS, error=None):
    out = io.StringIO()
    with redirect_stdout(out), patch.object(cli.nzfetch, "fetch_text", return_value=body, side_effect=error):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    payload = json.loads(out.getvalue())
    assert payload["meta"]["retrieved_at"].endswith("Z") and payload["meta"]["publisher"] == "Ministry of Social Development"
    assert payload["meta"]["source_url"].startswith(cli.BASE)
    if code:
        assert payload["error"]["code"] == code and not payload["results"]
    return payload


def check_search():
    fixture()
    meta = invoke(0)["meta"]
    assert meta["total"] == 11 and meta["local_total"] == 10 and meta["returned"] == 1
    assert meta["latest_data"] == "2026-06-26"
    old = invoke(0, BODY.replace("/2026", "/2019"))
    assert old["results"][0]["older_than_365_days"]
    for bad in ("", BODY[:-10], BODY.replace("/2026", "/2099"), BODY.replace("updated", "revised"),
                BODY.replace("FSD0003660", "FSD0003661"), BODY.replace("10 local", "0 local"),
                BODY.replace("11-11", "1-10"), BODY.replace("11 results of 11", "12 results of 12"),
                BODY.replace("Auckland", "Wellington"), BODY.replace("foodbank", "housing"),
                BODY.replace("result-info", "notes"), BODY.replace("<li>", "<li hidden>", 1)):
        invoke(6, bad)
    for args in ([], ["  "], ["housing", "--region", "Unknown"], ["help", "--page", "0"]):
        invoke(2, args=args)
    invoke(2, "<html><h2>No results found</h2></html>")
    invoke(4, "Request Rejected")
    limited = invoke(4, error=cli.nzfetch.RateLimited("HTTP 429", retry_after="35"))
    assert limited["error"]["retry_after"] == "35"
    invoke(5, error=cli.nzfetch.FetchError("timeout"))


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    check_search()
    print(json.dumps(result, ensure_ascii=False))
    raise SystemExit(0 if result["ok"] else 1)
