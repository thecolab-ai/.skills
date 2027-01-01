#!/usr/bin/env python3
"""Verify chart structure and dates offline."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
TRACK = SAMPLE["top10"][0]
CHART = [dict(TRACK, rank=i, track=f"Sample {i}") for i in range(1, 11)]
PAGE = dict(SAMPLE, top10=CHART)


def invoke(code, response, *args, day="2026-12-24", final=cli.URL):
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch, redirect_stdout(io.StringIO()) as out, \
            patch.object(cli.nztime, "now", return_value=datetime.fromisoformat(day)):
        if isinstance(response, Exception):
            fetch.side_effect = response
        else:
            fetch.return_value = json.dumps(response).encode(), "application/json", final
        result = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert result == code, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.URL
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def check_fixture():
    data = invoke(0, PAGE, "top10")
    assert data["meta"]["latest_data"] == "2026-12-13" and data["meta"]["stale"]
    assert data["results"][-1]["rank"] == 10 and data["meta"]["total"] == 10
    assert not invoke(0, PAGE, "top10", day="2026-12-11")["meta"]["stale"]
    assert not invoke(0, PAGE, "top10", day="2026-12-19")["meta"]["stale"]
    assert invoke(0, PAGE, "picks", day="2026-12-20")["meta"]["stale"]
    selected = invoke(0, PAGE, "picks", "--query", "95b")
    assert selected["meta"]["total"] == 5
    assert selected["results"] == [dict(station="95bFM", artist="A", track="One | Two")]


def check_search_and_omissions():
    for query, station in (("“RadioActive”", "Radio Active"), ("95–bFM", "95bFM")):
        result, = invoke(0, PAGE, "picks", "--query", query)["results"]
        assert result["station"] == station
    duo = dict(CHART[0], artist="Ōne & Two")
    result, = invoke(0, dict(PAGE, top10=[duo] + CHART[1:]), "top10", "--query", "One and Two")["results"]
    assert result == duo
    invoke(2, dict(PAGE, top10=[duo] + CHART[1:]), "top10", "--query", "and")

    for bad in (None, {"rank": 1, "title": "other"}, dict(CHART[0], rank=True),
                dict(CHART[0], rank=2), dict(CHART[0], artist=" ")):
        page = dict(PAGE, top10=[bad] + CHART[1:])
        data = invoke(0, page, "top10")
        m = data["meta"]
        assert m["partial"] and m["skipped_count"] == 1 and m["total"] == 10
        assert "rank 1" in m["warning"] and data["results"] == CHART[1:]
        assert "rank 1" in invoke(6, page, "top10", "--query", "absent")["error"]["message"]
        assert len(invoke(0, page, "picks")["results"]) == 5
    duplicate = dict(PAGE, top10=CHART[:-1] + [dict(CHART[0], rank=10)])
    assert invoke(0, duplicate, "top10")["results"] == CHART[:-1]
    gap = dict(PAGE, top10=CHART[:2] + CHART[3:])
    data = invoke(0, gap, "top10")
    assert data["results"] == gap["top10"] and "rank 3" in data["meta"]["warning"]
    for picks in (dict(PAGE["hitPicks"], rdu=None), {k: v for k, v in PAGE["hitPicks"].items() if k != "rdu"}):
        page = dict(PAGE, hitPicks=picks)
        data = invoke(0, page, "picks", "--query", "95b")
        assert data["meta"]["skipped"] == ["RDU"] and "RDU" in data["meta"]["warning"]
        assert data["meta"]["total"] == 5 and data["meta"]["returned"] == 1
        invoke(6, page, "picks", "--query", "RDU")
        assert not invoke(0, page, "top10")["meta"]["partial"]
    invoke(6, dict(PAGE, hitPicks=dict(PAGE["hitPicks"], unfamiliar=TRACK)), "picks")
    invoke(6, dict(PAGE, top10=[None] * 10), "top10")


def check_invalid_text():
    bad = dict(CHART[0], artist="Ōne\ud800")
    data = invoke(0, dict(PAGE, top10=[bad] + CHART[1:]), "top10")
    json.dumps(data, ensure_ascii=False).encode("utf-8")
    assert data["meta"]["skipped"] == ["rank 1"] and data["results"] == CHART[1:]


def check_paging():
    for fields in (dict(next_page=2), dict(page=2, totalPages=2), dict(hasMore=True),
                   dict(nextPageToken="more"), dict(links={"next": "?page=2"})):
        invoke(6, dict(PAGE, **fields), "picks")


def check_submission():
    invoke(6, dict(PAGE, submitted=PAGE["submitted"].replace("Friday", "Monday")), "top10")


def check_reply():
    invoke(6, cli.nzfetch.UnexpectedReply("non-JSON response"), "top10")


def main():
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    check_fixture()
    check_search_and_omissions()
    check_invalid_text()
    check_paging()
    check_submission()
    check_reply()
    invoke(2, PAGE, "picks", "--query", "unknown")
    invoke(2, PAGE, "top10", "--query", "")
    invoke(2, PAGE, "other")
    invoke(6, PAGE, "top10", final=cli.URL.replace("srn-top10.json", "other.json"))
    invoke(6, PAGE, "top10", final=cli.URL + "/")
    invoke(0, PAGE, "top10", final=cli.URL + "#section")
    invoke(2, PAGE, "picks", "--page", "2")
    invoke(6, PAGE, "picks", day="2026-12-05")
    for bad in ({}, SAMPLE, dict(PAGE, next=2), dict(PAGE, top10=[]), dict(PAGE, hitPicks={}),
                dict(PAGE, top10=CHART[::-1]), dict(PAGE, top10=[dict(TRACK, rank=1)] * 10),
                dict(PAGE, weekEnding=PAGE["weekEnding"].replace("13th", "14th"))):
        invoke(6, bad, "top10")
    invoke(4, cli.nzfetch.Blocked("403"), "picks")
    invoke(5, cli.nzfetch.FetchError("unavailable"), "top10")
    limited = invoke(4, cli.nzfetch.RateLimited("HTTP 429", retry_after="120"), "top10")
    assert limited["error"]["retry_after"] == "120"
    print("[PASS] ranks, Hit Picks, week boundaries, partial data and failures")
    return 0


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("TÜRKİYE") == "turkiye" and not cli.plain(" ’ ")
    raise SystemExit(main())
