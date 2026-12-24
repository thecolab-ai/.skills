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


def probe(expected, page, origin="cape-jervis", failure=None):
    with patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=failure), \
            redirect_stdout(io.StringIO()) as out:
        code = cli.main([origin, "--json"])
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
    found = probe(0, page, "penneshaw")
    assert found["meta"]["total"] == 11 and found["results"][0]["origin"] == "Penneshaw"
    assert found["results"][5]["frequency"] == "Mon-Fri"
    assert probe(0, page.replace("11:15 am", "12:15 pm"))["results"][-1]["departure"] == "12:15"
    probe(2, page, "unknown")
    probe(6, "")
    for old, new in (("</html>", ""), ("2025", "2999"), ("2025", "2024"),
                     ("Frequency", "Cost"), ("<tr>", ""), ("Daily", "Holidays"),
                     ("Penneshaw", "Cape Jervis"), ("To Kangaroo", "From Kangaroo"),
                     ("*Meets", "*Except"), ("minimum", "maximum"), ("<html>", '<html><a rel="next">')):
        assert old in page
        probe(6, page.replace(old, new, 1))
    probe(4, page, failure=cli.nzfetch.Blocked("403"))
    limited = probe(4, page, failure=cli.nzfetch.RateLimited("429", retry_after="60"))
    assert limited["error"]["retry_after"] == "60"
    probe(5, page, failure=cli.nzfetch.FetchError("timeout"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
