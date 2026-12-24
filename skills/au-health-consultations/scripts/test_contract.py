#!/usr/bin/env python3
"""Offline consultation feed and CLI checks."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli
import smoke_test
from contract_test import audit_skill


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 12, 23, tzinfo=timezone.utc)


HEALTH = "<title>Find activities - 1 result - Australian Government Department of Health, Disability and Ageing - Citizen Space</title>"
TGA = "<title>Find activities - 2 results - Therapeutic Goods Administration - Citizen Space</title>"


def invoke(code, *args, pages=(HEALTH, TGA), feeds=None):
    out = io.StringIO()
    if feeds is None:
        feeds = list(json.loads(smoke_test.SAMPLE.read_text(encoding="utf-8")).values())
    with patch.object(cli, "datetime", Clock), redirect_stdout(out), patch.object(cli.time, "sleep"), \
            patch.object(cli.nzfetch, "fetch_text", side_effect=pages), \
            patch.object(cli.nzfetch, "fetch_json", side_effect=feeds):
        assert cli.main(["find", *args, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"]
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def check_feeds():
    smoke_test.check_fixture()
    data = invoke(0, "REVIEW", "--by", "2027-01-15")
    assert data["meta"]["total"] == 3 and data["meta"]["returned"] == 2
    assert {r["hub"] for r in data["results"]} == {"health", "tga"}
    assert invoke(0, "--by", "2027-01-14")["results"] == []
    assert "unknown" in invoke(0, "unlisted")["meta"]["note"]
    for args in (["--hub", "other"], ["--by", "2026-02-29"], [" "], ["--page", "2"]):
        invoke(2, *args)
    sample = smoke_test.SAMPLE.read_text(encoding="utf-8")
    a, b = json.loads(sample).values()
    assert invoke(0, "--hub", "tga", pages=[TGA], feeds=[b])["meta"]["total"] == 2
    invoke(6, feeds=[a, []])
    invoke(6, feeds=[a, b[:1]])
    for bad in (b[0], {}, dict(b[1], enddate="2026/12/01"), dict(b[1], status="closed")):
        result = invoke(0, feeds=[a, [b[0], bad]])
        assert len(result["results"]) == 2 and "Skipped 1: tga activity 2" in result["meta"]["note"]
    invoke(6, pages=[HEALTH, HEALTH])
    invoke(6, pages=[HEALTH.replace("1 result", "0 results")])
    for old, new in (("public", "private"), ("open", "closed"), ("2027", "2025"),
                     ("startdate", "date"), (".tga.", ".else.")):
        assert old in sample
        invoke(6, feeds=list(json.loads(sample.replace(old, new)).values()))
    invoke(4, pages=[cli.nzfetch.Blocked("403")])
    invoke(5, feeds=[a, cli.nzfetch.FetchError("unavailable")])
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="45")
    assert invoke(4, feeds=[a, limited])["error"]["retry_after"] == "45"


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_feeds()
        report["checks"].append("agency totals, missing data, visibility, activity dates and outages")
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
