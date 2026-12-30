#!/usr/bin/env python3
"""Check start and duration lookup, exclusion and failure handling offline."""
import re
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import BODY, fixture

ARGS = ["--start", "2027-01-11"]


def invoke(code, body=BODY, args=ARGS, error=None, year=2027, final=cli.URL):
    out = io.StringIO()
    with (redirect_stdout(out), patch.object(cli, "datetime", wraps=datetime) as clock,
          patch.object(cli.nzfetch, "fetch_bytes", return_value=(body.encode(), "text/html", final), side_effect=error)):
        clock.now.return_value = datetime(year, 2, 7)
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    payload = json.loads(out.getvalue())
    assert payload["meta"]["retrieved_at"].endswith("Z") and payload["meta"]["publisher"] == cli.OWNER
    assert payload["meta"]["source_url"] == cli.URL
    if code:
        assert payload["error"]["code"] == code and not payload["results"]
    return payload


def check():
    fixture()
    empty = re.sub(r"<tr><td>\d.*?</tr>", "", BODY)
    assert invoke(0, empty)["results"] == []
    invoke(2, empty, ["--start", "2027-04"])
    with (patch.object(cli.nzfetch, "fetch_bytes", return_value=(empty.encode(), "text/html", cli.URL)),
          redirect_stdout(io.StringIO()) as out):
        assert cli.main(ARGS) == 0 and "No starts listed" in out.getvalue()
    invoke(6, empty.replace("</html>", "<a rel='next'></a></html>"))
    invoke(6, BODY.replace("</html>", '<a rel="next"></a></html>'))
    mixed = re.sub(r"<tr><td>08 Feb.*?</tr>", "", BODY)
    assert invoke(0, mixed, ["--start", "2027-02"])["results"] == []
    result = invoke(0, mixed)
    assert len(result["results"]) == 2 and result["meta"]["partial"]
    assert "February 2027" in result["meta"]["notice"]
    invoke(6, mixed.replace("</tbody>", "Unable to load</tbody>"))
    invoke(6, final=cli.URL + "maintenance")
    invoke(0, final=cli.URL.rstrip("/"))
    invoke(6, empty.replace("</tbody>", "Unable to load</tbody>"))
    invoke(6, BODY.replace("<tr><td>", "<row><td>"))
    result = invoke(0)
    assert result["meta"]["total"] == 2 and result["meta"]["listed"] == 4
    assert result["meta"]["paging_complete"]
    assert result["results"][0]["past_dates"] == ["withdraw_with_refund_by"]
    assert result["results"][1]["past_dates"] == []
    row, = invoke(0, args=["--start", "2027-01", "--weeks", "12"])["results"]
    assert row["end"] == "2027-04-04"
    assert "Old calendar" in invoke(0, year=2029)["meta"]["notice"]
    for old, new in (("</html>", ""), ("with no refund", "with refund"), ("February", "March"),
                     ("does not include", "includes"), ("</table>", "")):
        invoke(6, BODY.replace(old, new))
    for old, new in (("18 Mar", "01 Jan"), ("12</td>", "10</td>"), ("<td>18 Mar 2027</td>", "")):
        damaged = BODY.replace(old, new)
        result = invoke(0, damaged)
        assert [r["duration_weeks"] for r in result["results"]] == [8]
        meta = result["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["listed"] == 4
        assert "11 Jan 2027" in meta["skipped"][0] and "Skipped 1" in meta["notice"]
        invoke(6, damaged, [*ARGS, "--weeks", "12"])
    for old, new in (("08 Feb", "08 Mar"), ("14 Feb 2027", "")):
        damaged = BODY.replace(old, new)
        assert invoke(0, damaged)["meta"]["returned"] == 2
        invoke(6, damaged, ["--start", "2027-02"])
    row = re.search(r"<tr><td>11 Jan 2027</td><td>12.*?</tr>", BODY).group()
    assert invoke(0, BODY.replace(row, row + row))["meta"]["skipped_count"] == 1
    conflict = BODY.replace(row, row + row.replace("18 Mar", "17 Mar"))
    assert invoke(0, conflict)["meta"]["skipped_count"] == 2
    invoke(6, conflict, [*ARGS, "--weeks", "12"])
    invoke(6, BODY.replace("<table>", "<table hidden>"))
    invoke(6, BODY.replace("<tbody>", '<tbody style="display: none">'))
    invoke(6, BODY.replace("<tr><th>", "<tr hidden><th>", 1))
    assert invoke(0, BODY.replace("<td>", '<td style="overflow: hidden">'))["meta"]["returned"] == 2
    for withdrawn in (row.replace("18 Mar 2027", "<del>18 Mar 2027</del>"),
                      row.replace("<tr>", "<tr hidden>"),
                      row.replace("<td>07 Feb", '<td style="display:none">07 Feb')):
        changed = BODY.replace(row, withdrawn)
        assert invoke(0, changed)["meta"]["skipped_count"] == 1
        invoke(6, changed, [*ARGS, "--weeks", "12"])
    invoke(6, BODY.replace("</tbody>", "Unable to load</tbody>"))
    invoke(6, "")
    invoke(6, BODY.split("<tr><th>Course start in March")[0] + "</tbody></table></html>")
    for args in ([], ["--start", "2027-02-31"], ["--start", "2027-05"], [*ARGS, "--weeks", "9"],
                 [*ARGS, "--weeks", "0"], [*ARGS, "--page", "2"]):
        invoke(2, args=args)
    invoke(4, error=cli.nzfetch.Blocked("refused"))
    limited = invoke(4, error=cli.nzfetch.RateLimited("HTTP 429", retry_after="35"))
    assert limited["error"]["retry_after"] == "35"
    invoke(5, error=cli.nzfetch.FetchError("timeout"))


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    check()
    print(json.dumps(result, ensure_ascii=False))
    raise SystemExit(0 if result["ok"] else 1)
