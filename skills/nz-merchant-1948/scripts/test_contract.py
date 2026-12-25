#!/usr/bin/env python3
"""Offline Merchant 1948 CLI checks."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import PAGE, SEARCH, fixture
from contract_test import audit_skill


def run(expected, *args, page=PAGE, search=SEARCH):
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[page]), \
            patch.object(cli.nzfetch, "fetch_json", return_value=search), redirect_stdout(StringIO()) as out:
        assert cli.main([*args, "--json"]) == expected
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"].startswith(cli.BASE + "/")
    assert data["meta"]["retrieved_at"].endswith("Z") and "latest_data" not in data["meta"]
    if expected:
        assert data["error"]["code"] == expected and not data["results"]
    return data


def checks():
    fixture()
    search = ("search", "boot")
    shoe = ("shoe", "sample-boot")
    info = run(0, *search)["meta"]
    assert not info["paging_complete"] and info["total"] is None
    assert run(0, *shoe)["results"][0]["displayed_nzd"] == "80.00"
    assert run(0, *shoe, page=PAGE.replace("Width:", ""))["results"][0]["width"] is None
    nothing = run(0, *search, search={"resources": {"results": {"products": []}}})
    assert "No suggestions" in nothing["meta"]["note"]
    run(6, *search, search={"resources": {"results": {"products": [], "message": "Try later"}}})
    run(6, *search, search={"resources": {"results": {"products": []}}, "errors": ["Service unavailable"]})
    run(6, *shoe, page=PAGE.replace('"hasVariant"', '"variants"'))
    run(2, *search, "--page", "2")
    run(2, "search", " ")
    run(2, "shoe", "../bad")
    run(6, *search, search={})
    run(6, *search, search={"resources": {"results": {"products": []}}, "error": "Service unavailable"})
    run(6, *shoe, page="")
    for old, new in (("NZD", "AUD"), ("80.00", "100.00"), ("</html>", ""), ("disabled", "enabled"),
                     ("OutOfStock", "InStock"), ("Sample Boot - 37", "Sample Boot - 36"),
                     ("merchant-size-pill", "changed"), ("sample-boot", "another-shoe")):
        run(6, *shoe, page=PAGE.replace(old, new, 1))
    run(4, *shoe, page=cli.nzfetch.Blocked("403"))
    run(5, *shoe, page=cli.nzfetch.FetchError("timeout"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert run(4, *shoe, page=limited)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].extend(["discounted price", "size agreement", "suggestions", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
