#!/usr/bin/env python3
"""Offline ACIAR checks."""
from datetime import date
import json
from pathlib import Path

import cli
from smoke_test import PAGE, fixtures, invoke
from contract_test import audit_skill


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    assert report["ok"], report
    fixtures()
    code = "TEST/2024/006"
    for args in ([""], ["../2024/006"], ["TEST-2024/006"], ["TEST/2024/6"], [code, "--page", "2"]):
        invoke(*args, code=2)
    for page in ("", PAGE[:-15], PAGE.replace("<h1>", '<a rel="next"><h1>'),
                 PAGE.replace(code, "TEST/2024/005"), PAGE.replace("test-2024", "test-2019"),
                 PAGE.replace("AUD", "USD"), PAGE.replace("123,456", "0"),
                 PAGE.replace("Budget", "Spent"), PAGE.replace("Mar 2027", "May 2027"),
                 PAGE.replace("123,456", "<del>123,456</del>"), PAGE.replace("2026-03-19", "2021-03-19"),
                 PAGE.replace("</html>", '<a aria-label="Next page" href="?page=2">&gt;</a></html>')):
        invoke(code, page=page, code=6)
    for page in (PAGE.replace("<h1>", "<h1><del>Old</del> New "),
                 PAGE.replace("</a></div></div>", '</a></div><div class="field__item">Second Institute</div></div>')):
        invoke(code, page=page, code=6)
    past, = invoke(code, today=date(2028, 1, 1))["results"]
    assert len(past["warnings"]) == 2
    no_org = "\n".join(line for line in PAGE.splitlines() if "Commissioned organisation" not in line)
    missing, = invoke(code, page=no_org)["results"]
    assert missing["commissioned_organisation"] is None and missing["warnings"]
    missing_page = cli.nzfetch.FetchError("404")
    missing_page.status = 404
    invoke(code, page=missing_page, code=2)
    invoke(code, page=cli.nzfetch.Blocked("403"), code=4)
    invoke(code, page=cli.nzfetch.FetchError("timeout"), code=5)
    limited = invoke(code, page=cli.nzfetch.RateLimited("429", retry_after="9"), code=4)
    assert limited["error"]["retry_after"] == "9"
    print(json.dumps(report))


if __name__ == "__main__":
    main()
