#!/usr/bin/env python3
"""Offline NSW court fees checks."""
import json

from smoke_test import PAGE, ROOT, cli, fixture, fixtures
from contract_test import audit_skill


if __name__ == "__main__":
    import cli
    assert cli.plain("Hawke’s  Bay–Ōtaki") == cli.plain("Hawkes Bay-Otaki") == "hawkes bay otaki"
    report = audit_skill(ROOT)
    fixtures()
    for page in ("", PAGE[:-12], PAGE.replace("<ol>", "<ul>"),
                 PAGE.replace("$179", ""), PAGE.replace("$358", ""),
                 PAGE.replace("-$14", "-"), PAGE.replace("plus $9", "plus"),
                 PAGE.replace("$236", ""), PAGE.replace("$117", ""),
                 PAGE.replace("$582", ""), PAGE.replace("$607", ""),
                 PAGE.replace("3%", ""), PAGE.replace("plus 3%", "plus 4%"),
                 PAGE.replace("3% levy", "levy"), PAGE.replace("plus 3%", "plus"),
                 PAGE.replace("Miscellaneous Fees", "New Fees"),
                 PAGE.replace("</html>", '<a rel="next">More</a></html>'),
                 PAGE.replace("</html>", '<a href="?p=2">Next</a></html>'),
                 PAGE.replace("July 2026", "July 2027"),
                 PAGE.replace("2026-08-11", "2099-08-11")):
        fixture(page, 6)
    assert "365 days" in fixture(PAGE.replace("July 2026", "July 2025"), 0)["meta"]["coverage"]
    fixture(PAGE, 2, "--section", "missing")
    fixture(PAGE, 2, "--search", " ")
    fixture(PAGE, 2, "--search", "unlisted")
    fixture(cli.nzfetch.Blocked("403"), 4)
    fixture(cli.nzfetch.FetchError("timeout"), 5)
    limited = fixture(cli.nzfetch.RateLimited("HTTP 429", retry_after="15"), 4)
    assert limited["error"]["retry_after"] == "15"
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
