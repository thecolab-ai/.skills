#!/usr/bin/env python3
"""Offline award, paging and error checks."""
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
    assert payload["meta"]["retrieved_at"].endswith("Z") and payload["meta"]["publisher"] == cli.OWNER
    assert payload["meta"]["source_url"].startswith(cli.BASE)
    if code:
        assert payload["error"]["code"] == code and not payload["results"]
    return payload


def check_search():
    fixture()
    result = invoke(0, args=[*ARGS, "--name", "clark"])
    assert result["meta"]["total"] == 2 and result["meta"]["returned"] == 1
    assert result["meta"]["paging_complete"] and "latest_data" not in result["meta"]
    old = BODY.replace("15 April", "15 April 2012").replace("15 August", "15 August 2012")
    assert "past dates" in invoke(0, old)["results"][0]["warnings"][0]
    no_dates = BODY.replace("This scholarship is currently under review.", "See regulations.")
    assert "No application window" in invoke(0, no_dates)["results"][1]["warnings"][0]
    for bad in ("", BODY[:-10], BODY.replace("/JudithClark", "//other.invalid"),
                BODY.replace("Applications close:", "Close:", 1), BODY.replace("Round 2", "Second"),
                BODY.replace("Postgraduate", "Undergraduate"), BODY.replace("h3>", "h4>"),
                BODY.replace("<body>", '<body><a rel="next">'), old.replace("15 April", "31 April")):
        invoke(6, bad)
    for args in (["other"], [*ARGS, "--name", "  "], [*ARGS, "--name", "absent"], [*ARGS, "--page", "2"]):
        invoke(2, args=args)
    invoke(4, error=cli.nzfetch.Blocked("refused"))
    limited = invoke(4, error=cli.nzfetch.RateLimited("HTTP 429", retry_after="35"))
    assert limited["error"]["retry_after"] == "35"
    invoke(5, error=cli.nzfetch.FetchError("timeout"))


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    check_search()
    print(json.dumps(result, ensure_ascii=False))
    raise SystemExit(0 if result["ok"] else 1)
