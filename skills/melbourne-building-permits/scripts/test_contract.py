#!/usr/bin/env python3
"""Exercise the register offline."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import ARGS, INFO, SAMPLE, check_fixture, fixture
from contract_test import run_contract_test


def check_page():
    rows = SAMPLE["results"]
    data = fixture(dict(SAMPLE, results=rows[:2]), ARGS + ["--limit", "2"])
    assert data["meta"]["partial"] and not data["meta"]["paging_complete"]
    empty = fixture({"results": [], "total_count": 0}, ["--address", "Unknown"])
    assert empty["results"] == [] and empty["meta"]["paging_complete"]
    for page in [dict(SAMPLE, total_count=5), dict(SAMPLE, results=rows[::-1]), {"results": rows}]:
        assert fixture(page)["error"]["code"] == 6
    row = rows[0]
    for bad in [dict(row, issue_date="2019-02-29"), dict(row, estimated_cost_of_works=False),
                dict(row, council_ref="other"), {k: v for k, v in row.items() if k != "desc_of_works"}]:
        assert fixture({"results": [bad], "total_count": 1})["error"]["code"] == 6
    assert fixture(args=["--address", "Carlton"])["error"]["code"] == 6
    assert fixture(args=["--until", "2019-06-12"])["error"]["code"] == 6
    token_row = dict(row, address="98-108 Rankins Road, KENSINGTON VIC 3031")
    tok = fixture({"results": [token_row], "total_count": 1}, ["--address", "108 Kensington Road"])
    assert "error" not in tok and tok["results"][0]["address"] == token_row["address"]
    edge_rows = [
        dict(row, issue_date="2009-08-13", desc_of_works=None, estimated_cost_of_works=-9500),
        dict(row, issue_date=None, desc_of_works="Temporary Triage."),
    ]
    edge = fixture({"results": edge_rows, "total_count": 2})
    assert "error" not in edge and len(edge["results"]) == 2
    assert edge["results"][0]["desc_of_works"] is None and edge["results"][0]["estimated_cost_of_works"] == -9500
    assert edge["results"][1]["issue_date"] is None
    only_null = fixture({"results": [dict(row, issue_date=None)], "total_count": 1})
    assert "error" not in only_null and only_null["results"][0]["issue_date"] is None
    assert fixture({"results": edge_rows[::-1], "total_count": 2})["error"]["code"] == 6
    assert fixture({"results": [dict(row, issue_date=None)], "total_count": 1},
                   ["--since", "2000-01-01"])["error"]["code"] == 6
    assert fixture(now=datetime(2027, 1, 3, tzinfo=timezone.utc))["meta"]["warnings"]
    future = dict(row, issue_date="2027-01-03")
    assert fixture({"results": [future], "total_count": 1})["meta"]["warnings"]
    for args in [[], ["--since", "20200101"], ["--address", "  "], ["--address", "%"],
                 ["--permit", '" or 1=1'], ARGS + ["--limit", "101"],
                 ["--since", "2024-01-01", "--until", "2023-12-31"]]:
        assert fixture(args=args)["error"]["code"] == 2


def check_output():
    for reply, code in [(SAMPLE, 0), (dict(total_count=0, results=[], error="unavailable"), 6), (cli.nzfetch.RateLimited("429", retry_after="20"), 4),
                        (cli.nzfetch.Blocked("challenge"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
        out = io.StringIO()
        with patch.object(cli.nzfetch, "fetch_json", side_effect=[INFO, reply]), redirect_stdout(out):
            assert cli.main(ARGS + ["--json"]) == code
        data = json.loads(out.getvalue())
        assert data["meta"]["retrieved_at"].endswith("Z") and "/records?" in data["meta"]["source_url"]
        if code:
            assert data["error"]["code"] == code and not data["results"]
        if isinstance(reply, cli.nzfetch.RateLimited):
            assert data["error"]["retry_after"] == "20"


if __name__ == "__main__":
    check_fixture()
    check_page()
    check_output()
    print("[PASS] register filters, coverage, dates, source errors")
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
