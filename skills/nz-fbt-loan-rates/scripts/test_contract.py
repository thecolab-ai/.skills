#!/usr/bin/env python3
"""Offline IRD parser and CLI contracts."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/fbt.html").read_text(encoding="utf-8")


def invoke(*args, expected=0, page=PAGE, failure=None, final=cli.SOURCE_URL):
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", final), side_effect=failure):
        clock.now.return_value = datetime(2026, 12, 23, tzinfo=cli.NZ)
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] == cli.SOURCE_URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_fixture():
    invoke(final=cli.SOURCE_URL + "/")
    invoke(final=cli.SOURCE_URL + "/other", expected=6)
    invoke(page=PAGE.replace("</html>", "<a rel = 'next'>Next</a></html>"), expected=6)
    data = invoke()
    meta = data["meta"]
    assert meta["published"] == meta["returned"] == 13 and meta["paging_complete"]
    assert meta["latest_data"] == "2026-11-24" and meta["unit"] == "percent"
    assert data["results"][0]["through"] is None
    assert "1 month before the quarter begins" in meta["rate_changes"][0]
    assert "1 month before the quarter ends" in meta["rate_changes"][1]
    varied = PAGE.replace("Quarter", "“Quārter”").replace("1 January 2027", "1 Jānuary 2027")
    assert invoke("--on", "“2027–01–01”", page=varied)["results"][0]["rate_percent"] == "6.32"
    assert "2 months" in invoke(page=PAGE.replace("1 month", "2 months"))["meta"]["rate_changes"][1]
    invoke(page=PAGE.replace("Reduced rate", "Different rule"), expected=6)
    for broken, label, day in [
        (PAGE.replace("6.32", "6%"), "From 1 January 2027", "2027-01-01"),
        (PAGE.replace("<td>6.07</td>", ""), "1 October 2026 to 31 December 2026", "2026-10-01"),
        (PAGE.replace("1 July 2020", "2 July 2020"), "2 July 2020 to 30 June 2022", "2021-08-15"),
        (PAGE.replace("30 September 2026", "1 October 2026"), "1 January 2026 to 1 October 2026", "2026-03-01"),
        (PAGE.replace("From ", "To "), "To 1 January 2027", "2027-01-01"),
    ]:
        partial = invoke(page=broken)
        assert partial["meta"]["skipped"] == 1 and partial["meta"]["skipped_rows"] == [label]
        assert partial["meta"]["published"] == 13 and len(partial["results"]) == 12
        assert invoke("--on", "2024-02-29", page=broken)["results"][0]["rate_percent"] == "8.41"
        assert label in invoke("--on", day, page=broken, expected=6)["error"]["message"]
    invoke(page=PAGE.replace("From 1 January 2027", "1 January 2027 to 31 March 2027"), expected=6)
    bad = PAGE.replace("<td>6.07</td>", "<td>?</td>")
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=(bad.encode(), "", cli.SOURCE_URL)):
        clock.now.return_value = datetime(2026, 12, 23, tzinfo=cli.NZ)
        assert cli.main([]) == 0
    assert "Skipped 1" in out.getvalue() and "1 October 2026" in out.getvalue() and "Reduced rate" in out.getvalue()
    for day, rate in [("2016-01-01", "5.77"), ("2021-08-15", "4.50"), ("2026-09-30", "5.77"),
                      ("2026-10-01", "6.07"), ("2026-12-31", "6.07"), ("2027-01-01", "6.32"),
                      ("2027-03-31", "6.32")]:
        result = invoke("--on", day)
        assert result["meta"]["returned"] == 1 and result["meta"]["on"] == day
        assert result["results"][0]["rate_percent"] == rate
    for day in ("2027-04-01", "2015-12-31", "2026-02-29", "unknown", "20261101"):
        invoke("--on", day, expected=2)
    invoke("--page", "2", expected=2)
    for rel in ("nofollow NeXt", "prev", "alternate prev"):
        invoke(page=PAGE.replace("</html>", f'<a rel="{rel}" href="?page=2">More</a></html>'), expected=6)
    invoke(page=PAGE.replace("1 October 2026 to 31 December 2026", "From 1 October 2026"), expected=6)
    # There must still be room for at least one quarter per unreadable period.
    missing = PAGE.replace("1 July 2020 to 30 June 2022", "unknown")
    invoke(page=missing.replace("30 June 2020", "30 June 2022"), expected=6)
    invoke("--on", "2027-01-01", page=PAGE.replace("January 2027", "January 20’27"), expected=6)
    assert "over 180" in invoke(page=PAGE.replace("24 Nov 2026", "24 Nov 2025"))["meta"]["notice"]
    for page in ("", PAGE[:-20], PAGE + PAGE, PAGE.replace("24 Nov 2026", "24 Nov 2027"), PAGE.replace("Rate (%)", "Amount"),
                 PAGE.replace("6.07", ""), PAGE.replace("1 October 2026", "1 July 2026"),
                 PAGE.replace("31 December 2026", "30 December 2026"), PAGE.replace("2016", "2017"),
                 PAGE.replace("</tr>", "", 1), PAGE + '<a rel="next">Next</a>'):
        invoke("--on", "2026-10-01", page=page, expected=6)
    invoke(failure=cli.nzfetch.Blocked("blocked"), expected=4)
    invoke(failure=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert invoke(failure=limited, expected=4)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixture()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
