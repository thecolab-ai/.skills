#!/usr/bin/env python3
"""Check date discovery, sheet structure, exact filters and failures offline."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
from unittest.mock import patch

import cli
from smoke_test import ROOT, ARGS, PAGE, ROWS, fixtures, workbook
from contract_test import audit_skill


def check(code=0, args=ARGS, page=PAGE, body=None):
    if body is None:
        body = workbook()
    output = io.StringIO()
    reply = body if isinstance(body, Exception) else (body, "", "")
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[page]), \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]), redirect_stdout(output):
        assert cli.main([*args, "--json"]) == code, output.getvalue()
    data = json.loads(output.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.BASE)
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def main():
    fixtures()
    data = check()
    assert data["meta"]["paging_complete"] and data["meta"]["returned"] == 2
    assert data["meta"]["sheet"] == "Japan" and data["meta"]["source_url"].endswith(".xlsx")
    for args in ([], ["unknown", *ARGS[1:]], [*ARGS[:2], "ca", "2022"], ["japan", " ", "Car", "2022"],
                 [*ARGS[:3], "203x"], [*ARGS[:3], "1980"], ["japan", "else", "Car", "2022"]):
        check(2, args)
    check(6, ["other", *ARGS[1:]])
    for page in ("", PAGE * 2, PAGE.replace("href", "data"), PAGE[:-15] + '20000101.xlsx">',
                 PAGE[:-15] + '20991231.xlsx">'):
        check(6, page=page)
    for body in (b"html", workbook()[:-42], workbook(ROWS[:1], "A1:W1"), workbook(ROWS[:-1])):
        check(6, body=body)
    for index, col, value in ((0, "M", "CO2"), (1, "H", 0), (3, "M", -1), (2, "B", ""), (4, "J", None)):
        rows = deepcopy(ROWS)
        if value is None:
            del rows[index][col]
        else:
            rows[index][col] = value
        check(6, body=workbook(rows))
    check(4, page=cli.nzfetch.Blocked("403"))
    limited = check(4, body=cli.nzfetch.RateLimited("429", retry_after="15"))
    assert limited["error"]["retry_after"] == "15"
    check(5, body=cli.nzfetch.FetchError("timeout"))


if __name__ == "__main__":
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        raise SystemExit(1)
    main()
    print("[PASS] dates, workbook records, groups, invalid queries and source failures")
