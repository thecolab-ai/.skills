#!/usr/bin/env python3
"""Offline Bruny fare and failure checks."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import fixture
from contract_test import audit_skill


def probe(expected, page, table="visitor", failure=None, now="2026-12-23"):
    with patch.object(cli, "datetime", wraps=datetime) as clock, \
            patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=failure), \
            redirect_stdout(io.StringIO()) as out:
        clock.now.return_value = datetime.fromisoformat(now + "T12:00:00+00:00")
        code = cli.main([table, "--json"])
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
    assert probe(0, page, "wide")["meta"]["total"] == 6
    assert probe(0, page, "concessions")["meta"]["latest_data"] == "2026-09-28"
    probe(2, page, "unknown")
    probe(6, "")
    probe(6, page, now="2027-05-01")
    probe(6, page, now="2026-09-27")
    for old, new in (("</html>", ""), ("2026", "2027"), ("Regular return", "One way"),
                     ("<tr>", ""), ("$12.34", "TBC"), ("$12.34", ""),
                     ("wider than", "under"), ("no refund", "refund"), ("<html>", '<html><a rel="next">'),
                     ("<html>", "<html><link href='?page=2' rel=next>"),
                     ("<html>", '<html><a href="?page=2">Next</a>')):
        assert old in page
        probe(6, page.replace(old, new, 1))
    probe(4, page, failure=cli.nzfetch.Blocked("403"))
    limited = probe(4, page, failure=cli.nzfetch.RateLimited("429", retry_after="60"))
    assert limited["error"]["retry_after"] == "60"
    probe(5, page, failure=cli.nzfetch.FetchError("timeout"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
