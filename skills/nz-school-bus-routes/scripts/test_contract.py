#!/usr/bin/env python3
"""Offline checks for daily bus labels, counts and pagination and errors."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import BODY, fixture


def invoke(code, args=("--route","D080215"), body=BODY, error=None):
    out = io.StringIO()
    with redirect_stdout(out), patch.object(cli.nzfetch, "fetch_json", side_effect=error or json.loads(body)):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    payload = json.loads(out.getvalue())
    assert payload["meta"]["retrieved_at"].endswith("Z") and payload["meta"]["publisher"] == cli.OWNER
    assert payload["meta"]["source_url"] == cli.URL
    if code:
        assert payload["error"]["code"] == code and not payload["results"]
    return payload


def check():
    fixture()
    args = ["--route", "d010107"]
    result = invoke(0, args)
    assert [r["direction"] for r in result["results"]] == ["AM", "PM"]
    assert result["meta"]["listed"] == 4 and result["meta"]["paging_complete"]
    assert invoke(0, ["--school", "kāitaia"])["meta"]["total"] == 2
    for old, new in (("Schools_on_Route", "Missing"), ("Daily Bus", "Other"), ("Active", "Inactive"),
                     ("1797818350075", "9999999999999"), ("35563", "35562"), ("D010107 PM", "D010107 AM"),
                     ('"count": 4', '"count": 3'), ('"count": 4', '"count": 0'), ("D080215 AM", "D080215 NA")):
        invoke(6, args, BODY.replace(old, new))
    for bad in ([], ["--route", "no"], ["--route", "D000000"], ["--school", "absent"], args + ["--page", "2"]):
        invoke(2, bad)
    info, count, batch = json.loads(BODY)
    info["maxRecordCount"] = 2
    first = dict(features=batch["features"][:2], exceededTransferLimit=True)
    second = dict(features=batch["features"][2:])
    with patch.object(cli, "PAGE", 1):
        split = json.dumps([info, count, first, second])
        assert invoke(0, args, split)["meta"]["next_page"] == 2
        end = invoke(0, args + ["--page", "2"], split)
        assert end["results"][0]["direction"] == "PM" and end["meta"]["paging_complete"]
    first["exceededTransferLimit"] = False
    invoke(6, args, json.dumps([info, count, first, second]))
    invoke(6, args, '[{"error": {}}]')
    invoke(4, error=cli.nzfetch.Blocked("refused"))
    limited = invoke(4, error=cli.nzfetch.RateLimited("HTTP 429", retry_after="35"))
    assert limited["error"]["retry_after"] == "35"
    invoke(5, error=cli.nzfetch.FetchError("timeout"))


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    result = audit_skill(Path(__file__).resolve().parents[1])
    check()
    print(json.dumps(result, ensure_ascii=False))
    raise SystemExit(0 if result["ok"] else 1)
