#!/usr/bin/env python3
"""Offline Zealandia parser and command checks."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLES, check_fixture
from contract_test import audit_skill


def invoke(source, code, *args):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[source]), redirect_stdout(out):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"].startswith(cli.ROOT) and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def checks():
    for key, sample in SAMPLES.items():
        data = invoke(sample, 0, key)
        meta = data["meta"]
        assert meta["source_date"] is None and meta["paging_complete"]
        assert meta["source_url"] == cli.ROOT + cli.PAGES[key][0]
        assert meta["total"] == len(data["results"]) > 0
        invoke("", 6, key)
        invoke(sample[:-10], 6, key)
        invoke(sample.replace("</main>", '<a rel="next">Next</a></main>'), 6, key)
    for key, old, new in (("admission", "New Zealanders", "Other"), ("admission", "$2.00", "$-"),
                          ("tracks", "All other tracks", "Some paths"), ("tracks", "Status", "Next"),
                          ("tracks", "Limited", ""), ("hours", "Last entry", "Last"),
                          ("hours", "8:00am", "15:00am"), ("shuttle", "9:00 am", "7:55 am"),
                          ("shuttle", "1:00 pm", "-"), ("shuttle", "Sample B", ""),
                          ("shuttle", "Priority seating", "Reserved")):
        assert old in SAMPLES[key]
        invoke(SAMPLES[key].replace(old, new), 6, key)
    invoke("", 2, "unknown")
    invoke(cli.nzfetch.Blocked("403"), 4, "tracks")
    invoke(cli.nzfetch.FetchError("timeout"), 5, "shuttle")
    limited = invoke(cli.nzfetch.RateLimited("HTTP 429", retry_after="15"), 4, "hours")
    assert limited["error"]["retry_after"] == "15"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    check_fixture()
    checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
