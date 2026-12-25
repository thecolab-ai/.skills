#!/usr/bin/env python3
"""Offline tests for map coordinates, paging, category labels and network failures."""
import io
from copy import deepcopy
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, fixtures


def check(code, *argv, page=SAMPLE, failure=None):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_json", return_value=page, side_effect=failure), redirect_stdout(out):
        flags = [] if "--format" in argv else ["--json"]
        assert cli.main([*argv, *flags]) == code, out.getvalue()[:360]
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.URL)
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawkes Bay 2026-27") == plain("Hawke’s Bāy 2026–27")
    assert plain("Turkiye") == plain("Türkiye") and not plain(" ’ ")
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    fixtures()
    data = check(0, "park-ride", "--search", "crafers", "--format", "json")
    assert data["meta"]["service_total"] == 2 and data["meta"]["returned"] == 1
    assert data["results"][0]["address"] == "Crafers SA 5152"
    assert check(0, "recharge")["meta"]["unverified_matches"] == 2
    assert check(6, "recharge", "--search", "Fulham")["meta"]["partial"]
    assert check(0, "buy", "--search", "Fulham")["results"][0]["unverified_labels"] == ["RechargeMetroCards]"]
    geo = check(0, "bike-cage", "--bbox", "138.69,-34.84,138.70,-34.83", "--format", "geojson")
    assert geo["features"][0]["geometry"]["coordinates"] == [138.69445693710443, -34.831310224048245]
    check(2, "unknown")
    check(2, "parking", "--search", " ")
    check(2, "buy", "--search", "missing")
    check(2, "parking", "--bbox", "139,-34,138,-35")
    empty = deepcopy(SAMPLE)
    packet = empty["response"]["resultPacket"]
    packet["results"] = []
    packet["resultsSummary"].update(totalMatching=0, fullyMatching=0, currEnd=0)
    assert check(0, "buy", page=empty)["results"] == []
    check(6, "buy", page=dict(empty, error={"message": "Service unavailable"}))
    check(6, "buy", page={})
    stray = deepcopy(empty)
    stray["response"]["resultPacket"]["results"] = [
        {"rank": 1, "documentVisibleToUser": True, "title": cli.INDEX, "listMetadata": {}}]
    stray["response"]["resultPacket"]["resultsSummary"].update(totalMatching=1, fullyMatching=1, currEnd=1, currStart=1)
    assert "no facilities" in check(6, "buy", page=stray)["error"]["message"]
    for key, value in (("nextStart", 8), ("totalMatching", 8), ("estimatedCounts", True), ("currEnd", 2)):
        page = deepcopy(SAMPLE)
        page["response"]["resultPacket"]["resultsSummary"][key] = value
        check(6, "buy", page=page)
    for key, value in (("rank", 3), ("documentVisibleToUser", False), ("listMetadata", {}),
                       ("Category", ["changed"]), ("LatLong", ["138;-34"]), ("Address", [])):
        page = deepcopy(SAMPLE)
        first = page["response"]["resultPacket"]["results"][0]
        (first if key in first else first["listMetadata"])[key] = value
        check(6, "buy", page=page)
    check(4, "buy", failure=cli.nzfetch.Blocked("403"))
    check(5, "buy", failure=cli.nzfetch.FetchError("timeout"))
    limited = check(4, "buy", failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="50"))
    assert limited["error"]["retry_after"] == "50"
    print(json.dumps(audit))
