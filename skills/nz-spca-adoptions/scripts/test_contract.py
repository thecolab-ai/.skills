#!/usr/bin/env python3
"""Offline parser and failure checks."""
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
    assert payload["meta"]["retrieved_at"].endswith("Z") and payload["meta"]["publisher"] == "RNZSPCA"
    assert payload["meta"]["source_url"].startswith(cli.SOURCE)
    if code:
        assert payload["error"]["code"] == code and not payload["results"]
    return payload


def check_pages():
    fixture()
    assert invoke(0)["meta"]["listing_date"] is None
    assert invoke(0, args=["--centres"])["results"][0]["code"] == "wellington-centre"
    next_page = BODY.replace('next disabled"', 'next"').replace('data-href="2" disabled', 'data-href="3"')
    invoke(6, next_page)
    with patch.object(cli, "PAGE_SIZE", 1):
        m = invoke(0, next_page)["meta"]
        assert not m["complete"] and m["next_page"] == 3 and m["total"] is None
    for bad in ("", BODY[:-10], BODY.replace("card-subtitle--age", "time"),
                BODY.replace("item active", "item"), BODY.replace(" selected", ""),
                BODY.replace('data-href="2"', 'data-href="3"'), BODY.replace("/adopt/animal/", "/other/"),
                BODY.replace('class="card-item ', 'class="new ')):
        invoke(6, bad)
    invoke(2, BODY.replace("<ul ", "<p>Unfortunately we can't find any animals with your search criteria</p><ul "))
    for args in (["--species", "fish"], ["--centre", "unknown"], ["--centres", "--page", "2"],
                 ["--page", "-1"], ["--centre", " "], ["--unknown"]):
        invoke(2, args=args)
    invoke(4, error=cli.nzfetch.Blocked("challenge"))
    limited = invoke(4, error=cli.nzfetch.RateLimited("HTTP 429", retry_after="35"))
    assert limited["error"]["retry_after"] == "35"
    invoke(5, error=cli.nzfetch.FetchError("timeout"))


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    check_pages()
    print(json.dumps(result, ensure_ascii=False))
    raise SystemExit(0 if result["ok"] else 1)
