#!/usr/bin/env python3
"""Exercise malformed locations, missing records and interrupted map downloads."""
import json
import subprocess
import sys

import cli
from smoke_test import PAGE, ROWS, ROOT, fixtures, sample
from contract_test import run_contract_test


def tests():
    fixtures()
    assert sample("--find", "Pathlab–Otu’moetai")["results"][0]["name"] == "Pathlab Otūmoetai"
    assert sample("--find", "506 Otūmoetai Rd., Tauranga")["results"][0]["name"] == "Pathlab Otūmoetai"
    assert sample("--find", "2nd Avenue")["results"][0]["name"] == "Pathlab 2nd Ave"
    assert sample("--find", "Cn 2nd")["results"][0]["name"] == "Pathlab 2nd Ave"
    assert sample("--find", "(2nd Ave.)")["results"][0]["name"] == "Pathlab 2nd Ave"
    assert sample("--find", "Otūmoetai / 3112")["results"][0]["name"] == "Pathlab Otūmoetai"
    pin = dict(ROWS[0], name="Pathlab Mt Example", address_line_1="12 Example St",
               latitude="-37.25", longitude="176.1234")
    rows = [pin, *ROWS[1:]]
    row, = sample("--find", "Mount Example, 12 Example Street", rows=rows)["results"]
    assert (row["latitude"], row["longitude"]) == (-37.25, 176.1234)
    for bad in (None, "NaN", "91", True, "unknown"):
        row, = sample("--find", "Mt Example", rows=[dict(pin, latitude=bad), *ROWS[1:]])["results"]
        assert row["latitude"] is row["longitude"] is None
    assert sample("--find", "&#8217;")["error"]["code"] == 2
    from contextlib import redirect_stdout
    from io import StringIO
    from unittest.mock import patch
    with patch.object(cli, "lookup", return_value=sample(rows=rows)), redirect_stdout(StringIO()) as out:
        assert cli.main([]) == 0
    assert "-37.25 176.1234" in out.getvalue()
    for arg in ("", " ", "???", "no such place"):
        assert sample("--find", arg)["error"]["code"] == 2
    proc = subprocess.run([sys.executable, cli.__file__, "--page", "2", "--json"],
                          capture_output=True, timeout=5)
    assert proc.returncode == 2 and json.loads(proc.stdout)["error"]["code"] == 2
    for bad in ("", "challenge", PAGE[:-10], PAGE.replace("CLOSED", "OPEN"),
                PAGE.replace("map_sample", "https://example.invalid"), '<a rel="next">' + PAGE):
        assert sample(page=bad)["error"]["code"] == 6
    for rows in ([], ROWS[:-1], {"results": ROWS}, [None]*3):
        assert sample(rows=rows)["error"]["code"] == 6
    top = ROWS[0]
    for bad in (None, {}, dict(top, description=3), dict(top, postal_code="31"),
                dict(top, custom_fields=[dict(name="Day", value="Unknown")]),
                dict(top, custom_fields=[dict(name="Open Hours", value="9am - 89pm Mon")])):
        rows = [bad] + ROWS[1:]
        data = sample(rows=rows)
        assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
        assert data["meta"]["skipped"][0]["position"] == 1 and data["meta"]["returned"] == 2
        assert sample("--find", "2nd Ave", rows=rows)["error"]["code"] == 6
    assert sample(rows=[top, top, ROWS[2]])["meta"]["skipped_count"] == 2
    plain = sample(rows=[dict(r, description=None) for r in ROWS])
    assert not plain["meta"]["partial"] and plain["results"][0]["notice"] is None
    for exc, code in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("down"), 5),
                      (cli.nzfetch.RateLimited("HTTP 429", retry_after="20"), 4)):
        failure = sample(rows=exc)
        assert failure["error"]["code"] == code and not failure["results"]
        if exc.retry_after:
            assert failure["error"]["retry_after"] == "20"


def check_empty():
    from unittest.mock import patch

    overview = dict(i=[], m=[])
    assert sample(page=PAGE.replace("</html>", '<a rel = "nofollow next" href="?page=2"></a></html>'))["error"]["code"] == 6
    assert sample(rows=[], count=0)["error"]["code"] == 6
    base, _ = cli.directory(PAGE)
    replies = [(PAGE.encode(), "text/html", cli.URL),
               (json.dumps(dict(i=["location:"] * 3, m=[])).encode(), "application/json", base + "overview.js"),
               (json.dumps(ROWS).encode(), "application/json", base + "other")]
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies):
        assert cli.lookup([])["error"]["code"] == 6
    page = PAGE.replace("</html>", "<a rel='next'></a></html>")
    assert sample(page=page, rows=[], count=0)["error"]["code"] == 6
    with patch.object(cli, "fetch_text", return_value=PAGE), \
            patch.object(cli, "fetch_json", side_effect=[dict(overview, next=2), []]):
        assert cli.lookup([])["error"]["code"] == 6


if __name__ == "__main__":
    check_empty()
    tests()
    raise SystemExit(run_contract_test(ROOT))
