#!/usr/bin/env python3
"""Check the child support expenditure tables without network access."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/bands.html").read_text(encoding="utf-8")


def invoke(*args, expected=0, page=PAGE, failure=None, final=cli.SOURCE_URL, on=(2026, 12, 24)):
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", final), side_effect=failure):
        clock.now.return_value = datetime(*on, tzinfo=cli.NZ)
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
    assert meta["applies_from"] == "2026-04-01" and meta["applies_to"] == "2027-03-31"
    assert meta["latest_data"] == "2026-12-11" and meta["currency"] == "NZD"
    assert meta["total"] == meta["returned"] == 12 and meta["paging_complete"]
    young = invoke("--age", "under13")["results"]
    assert len(young) == 6 and young[0]["expenditure"]["1 child"] == "17 cents for each dollar"
    older = invoke("--age", "13plus", on=(2027, 3, 31))["results"]
    assert len(older) == 6 and older[-1]["expenditure"]["3 or more children"] == "$61,019"
    assert older[2]["expenditure"]["2 children"] == "$24,494 plus 25 cents for each dollar over $85,942"
    assert meta["table_year"] == "2027"
    for label in ("‘13–plūs’", "13+", "Children aged 13 and over"):
        column = invoke("--age", label, "--children", "2")
        assert column["meta"]["child_count_heading"] == "2 children"
        assert column["results"][-1]["expenditure"] == {"2 children": "$49,417"}
    assert invoke("--age", "12 and under", "--children", "1")["results"][0]["expenditure"] == {
        "1 child": "17 cents for each dollar"}
    for count in ("3+", "3 or more", "4"):
        both = invoke("--children", count)["results"]
        assert len(both) == 12 and both[-1]["expenditure"] == {"3 or more children": "$61,019"}
    for count in ("0", "-1", "unknown", "–2", "‘−1’", "2–", "&#x2212;3"):
        invoke("--children", count, expected=2)
    invoke("--age", "12", expected=2)
    invoke("--page", "2", expected=2)
    assert "expired" in invoke(on=(2027, 4, 1))["meta"]["notice"]
    assert "over 450" in invoke(page=PAGE.replace("11 Dec 2026", "11 Dec 2024"))["meta"]["notice"]
    for page in ("", PAGE[:-20], PAGE + PAGE, PAGE.replace("11 Dec 2026", "11 Dec 2027"), PAGE.replace("1 April", "1 June"),
                 PAGE.replace("aged 13", "aged 14"), PAGE.replace("2 children", "5 children"),
                 PAGE.replace("$42,971", "$42,970"),
                 PAGE.replace('conditional-text="0"', 'conditional-text="1"', 1),
                 PAGE + '<a rel="next">Next</a>'):
        invoke("--age", "13plus", page=page, expected=6)
    broken = PAGE.replace("$61,019", "")
    for page, band in ((broken, "$214,855"), (PAGE.replace("2 children", "5 children", 1), "$0.00"),
                       (PAGE.replace("over $85,942", "over $85,940", 1), "$85,942")):
        partial = invoke(page=page)
        assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1
        assert band in partial["meta"]["skipped"][0] and len(partial["results"]) == 11
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(broken.encode(), "", cli.SOURCE_URL)), \
            redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--age", "13plus", "--children", "2 children"]) == 0
    assert "5 of 6" in out.getvalue() and "Partial, skipped | 1" in out.getvalue()
    assert "Children aged 13 and over, $214,855" in out.getvalue()
    assert "Income band | 2 children" in out.getvalue() and "1 child" not in out.getvalue()
    invoke(failure=cli.nzfetch.Blocked("blocked"), expected=4)
    invoke(failure=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert invoke(failure=limited, expected=4)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixture()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
