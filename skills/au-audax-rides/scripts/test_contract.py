#!/usr/bin/env python3
"""Offline register checks."""
from contextlib import redirect_stdout
from datetime import date
from io import StringIO
import json
from zoneinfo import ZoneInfoNotFoundError
from unittest.mock import patch

import cli
from smoke_test import PAGE, ROOT, TODAY, fixture
from contract_test import run_contract_test


def run(*args, page=PAGE, final=cli.URL, code=0, today=TODAY):
    reply = page if isinstance(page, Exception) else (page.encode(), "text/html", final)
    out = StringIO()
    with (patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]),
          patch.object(cli, "sydney_today", return_value=today), redirect_stdout(out)):
        assert cli.main([*args, "--json"]) == code
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def check():
    fixture()
    with (patch.object(cli, "ZoneInfo", side_effect=ZoneInfoNotFoundError("Australia/Sydney")),
          patch.object(cli.nzfetch, "fetch_bytes", return_value=(PAGE.encode(), "text/html", cli.URL))):
        assert cli.lookup([])["error"]["code"] == 3
    assert run()["meta"]["total"] == 2
    exact = run("--region", "nsw", "--name", "& TEST", "--on", "2026-12-31")
    assert exact["results"][0]["event_status"] == "Scheduled Cancelled"
    assert exact["meta"]["returned"] == 1 and exact["meta"]["paging_complete"]
    for args in (("--page", "2"), ("--region", "ZZZ"), ("--name", " "), ("--name", "absent"),
                 ("--on", "2026-02-29"), ("--on", "2026-12-30"), ("--region", "WA")):
        run(*args, code=2)
    for old, new in (("Event Status", "Status"), ("1 month</option>", "2 months</option>"),
                     ("</html>", ""), ("<html>", '<a rel="next">'), ("<tbody", "<tbody hidden"),
                     ("2026-12-23", "2026-12-25"), ("123", "101")):
        run(page=PAGE.replace(old, new), code=6)
    assert "more than a day" in str(run(today=date(2026, 12, 25)))
    for old, new in (("Cancelled", ""), ("Cancelled", " "), ("Cancelled", "\n"),
                     ("Cancelled", "&nbsp;"), ("Cancelled", "Canc&#xfffd;lled"), ("Scheduled", "&nbsp;"), ("Example &amp; Test", ""), ("06:30", "24:10"),
                     ("Last Quarter Moon", "Moved to 2027-01-03"),
                     ("06:30", "06:30 &lt;Moved&gt;"),
                     ("2026-12-31", "2027-02-01"), ('data-id="123"', 'data-id="444"'),
                     ("Scheduled", "<del>Scheduled</del>"), ("NSW", "ZZ")):
        bad = PAGE.replace(old, new)
        result = run(page=bad)
        meta = result["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["skipped"][0]["event_id"] == "123"
        assert result["results"][0]["event_id"] == "101" and meta["returned"] == 1
        run("--region", "NSW", page=bad, code=6)
    for extra in ('<link rel = "alternate NEXT" href="?p=2"></html>', '<a rel=next href="?p=2"></a></html>'):
        run(page=PAGE.replace("</html>", extra), code=6)
    run(final=cli.URL.rstrip("/"))
    run(code=6, final=cli.URL + "/other")
    run(page=cli.nzfetch.Blocked("403"), code=4)
    run(page=cli.nzfetch.FetchError("unavailable"), code=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="25")
    assert run(page=limited, code=4)["error"]["retry_after"] == "25"


if __name__ == "__main__":
    import re
    page = re.sub(r"(<tbody[^>]*>).*?</tbody>", r"\1</tbody>", PAGE, flags=re.S)
    run(page=page, code=6)
    assert not cli.age_warning(1)
    assert "This register starts more than a day ago" in cli.age_warning(2)
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain(" ’ ") == ""
    check()
    raise SystemExit(run_contract_test(ROOT))
