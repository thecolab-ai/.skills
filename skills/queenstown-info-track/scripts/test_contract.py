#!/usr/bin/env python3
"""Verify schedule structure, validity date and failure modes offline."""
import json
from pathlib import Path

import cli
from smoke_test import PAGE, LINES, check, fixtures
from contract_test import audit_skill


def checks():
    fixtures()
    for bad in ("", " ", "999", "Wellington"):
        check("--to", bad, code=2)
    check("--from", "Rees", "--to", "Dart", code=2)
    check(today="2027-05-01")
    old = check("--from", "Glénorchy", "--to", "Dart", today="2027-05-02")
    assert old["results"] and "Expired" in old["meta"]["note"]
    for page in ("", PAGE[:-8], PAGE + '<a rel="next">', PAGE + '<a href="/two"><span>Next</span></a>',
                 # A browser ends "<!-->" at once and shows this link.
                 PAGE.replace("</html>", '<!--><a href="?page=2">Next</a><!-- --></html>'),
                 PAGE.replace("vehicle change", "other"),
                 PAGE.replace("NZD", "AUD"), PAGE.replace("Service 2", "Fare")):
        check(page=page, code=6)
    for old, new in (("09:30", "09:65"), ("09:30", "07:30"), ("$70/50", ""), ("$70/50", "$70"),
                     ("<td>—</td>", ""), ("$70/50", "<del>$70/50</del>"),
                     ("<tr><td>", '<tr style="text-decoration:line-through"><td>')):
        d = check(page=PAGE.replace(old, new, 1))
        assert d["meta"]["partial"] and d["meta"]["skipped_count"] == 1
        assert d["meta"]["verified_routes"] == d["meta"]["returned"] == 5
        assert d["results"][0]["destination"] == "Dart"
    d = check(page=PAGE.replace(LINES[3], LINES[3]*2))
    assert d["meta"]["skipped_count"] == 2 and d["meta"]["returned"] == 5
    damaged = PAGE.replace("Service 1", "Other", 1)
    assert check(page=damaged)["meta"]["returned"] == 4
    check("--from", "Queenstown", page=damaged, code=6)
    for exc, code in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                      (cli.nzfetch.RateLimited("429", retry_after="45"), 4)):
        assert check(page=exc, code=code)["error"].get("retry_after") == exc.retry_after


if __name__ == "__main__":
    checks()
    report = audit_skill(Path(__file__).parents[1])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
