#!/usr/bin/env python3
"""Offline FMNZ directory and CLI checks."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]


def check_fixtures():
    source = (ROOT / "tests/fixtures/markets.html").read_text(encoding="utf-8")

    def run(args, code=0, reply=source):
        output = io.StringIO()
        with patch.object(cli.nzfetch, "fetch_text", side_effect=[reply]), redirect_stdout(output):
            actual = cli.main([*args, "--json"])
        data = json.loads(output.getvalue())
        assert actual == code, data
        assert data["meta"]["source_url"] == cli.SOURCE and data["meta"]["publisher"]
        assert data["meta"]["retrieved_at"].endswith("Z")
        if code:
            assert data["results"] == [] and data["error"]["code"] == code
            return data["error"]
        assert data["meta"]["total"] == len(data["results"])
        assert data["meta"]["directory_count"] == 2 and data["meta"]["paging_complete"]
        assert data["meta"]["update_date"] is None and data["meta"]["warning"]
        return data["results"]

    assert len(run([])) == 2
    north, = run(["--place", "whangarei farmers", "--day", "Sunday"])
    assert north["name"] == "Whangārei Farmers' Market"
    assert north["location"] == "at Hall (Winter) / Square (Summer)"
    south, = run(["--island", "south", "--day", "saturday"])
    assert south["closes"] == "12.30pm" and south["location"] == "on A&P Street"
    for args in (["--place", "nowhere"], ["--day", "someday"], ["--island", "west"],
                 ["--place", " "], ["--island", "north", "--day", "Saturday"]):
        run(args, 2)
    for old, new in (("9am", "29am"), ("South Island", "Southern"), ("</html>", ""),
                     ("item-title", "name"), ("item-container", "other"),
                     ("</html>", '<a rel="next">Next</a></html>')):
        run(["--place", "Hall"], 6, source.replace(old, new, 1))
    run([], 6, "<html></html>")
    run([], 4, cli.nzfetch.Blocked("challenge"))
    run([], 5, cli.nzfetch.FetchError("timeout"))
    assert run([], 4, cli.nzfetch.RateLimited("HTTP 429", retry_after="30"))["retry_after"] == "30"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixtures()
    report["checks"].append("market_directory")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
