#!/usr/bin/env python3
"""Offline standard timetable and failure checks."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import fixture
from contract_test import audit_skill


def probe(expected, page, mode="passenger", failure=None):
    with patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=failure), \
            redirect_stdout(io.StringIO()) as out:
        code = cli.main([mode, "--json"])
    result = json.loads(out.getvalue())
    assert code == expected, result
    assert result["meta"]["source_url"] == cli.URL and result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and result["results"] == []
    return result


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    page = fixture()
    answer = probe(0, page)
    assert answer["meta"]["page_date"] == answer["meta"].get("latest_data") == "2026-12-14T07:57:26+10:30"
    with patch.object(cli.nzfetch, "fetch_text", return_value=page), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["vehicle"]) == 0
    assert "2026-12-14T07:57:26+10:30" in out.getvalue()
    found = answer["results"]
    assert found[26]["restriction"] == "Friday, Saturday and Sunday only"
    assert found[-1]["restriction"] == "Does not have a connecting bus service at Dunwich"
    assert probe(0, page, "vehicle")["meta"]["total"] == 20
    base = page.split("<span>Passenger Ferry Timetable -")[0] + "<h2>FAQs</h2></html>"
    assert len(probe(0, base)["results"]) == 28
    probe(2, page, "unknown")
    probe(6, "")
    for old, new in (("</html>", ""), ("2026-12-14", "2999-12-14"), ("+10:30", ""),
                     ("dateModified", "other"), ("timetable/", "another/"), ("Friday,", "Tuesday,"), ("Departs Dunwich", "Arrives Dunwich"),
                     ("<tr>", ""), ("5:03am", "15:03am"), (" (M)", " (V)"), ("5.37am", ""),
                     ("Christmas Day only", "every day"), ("<html>", '<html><a rel="next">')):
        assert old in page
        probe(6, page.replace(old, new, 1))
    probe(4, page, failure=cli.nzfetch.Blocked("403"))
    limited = probe(4, page, failure=cli.nzfetch.RateLimited("429", retry_after="60"))
    assert limited["error"]["retry_after"] == "60"
    probe(5, page, failure=cli.nzfetch.FetchError("timeout"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
