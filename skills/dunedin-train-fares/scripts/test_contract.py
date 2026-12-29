#!/usr/bin/env python3
"""Offline fare checks."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, check_fixture
from contract_test import audit_skill


def invoke(*args, expected=0, page=SAMPLE, failure=None):
    output = io.StringIO()
    with redirect_stdout(output), patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=failure):
        code = cli.main([*args, "--json"])
    data = json.loads(output.getvalue())
    assert code == expected and "status" not in data, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.URL
    if expected:
        assert data["error"]["code"] == code and not data["results"]
    return data


def checks():
    check_fixture()
    data = invoke("--train", "taieri", "--group", "local")
    assert data["meta"]["total"] == 20 and data["meta"]["returned"] == 5 and data["meta"]["paging_complete"]
    assert data["meta"]["effective_date"] is None and data["meta"]["currency"] == "NZD"
    assert data["results"][-1]["price_nzd"] == "18" and data["results"][-1]["journey"] == "one-way"
    assert len(invoke("--group", "standard")["results"]) == 12
    invoke("--train", "unknown", expected=2)
    invoke("--group", "visitor", expected=2)
    for page in ("", SAMPLE[:-15], SAMPLE.replace("The Seasider local", "The Taieri Gorge local"),
                 SAMPLE.replace("FREE", "N/A"), SAMPLE.replace("$102", "$102.7"),
                 SAMPLE.replace("Infant: 0-2 years", "Infant"), SAMPLE.replace("Proof", "No proof"),
                 SAMPLE.replace("$19", ""), SAMPLE.replace("<p>Return", "<p>Other"),
                 SAMPLE.replace("</html>", '<a rel="next">Next</a></html>'),
                 SAMPLE.replace("</html>", "<a class='next' href='?page=2'>&gt;</a></html>")):
        invoke(expected=6, page=page)
    invoke(expected=4, failure=cli.nzfetch.Blocked("403"))
    invoke(expected=5, failure=cli.nzfetch.FetchError("timeout"))
    data = invoke(expected=4, failure=cli.nzfetch.RateLimited("429", retry_after="60"))
    assert data["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].append("local and standard fares, free tickets, altered prices and conditions, network errors")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
