#!/usr/bin/env python3
"""Verify schedule and notice handling without network access."""
import re
from unittest.mock import patch

import cli
from smoke_test import PAGE, NOTICE, NOW, ROOT, fixtures
from contract_test import run_contract_test


def check(code, args=(), page=PAGE, article=NOTICE, now=NOW):
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[page, article]), patch.object(cli.nztime, "now", return_value=now):
        data = cli.run([*args, "--json"])
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.URL
    assert data.get("error", {}).get("code", 0) == code, data
    if code:
        assert data["results"] == []
    return data


def checks():
    fixtures()
    data = check(0, ["--suburb", "THRĒE", "--day", "wednesday"])
    assert data["meta"]["returned"] == 2 and data["meta"]["total"] == 7
    assert data["meta"]["latest_data"] == "2024-12-12" and data["meta"]["paging_complete"]
    assert check(0, now=NOW.replace(day=7))["meta"]["service_break"]["past_break"]
    assert not check(0, now=NOW.replace(year=2024, month=12, day=20))["meta"]["service_break"]["break_in_effect"]
    assert check(0, page=re.sub("<a .*?</a>", "", PAGE, flags=re.S))["meta"]["service_break"] is None
    for args in (["--suburb", "absent"], ["--day", "Sunday"], ["--day", "Friday", "--suburb", "one"],
                 ["--page", "2"], ["--suburb", ""]):
        check(2, args)
    for old, new in (("Tues:", "Unknown:"), ("12.00pm", "12.00am"), ("<br />Test shops", ""),
                     ("12 Dec 2024", "12 Dec 2025"), ("</td>", ""), ("r1c1", "r1c2"),
                     ("</table>", ""), ("Sat:", "Mon:"), ("article/", "login/"), ("</html>", ""),
                     ("Location</th>", "Title</th>"), ("<html>", '<html><a rel="next">'),
                     ("</html>", '<a class="next" href="/more">2</a></html>')):
        check(6, page=PAGE.replace(old, new, 1))
    for old, new in (("Friday", "Thursday"), ("Tuesday", "Monday"), ("Bookbus", "Branch"),
                     ("2024-12-14", "2027-01-01"), ("7 January 2025", "2 January 2024"), ("</html>", "")):
        check(6, article=NOTICE.replace(old, new, 1))
    check(6, page="")
    check(4, article=cli.nzfetch.Blocked("403"))
    assert check(4, page=cli.nzfetch.RateLimited("429", retry_after="15"))["error"]["retry_after"] == "15"
    check(5, article=cli.nzfetch.FetchError("timeout"))


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert not cli.plain(" ’ ")
    checks()
    raise SystemExit(run_contract_test(ROOT))
