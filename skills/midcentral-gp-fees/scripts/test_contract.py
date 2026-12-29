#!/usr/bin/env python3
"""Hostile fixtures for the public THINK Hauora fee table."""
import json
import subprocess
import sys

import cli
from unittest.mock import patch
from smoke_test import PAGE, ROOT, fixtures, sample
from contract_test import run_contract_test


def tests():
    fixtures()
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (PAGE.encode(), "text/html", cli.URL + "/")
        assert cli.lookup([])["results"]
        fetch.return_value = (PAGE.encode(), "text/html", cli.HOST + "/")
        assert cli.lookup([])["error"]["code"] == 6
    assert sample(page=PAGE + '<link rel="nofollow next" href="/part2">').get("error", {}).get("code") == 6
    assert sample(page=PAGE.replace("</html>", '<a href="?paged=2">Next</a></html>'))["error"]["code"] == 6
    blank = PAGE.split("<li ", 1)[0] + "</ul></html>"
    assert sample(page=blank)["error"]["code"] == 6
    for args in (["--find", ""], ["--find", "none here"], ["--find", "Sample", "--enrolling"]):
        assert sample(*args)["error"]["code"] == 2
    proc = subprocess.run([sys.executable, cli.__file__, "--other", "--json"],
                          capture_output=True, timeout=5)
    assert proc.returncode == 2 and json.loads(proc.stdout)["error"]["code"] == 2
    for bad in ("", "denied", PAGE[:-10], PAGE.replace("0 to 13", "0 to 14", 1),
                PAGE.replace("Currently Enrolling", "Closed"), '<a rel="next">' + PAGE, "<link rel = 'next'>" + PAGE,
                PAGE.replace("FilterContainer", "Missing"), PAGE.replace("feeone", "feesix")):
        assert sample(page=bad)["error"]["code"] == 6
    for old, new in (("$30.20", ""), ("$30.20", "Free?"), ("$30.20", "$-3.00"),
                     ("$30.20", "$30.20 plus tax"), ("row enrolling", "row other"),
                     ('/gp/tāone health', ''),):
        page = PAGE.replace(old, new)
        data = sample(page=page)
        assert data["meta"]["partial"] and data["meta"]["skipped"] == ["Tāone Health"]
        assert data["meta"]["returned"] == 1 and data["results"][0]["practice"] == "Sample Care"
        assert sample("--find", "taone", page=page)["error"]["code"] == 6
    note = "<ul><li>Fees under review</li></ul>"
    nested = PAGE.replace("Sample Care</p></a>", "Sample Care</p></a>" + note)
    data = sample(page=nested)
    assert data["meta"]["total"] == 2 and data["meta"]["skipped"] == ["Sample Care"]
    assert [r["practice"] for r in data["results"]] == ["Tāone Health"]
    duplicate = PAGE.split('<li class="row ', 1)[1].split('</li>', 1)[0]
    duplicate = duplicate.replace("Sample Care", "Third Practice").replace("/gp/sample-care", "/gp/third")
    page = PAGE.replace("/gp/sample-care", "/gp/tāone health")
    data = sample(page=page.replace("</ul>", '<li class="row ' + duplicate + '</li></ul>'))
    assert data["meta"]["partial"] and data["meta"]["skipped"] == ["Sample Care", "Tāone Health"]
    assert data["meta"]["total"] == 3 and data["meta"]["skipped_count"] == 2
    assert [r["practice"] for r in data["results"]] == ["Third Practice"]
    assert sample("--find", "Tao’ne")["results"]
    # A practice name can include a different region's name.
    cross = '<div class="csc"><span>CSC Scheme:</span><img src="/icons/times-circle-solid.svg"/></div>'
    tick = cross.replace("times-", "check-")
    local = PAGE.replace("Sample Care", "Tararua Care").replace("row enrolling horowhenua", "row enrolling tararua")
    local = local.replace("Tararua Care</p></a>\n</div>", "Tararua Care</p></a>\n</div>" + cross)
    local = local.replace("Tāone Health</p></a>\n</div>", "Tāone Health</p></a>\n</div>" + tick)
    rows = sample("--find", "Tararua", page=local)["results"]
    assert [r["csc_scheme"] for r in rows] == [False, True]
    assert sample("--region", "Tārarua", "--find", "Tao’ne–Health", "--enrolling", page=local)["results"] == rows[1:]
    assert sample("--region", "Tararua", "--find", "care", page=local)["error"]["code"] == 2
    assert sample("--region", " ’ ")["error"]["code"] == 2
    for cell in ("", tick.replace("check-", "other-"), tick + cross, tick + cross.replace("CSC Scheme:", "CSC:")):
        assert sample(page=local.replace(tick, cell))["results"][1]["csc_scheme"] is None
    conflict = local.replace("</select>", '<option value="tararua">Manawatu</option></select>', 1)
    assert sample("--region", "Manawatu", page=conflict)["error"]["code"] == 6
    meta = sample(page=PAGE + "Copyright 2019")["meta"]
    assert meta["updated_date"] is None and meta["retrieved_at"].endswith("Z")
    for exc, code in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                      (cli.nzfetch.RateLimited("HTTP 429", retry_after="15"), 4)):
        failure = sample(page=exc)
        assert failure["error"]["code"] == code and not failure["results"]
        if exc.retry_after:
            assert failure["error"]["retry_after"] == "15"


if __name__ == "__main__":
    tests()
    raise SystemExit(run_contract_test(ROOT))
