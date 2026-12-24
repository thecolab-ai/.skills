#!/usr/bin/env python3
"""Offline flight board, filter and failure checks."""
import json
from pathlib import Path
import re
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, check_fixture
from contract_test import audit_skill


def query(*args, page=SAMPLE, code=0):
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[page]):
        data = cli.lookup([*args, "--json"])
    assert data.get("error", {}).get("code", 0) == code, data
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == []
    return data


def check():
    check_fixture()
    board = query(page='<meta property="article:modified_time" content="2025-11-26">' + SAMPLE)
    meta = board["meta"]
    assert meta["flight_date"] is None and "latest_data" not in meta and "unknown" in meta["note"]
    assert meta["total"] == 2 and meta["counts"] == {"arrivals": 1, "departures": 1}
    out, incoming = board["results"]
    assert query("--flight", "nz699")["results"] == [incoming]
    for code in ("SQ4514", "qf 8616", "NZ5704"):
        assert query("--direction", "departures", "--flight", code)["results"] == [out]
    for args in (("--direction", "east"), ("--flight", "699"), ("--flight", "NZ9999"),
                 ("--flight", "QF8616", "--direction", "arrivals"), ("--page", "2")):
        query(*args, code=2)
    blank = SAMPLE.replace(">2<", "><").replace("As Scheduled", "")
    result = query(page=blank)["results"][1]
    assert result["gate"] is None and result["status_text"] is None
    empty = re.sub("<tr><td>.*?</tr>", "", SAMPLE, count=1)
    assert query(page=empty)["meta"]["unknown_directions"] == ["departures"]
    query("--direction", "departures", page=empty, code=6)
    done = '<tr><td colspan="5">No more flights scheduled.</td></tr>'
    for count in (1, 2):
        data = query(page=re.sub("<tr><td>.*?</tr>", done, SAMPLE, count=count))
        assert len(data["results"]) == 2 - count and "No more flights" in data["meta"]["note"]
    for page in (SAMPLE.replace("08:35", "25:90"), SAMPLE.replace("SQ 4514", "oops"),
                 SAMPLE.replace("<td><div>2</div></td>", "")):
        data = query(page=page)
        assert len(data["results"]) == 1 and "Skipped 1" in data["meta"]["note"]
    for page in ("", SAMPLE[:-15], SAMPLE.replace("Gate", "Stand"),
                 SAMPLE.replace("Arriving From", "Departing To"), SAMPLE + '<a rel="next">Next</a>',
                 re.sub("<tr><td>.*?</tr>", "", SAMPLE)):
        query(page=page, code=6)
    query(page=cli.nzfetch.FetchError("timeout"), code=5)
    query(page=cli.nzfetch.Blocked("403"), code=4)
    limited = query(page=cli.nzfetch.RateLimited("429", retry_after="90"), code=4)
    assert limited["error"]["retry_after"] == "90"


if __name__ == "__main__":
    check()
    result = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
