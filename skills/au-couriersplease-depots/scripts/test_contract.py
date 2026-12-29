#!/usr/bin/env python3
"""Offline directory consistency and query checks."""
import io
import json
import re
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import NOW, fixture
from contract_test import audit_skill


def probe(expected, data, *args, failure=None):
    with patch.object(cli, "datetime", wraps=datetime) as clock, \
            patch.object(cli.nzfetch, "fetch_text", return_value=data, side_effect=failure), \
            redirect_stdout(io.StringIO()) as out:
        clock.now.return_value = NOW
        code = cli.main([*args, "--json"])
    result = json.loads(out.getvalue())
    assert code == expected, result
    assert result["meta"]["source_url"] == cli.URL and result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and result["results"] == []
    return result


def empty_directory(page):
    """The same page once every depot is gone: no cards, no records and a zero total."""
    page = re.sub(r"<h4>.*?</address>", "", page)
    for before, after in (("[3, 4]", "[]"), ('"pageCount": 18', '"pageCount": 23'),
                          ('"total": 20', '"total": 23'), ('{"depots": -1}]', '{"depots": -1}, 0]')):
        assert before in page
        page = page.replace(before, after)
    return page


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    data = fixture()
    found = probe(0, data, "sample", "--state", "nsw")
    assert found["meta"]["total"] == 2 and found["meta"]["latest_data"] == "2026-03-04"
    assert "years old" in found["meta"]["warning"]
    assert probe(0, data, "éxample–rd")["meta"]["latest_data"] == "2024-01-02"
    probe(2, data, " ")
    probe(2, data, "--state", "UK")
    probe(2, data, "--state", "QLD")
    probe(2, data, "Unknown")
    probe(6, data.replace("Test NSW", "Town NSW", 1))
    probe(6, "")
    for before, after in (("2024-01", "2099-01"), ("openingHours", "hours"),
                          ('"pageCount": 18', '"pageCount": 20'), ('"total": 20', '"total": 19'),
                          ('"state": 9', '"state": -1'), ('"state": 9', '"state": 999'),
                          ("</html>", ""), ("</html>", '<a rel="next"></a></html>')):
        assert before in data
        probe(6, data.replace(before, after))
    for link in ("<link href='?page=2' rel=next>", '<a href="?page=2"><span>Next</span></a>'):
        probe(6, data.replace("</html>", link + "</html>"))
    blank = empty_directory(data)
    for args in ((), ("sample",), ("--state", "NSW")):
        probe(6, blank, *args)
    for before, after in (('"total": 23', '"total": 19'), ("</html>", "<p>Unable to load depots</p></html>"),
                          ("</html>", "<div></html>"), ("</html>", "<address>1 Road</address></html>"),
                          ("</html>", "<p>No depots found</p></html>")):
        assert before in blank
        probe(6, blank.replace(before, after))
    for before, after in (('{"depots": -1}', '{"depots": 18}'), (', "_errors": 21', ""), ('{"depots": -1}', '"broken"'),
                          ('"_errors": 21', '"_errors": 99')):
        assert before in data
        probe(6, data.replace(before, after))
    probe(4, data, failure=cli.nzfetch.Blocked("403"))
    limited = probe(4, data, failure=cli.nzfetch.RateLimited("429", retry_after="60"))
    assert limited["error"]["retry_after"] == "60"
    probe(5, data, failure=cli.nzfetch.FetchError("timeout"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
