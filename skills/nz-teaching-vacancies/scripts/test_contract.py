#!/usr/bin/env python3
"""Offline Gazette, paging and error checks."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import ARGS, BODY, DETAIL, REF, fixture


def invoke(code, body=BODY, args=ARGS, error=None):
    out = io.StringIO()
    with redirect_stdout(out), patch.object(cli.nzfetch, "fetch_text", return_value=body, side_effect=error):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    payload = json.loads(out.getvalue())
    assert payload["meta"]["retrieved_at"].endswith("Z") and payload["meta"]["publisher"] == cli.OWNER
    assert payload["meta"]["source_url"].startswith(cli.URL)
    if code:
        assert payload["error"]["code"] == code and not payload["results"]
    return payload


def check_search():
    fixture()
    result = invoke(0)
    assert result["meta"]["page"] == 2 and result["meta"]["paging_complete"]
    assert result["results"][0]["reference"] == "1ABCDE"
    assert invoke(0, DETAIL, REF)["results"][0]["deadline_passed"]
    for ref in ("1ABCD_", "1A-CDf"):
        assert invoke(0, BODY.replace("1ABCDE", ref))["results"][0]["reference"] == ref
        detail = invoke(0, DETAIL.replace("1ABCDE", ref), ["--reference", ref])
        assert detail["results"][0]["url"] == cli.URL + "/" + ref
        invoke(2, args=["--keywords", ref])
    invoke(2, args=["--reference", "1AB/CD"])
    for text in ("Example teacher", "Example School"):
        spaced = DETAIL.replace(text, text.replace(" ", "  "), 1)
        assert invoke(0, spaced, REF)["results"] == invoke(0, DETAIL, REF)["results"]
        invoke(6, DETAIL.replace(text, "Other", 1), REF)
    second = BODY[BODY.index("<li>"):BODY.index("</ol>")].replace("1ABCDE", "1ABCDF")
    for broken in (second.replace("Suitable", "Unknown"), second.replace("_listed", "_added"),
                   second.replace("Example teacher", "bad�title"), second.replace("School", "&#xfffd;")):
        two = BODY.replace("21 vacancies", "22 vacancies").replace("</ol>", broken + "</ol>")
        partial = invoke(0, two)
        assert partial["results"] == result["results"]
        assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1
        assert "1ABCDF" in partial["meta"]["skipped"][0]
    for bad in ("", BODY[:-10], BODY.replace("21 vacancies", "22 vacancies"),
                BODY.replace("Page 2", "Page 1"), BODY.replace("beginning=1", "beginning=0"),
                BODY.replace("Suitable", "Unknown"), BODY.replace("_listed", "_added"),
                BODY.replace("/1ABCDE", "/1ABCDF")):
        invoke(6, bad)
    for old, new in (("3pm", "4pm"), ("1ABCDE", "1ABCDF"), ("JobPosting", "Other"),
                     ("2025-12", "2099-12"), ("2026-01", "2024-01"), ("validThrough", "until")):
        invoke(6, DETAIL.replace(old, new), REF)
    invoke(6, DETAIL.replace("School", "Sch�ol"), REF)
    empty = BODY.split("<ol")[0].replace("21 vacancies", "0 vacancies") + "No open vacancies match</html>"
    invoke(2, empty)
    for args in (["--reference", "../"], [*REF, "--page", "1"], ["--region", "other"],
                 ["--page", "0"], ["--keywords", "  "]):
        invoke(2, args=args)
    invoke(4, error=cli.nzfetch.Blocked("refused"))
    limited = invoke(4, error=cli.nzfetch.RateLimited("HTTP 429", retry_after="35"))
    assert limited["error"]["retry_after"] == "35"
    invoke(5, error=cli.nzfetch.FetchError("timeout"))


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    result = audit_skill(Path(__file__).resolve().parents[1])
    check_search()
    print(json.dumps(result, ensure_ascii=False))
    raise SystemExit(0 if result["ok"] else 1)
