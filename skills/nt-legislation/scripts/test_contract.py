#!/usr/bin/env python3
"""Check title matching, wrong register, inconsistent records and network failures."""
from contextlib import redirect_stdout
import io
import json
from unittest.mock import patch

import cli
from contract_test import run_contract_test
from smoke_test import PAGE, REPEALED, DETAILS, SKILL, fixture


def invoke(*args, pages=(PAGE,), code=0):
    with patch.object(cli, "fetch", side_effect=pages), redirect_stdout(io.StringIO()) as out:
        assert cli.main([*args, "--json"]) == code
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"].startswith(cli.INDEX) and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def checks():
    fixture()
    data = invoke("act")
    assert data["meta"]["total_entries"] == data["meta"]["matched"] == 2
    assert data["meta"]["latest_data"] is None and data["meta"]["paging_complete"]
    args = ["example  Act 2000", "--exact"]
    assert invoke(*args, pages=[PAGE, DETAILS])["results"][0]["reprint"] == "REPR002"
    old = invoke("Example Act", "--exact", "--register", "repealed", pages=[REPEALED])
    assert len(old["results"]) == 2 and old["meta"]["source_url"].endswith("?status=repealed")
    for bad in (["missing"], [" "], ["example", "--exact"], ["act", "--register", "other"]):
        invoke(*bad, code=2)
    for page in ("", PAGE[:-20], REPEALED, PAGE.replace("href=\"#header", "missing=\"#header", 1),
                 PAGE.replace("/en/Legislation/", "//bad.example/"), PAGE.replace("</p>", "", 1),
                 PAGE.replace("<footer>", '<a rel="next">'),
                 PAGE.replace("</html>", "<a class='next' href='?page=2'>More</a></html>"), PAGE.replace("EXAMPLE ACT", "OTHER ACT")):
        invoke("act", pages=[page], code=6)
    for text in ("", DETAILS.replace("In Force", "Repealed"), DETAILS.replace("2000", "2001"),
                 DETAILS.replace("legislation.nt.gov.au", "example.org"), DETAILS.replace("Agency:", "Dept:")):
        invoke(*args, pages=[PAGE, text], code=6)
    invoke("act", pages=[cli.nzfetch.Blocked("403")], code=4)
    invoke(*args, pages=[PAGE, cli.nzfetch.FetchError("timeout")], code=5)
    limited = invoke("act", pages=[cli.nzfetch.RateLimited("429", retry_after="20")], code=4)
    assert limited["error"]["retry_after"] == "20"


if __name__ == "__main__":
    assert cli.plain("Hawke’s  Bay – Türkiye") == cli.plain("Hawkes Bay-Turkiye") == "hawkes bay turkiye"
    checks()
    raise SystemExit(run_contract_test(SKILL))
