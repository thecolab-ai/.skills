#!/usr/bin/env python3
"""Offline DAFF monthly directory and merged test table checks."""
import io
import re
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests/fixtures"
INDEX = (FIX / "index.html").read_text()
PAGE = (FIX / "october2026.html").read_text()


def run(*args, code=0, responses=None, today="2026-12-23"):
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli, "fetch_text", side_effect=responses or [INDEX, PAGE]):
        clock.now.return_value = datetime.fromisoformat(today)
        assert cli.main([*args, "--json"]) == code
    result = json.loads(out.getvalue())
    assert result["meta"]["source_url"].startswith(cli.SOURCE) and result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and not result["results"]
    return result


def fixtures():
    data = run()
    meta = data["meta"]
    assert meta["latest_data"] == "2026-10" and meta["report_updated"] == "2026-12-07"
    assert meta["total"] == meta["returned"] == 5 and meta["paging_complete"]
    assert data["results"][0]["result_units"] == "n/a"
    assert data["results"][1]["producer"] == "Vina H&T Trading Company"
    rows = run("--month", "2026-10", "--search", "french BEANS")["results"]
    assert [r["result_units"] for r in rows] == ["0.28 mg/kg", "0.21 mg/kg", "0.05 mg/kg"]
    assert all(r["category"].endswith("20945") and r["date_of_fail"] == "2026-10-06" for r in rows)
    assert len(run("--search", "2026-10-06")["results"]) == 3
    for day in ("6/10/2026", "06/10/2026", "2026–10–06"):
        assert run("--search", day)["results"] == rows
    assert "Invalid failure date" in run("--search", "32/10/2026", code=2)["error"]["message"]
    assert run("--search", "HO 19361")["results"] == data["results"][1:2]
    assert run("--search", "Holding order #20945")["results"] == rows
    run("--search", "HO 1936", code=2)
    assert run("--month", "2026–10", "--search", "‘Frēnch–beans’")["results"] == rows
    old_link = f'<a href="{cli.PATH}/oct-2025">October 2025</a>'
    archive = INDEX.replace("</html>", old_link + "</html>")
    # A bad archive label must not break lookups in the original twelve months.
    damaged_archive = archive.replace("October 2025", "Octoberr 2025")
    assert run(responses=[damaged_archive, PAGE])["results"] == data["results"]
    assert run("--month", "2026-10", responses=[damaged_archive, PAGE])["results"] == data["results"]
    run("--month", "2025-10", responses=[damaged_archive], code=6)
    old_page = PAGE.replace("October 2026", "October 2025").replace("/10/2026", "/10/2025")
    old_page = old_page.replace("2/10/2025", "22/09/2025")
    older = run("--month", "2025-10", responses=[archive, old_page])
    assert older["meta"]["source_url"].endswith("/oct-2025") and len(older["results"]) == 5
    assert older["results"][0]["prior_month"] and older["results"][0]["date_of_fail"] == "2025-09-22"
    assert "rows [1]" in older["meta"]["warning"] and not older["results"][1]["prior_month"]
    run("--month", "2025-10", responses=[archive, PAGE], code=6)
    with patch.object(cli, "fetch_text", side_effect=[archive, old_page]), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--month", "2025-10"]) == 0
        assert "Earlier failure dates" in out.getvalue() and "2025-09-22 | Classic malt" in out.getvalue()
    run("--search", "2026 10 06", code=2)
    page = PAGE.replace("County of origin", "Country of origin").replace("0.21 mg/kg", "&nbsp;")
    assert run(responses=[INDEX, page])["results"][3]["result_units"] is None


def hostile():
    empty = re.sub("<tbody>.*?</tbody>", "<tbody></tbody>", PAGE, flags=re.S)
    run(responses=[INDEX, PAGE.replace("<html>", "<html><link rel = 'next'>")], code=6)
    for page in (empty, empty.replace("</tbody>", "unavailable</tbody>"), PAGE.replace("<tr", "<other")):
        run(responses=[INDEX, page], code=6)
    for args in [("--month", "2026-13"), ("--month", "2000-01"), ("--search", "  "), ("--search", "nomatch")]:
        run(*args, code=2)
    for old, new in [("October 2026", "August 2026"), ("Product description", "Other"),
                     ('rowspan="3"', 'rowspan="6"'), ("</html>", ""), ("2026-12-07T", "2027-12-07T")]:
        run(responses=[INDEX, PAGE.replace(old, new)], code=6)
    for old, new in [("2/10/2026", "2/10/2027"), ("<td>n/a</td>", "")]:
        meta = run(responses=[INDEX, PAGE.replace(old, new)])["meta"]
        assert meta["partial"] and meta["returned"] == 4 and meta["skipped"][0]["row"] == 1
    for change in ("<td>n/a", '<td colspan="2">n/a</td>'):
        damaged = PAGE.replace("<td>n/a</td>", change)
        assert run(responses=[INDEX, damaged])["meta"]["skipped_count"] == 1
        assert run("--search", "Classic malt", responses=[INDEX, damaged], code=6)["meta"]["skipped"][0]["row"] == 1
    for broken in (PAGE.replace("<td>0.28 mg/kg</td>", ""), PAGE.replace('rowspan="3"', 'rowspan="?"', 1)):
        safe = run(responses=[INDEX, broken])
        assert [r["row"] for r in safe["results"]] == [1, 2] and safe["meta"]["skipped_count"] == 3
    damaged = run(responses=[INDEX, PAGE.replace("India Exports", "India \ufffd")])
    assert damaged["meta"]["skipped"][0]["product"].startswith("Classic malt") and len(damaged["results"]) == 4
    run(responses=[INDEX.replace("October 2026", "September 2026")], code=6)
    assert "125 days" in run(today="2027-04-15")["meta"]["warning"]
    run("--month", "2026-10", today="2027-04-15")
    run(responses=[cli.nzfetch.Blocked("403")], code=4)
    run(responses=[cli.nzfetch.FetchError("timeout")], code=5)
    limited = cli.nzfetch.RateLimited("429", retry_after="60")
    assert run(responses=[INDEX, limited], code=4)["error"]["retry_after"] == "60"


def check_redirects():
    url = cli.SOURCE + "/october2026"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "text/html", url + "/")):
        assert cli.fetch_text(url) == "page"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "text/html", url.rsplit("/", 1)[0])):
        try:
            cli.fetch_text(url)
        except ValueError as exc:
            assert "Redirect" in str(exc)
        else:
            raise AssertionError("Redirect to parent page accepted")


if __name__ == "__main__":
    check_redirects()
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay-Cafe")
    assert cli.plain("2026–27") == cli.plain("2026-27")
    assert not cli.plain(" ’ ")
    report = audit_skill(ROOT)
    fixtures()
    hostile()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
