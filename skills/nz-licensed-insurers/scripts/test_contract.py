#!/usr/bin/env python3
"""Check the insurer register without network access."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/insurers.html").read_text(encoding="utf-8")


def invoke(*args, expected=0, page=PAGE, failure=None, final_url=cli.SOURCE_URL, min_rows=3):
    out = io.StringIO()
    with patch.object(cli, "MIN_ROWS", min_rows), patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", final_url),
                         side_effect=failure) as fetch:
        clock.now.return_value = datetime(2026, 12, 24, tzinfo=cli.NZ)
        code = cli.main([*args, "--json"])
        if fetch.called:
            assert fetch.call_count == 1 and fetch.call_args.args[0] == cli.SOURCE_URL
            assert fetch.call_args.kwargs["headers"] == {"User-Agent": "RBNZ-Automated-Agent/TheColab/nz-licensed-insurers"}
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] == cli.SOURCE_URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_pagination():
    for link in ('<a rel="nofollow NEXT" href="more">More</a>',
                 '<link rel="prev" href="previous">',
                 '<a href="register-of-licensed-insurers?page=2">2</a>',
                 '<a href="?page=2">2</a>'):
        invoke(page=PAGE.replace("</html>", link + "</html>"), expected=6)
    invoke(final_url=cli.SOURCE_URL + "?page=2", expected=6)
    invoke("--name", "missing", final_url=cli.SOURCE_URL + "?search=other", expected=6)
    invoke(page=PAGE + '<a data-rel="next" href="https://[broken">News</a>')


def check_names():
    for name in ("Māori", "M&amacr;ori", "M&#x101;ori"):
        page = PAGE.replace("Test Three", name + " Three")
        for term in ("Maori", "MĀORI", "Ma\u0304ori"):
            rows = invoke("--name", term, page=page)["results"]
            assert [r["name"] for r in rows] == ["Māori Three"], rows
    register = (ROOT / "tests/fixtures/register-2026-12-15.html").read_text(encoding="utf-8")
    for query, legal in (("AIA NZ", "AIA New Zealand Limited"),
                         ("QBE Insurance Australia Ltd", "QBE Insurance (Australia) Limited"),
                         ("nib New Zealand", "nib nz limited"),
                         ("T & G Insurance", "T&G Insurance Limited"),
                         ("‘Co–operātive Life Ltd’", "Co-operative Life Limited")):
        rows = invoke("--name", query, page=register, min_rows=cli.MIN_ROWS)["results"]
        assert [r["name"] for r in rows] == [legal], rows


def check_partial():
    first, second, third = invoke()["results"]
    for page in (PAGE.replace("01/02/2019", "31/02/2019"), PAGE.replace("B++", "USD"),
                 PAGE.replace("B++", "BAD"),
                 PAGE.replace("<td>Y</td>", "", 1), PAGE.replace(">Y<", ">N<", 1)):
        data = invoke(page=page)
        assert data["results"] == [second, third]
        meta = data["meta"]
        assert meta["partial"] and meta["total"] == 3 and meta["returned"] == 2
        assert meta["skipped_count"] == 1 and meta["skipped_names"] == [first["name"]]
        assert "1" in meta["note"] and first["name"] in meta["note"]
        assert invoke("--name", "Example", page=page)["results"] == [second]
        for term in ("Alpha", "missing"):
            error = invoke("--name", term, page=page, expected=6)
            assert error["meta"]["skipped_names"] == [first["name"]]
    broken = PAGE.replace("Not required", "", 1).replace("Test Three", "")
    data = invoke(page=broken)
    assert data["results"] == [first]
    assert data["meta"]["skipped_names"] == ["Example Two", "row 3"]
    assert data["meta"]["skipped_count"] == 2
    assert not invoke()["meta"]["partial"]
    missing_name = PAGE.replace("<td>Alpha & Example</td>", "")
    assert invoke(page=missing_name)["meta"]["skipped_names"] == ["row 1"]
    # A broken row must not hide a duplicate of a readable insurer.
    duplicate = PAGE.replace("Test Three", "Alpha & Example").replace("B++", "USD")
    invoke("--name", "Alpha", page=duplicate, expected=6)


def check_fixture():
    check_pagination()
    check_names()
    check_partial()
    invoke("--name", "missing", page="<title>Website unavailable - Reserve Bank of New Zealand - Te Pūtea Matua</title>", expected=6)
    invoke("--name", "missing", final_url="https://www.rbnz.govt.nz/", expected=6)
    invoke(final_url=cli.SOURCE_URL.replace(".nz/", ".nz/en/") + "/")
    assert "stale" in invoke(page=PAGE.replace("2026", "2024"))["meta"]["note"]
    data = invoke()
    meta = data["meta"]
    assert meta["latest_data"] == "2026-12-15" and meta["paging_complete"]
    assert meta["total"] == meta["returned"] == 3 and "unknown" in meta["note"]
    first, second, third = data["results"]
    assert first["name"] == "Alpha & Example" and first["licence_effective"] == "2019-02-01"
    assert first["ratings"] == {"A.M. Best": "B++", "Standard & Poor's": "A", "Fitch": "AA-"}
    assert second["licence_note"] == cli.PROVISIONAL and second["exemptions"]["S60(2A)"] == "Y"
    assert second["ratings"]["Fitch"] == "Not required" and third["ratings"]["Fitch"] is None
    assert third["ratings"]["A.M. Best"] == "A +" and third["exemptions"]["S204(4)"] == "Y"
    assert invoke("--name", "EXAMPLE")["results"] == [first, second]
    register = (ROOT / "tests/fixtures/register-2026-12-15.html").read_text(encoding="utf-8")
    miss = invoke("--name", "ZZZZnomatch9999", page=register, min_rows=cli.MIN_ROWS)
    assert miss["results"] == [] and miss["meta"]["returned"] == 0
    assert miss["meta"]["total"] == 79 and miss["meta"]["paging_complete"]
    assert "Licensing unknown" in miss["meta"]["note"]
    assert invoke("--name", "Zurich", page=register, min_rows=cli.MIN_ROWS)["meta"]["returned"] == 1
    shortened = "\n".join(line for line in register.splitlines() if "Zurich" not in line)
    invoke("--name", "Zurich", page=shortened, min_rows=cli.MIN_ROWS, expected=6)
    invoke("--name", "missing", page=PAGE + "<a rel='next'>Next</a>", expected=6)
    invoke("--name", " ", expected=2)
    invoke("--page", "2", expected=2)
    for page in ("", PAGE[:-20], PAGE + PAGE, PAGE.replace("2026", "2027"),
                 PAGE.replace("15 December", "14 December"),
                 PAGE.replace("Fitch", "Agency"), PAGE.replace("S119", "S120"),
                 PAGE.replace("<td>Y</td>", ""), PAGE.replace(">Y<", ">N<"),
                 PAGE.replace("Example Two***", "Test Three***"), PAGE.replace("s246", "s247"),
                 PAGE.replace("Two***", "Two"), PAGE + '<a rel="next">Next</a>'):
        invoke("--name", "Example", page=page, expected=6)
    invoke(failure=cli.nzfetch.Blocked("blocked"), expected=4)
    invoke(failure=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert invoke(failure=limited, expected=4)["error"]["retry_after"] == "60"


assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27")
assert not cli.plain(" ’ ")

if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixture()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
