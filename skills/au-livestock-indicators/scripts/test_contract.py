#!/usr/bin/env python3
"""Test daily selection, scope checks, totals and API refusals offline."""
from copy import deepcopy
from datetime import datetime
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, check_fixture


def cases():
    check_fixture()
    overall, yard = SAMPLE["overall"], SAMPLE["yard"]
    hamilton = ["7", "--saleyard", "Hamilton", "--date", "2026-12-16"]

    def call(args, report=overall):
        replies = [SAMPLE["indicators"]]
        if "--saleyard" in args:
            replies.append(SAMPLE["yards"])
        replies.append(report)
        with patch.object(cli, "fetch_json", side_effect=replies):
            return cli.request(args)

    with patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime(2026, 12, 23)
        data = call(["EYCI"])
        assert data["meta"]["total"] == 2 and data["meta"]["paging_complete"]
        assert data["results"][0]["calendar_date"] == "2026-12-22" and not data["meta"]["stale"]
        data = call(hamilton, yard)
        assert data["meta"]["historical"] and data["meta"]["stale"]
        assert data["results"][0]["saleyard_id"] == "HAM" and data["meta"]["scope"] == "saleyard"
        assert data["results"][0]["nrmr_desc"] == "Glenelg Hopkins"
        assert call(["“ĒYCI”"])["results"][0]["indicator_id"] == 0
        assert call(["trade–lambs", "--saleyard", "“HĀM”", *hamilton[-2:]], yard)["results"] == data["results"]
        mixed = deepcopy(overall)
        mixed["data"][-1]["indicator_value"] = None
        mixed["data"].append(None)
        mixed["total number rows"] = 3
        data = call(["EYCI"], mixed)
        assert data["results"][0]["calendar_date"] == "2026-12-21"
        assert data["meta"]["skipped"] == 2 and not data["meta"]["paging_complete"]
        assert "2026-12-22" in data["meta"]["note"] and "#3" in data["meta"]["skipped_rows"][1]
        duplicate = deepcopy(overall)
        duplicate["data"].append(duplicate["data"][0])
        duplicate["total number rows"] = 3
        data = call(["EYCI"], duplicate)
        assert data["meta"]["skipped"] == 2 and data["results"][0]["calendar_date"] == "2026-12-22"
        directory = deepcopy(SAMPLE["indicators"])
        directory["data"].append({"indicator_desc": "Odd"})
        with patch.object(cli, "fetch_json", side_effect=[directory, overall]):
            data = cli.request(["EYCI"])
        assert data["results"] and "Odd" in data["meta"]["skipped_rows"][0]
        with patch.object(cli, "fetch_json", side_effect=[directory, overall]):
            assert cli.request(["Eastern"])["meta"]["skipped"] == 1
        with patch.object(cli, "fetch_json", side_effect=[directory]):
            assert cli.request(["Odd"])["error"]["code"] == 6
        directory["data"].append(directory["data"][1])
        with patch.object(cli, "fetch_json", side_effect=[directory, overall]):
            assert cli.request(["EYCI"])["meta"]["skipped"] == 3
        # MIL is Millicent's code and also a substring of Hamilton.
        yards = deepcopy(SAMPLE["yards"])
        mil = dict(saleyard_id="MIL", saleyard_desc="Millicent", state_id="SA")
        yards["data"].extend([mil, mil])
        yards["total number rows"] = len(yards["data"])
        with patch.object(cli, "fetch_json", side_effect=[SAMPLE["indicators"], yards, yard]) as fetch:
            answer = cli.request(["7", "--saleyard", "MĪL", *hamilton[-2:]])
            assert answer.get("error", {}).get("code") == 6 and fetch.call_count == 2, answer
        with patch.object(cli, "fetch_json", side_effect=[SAMPLE["indicators"], yards, yard]):
            assert cli.request(hamilton)["meta"]["skipped"] == 2
        for args in (["EYCI", "--page", "2"], ["eyci", "--date", "2026-12-23"],
                     ["eyci", "--date", "bad"], ["eyci", "--saleyard", "unknown"], ["lamb"], [""]):
            assert call(args)["error"]["code"] == 2
        for key, value in (("indicator_units", "c/kg lwt"), ("saleyard_id", "DUB"), ("head_count", 1.5),
                           ("indicator_value", "NaN"), ("calendar_date", "2026-12-15"), ("indicator_id", 9)):
            bad = deepcopy(yard)
            bad["data"][0][key] = value
            assert call(hamilton, bad)["error"]["code"] == 6
        for bad in (dict(overall, data=[dict(r, indicator_id=False) for r in overall["data"]]),
                    dict(overall, error="incomplete report"), dict(overall, next=2),
                    {}, dict(overall, data=[]), dict(overall, data=overall["data"][:1]),
                    dict(overall, data=overall["data"][:1]*2), dict(overall, Disclaimer=None)):
            assert call(["EYCI"], bad)["error"]["code"] == 6
        for error, code in ((cli.nzfetch.RateLimited("HTTP 429", retry_after="45"), 4),
                            (cli.nzfetch.Blocked("challenge"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
            data = call(["EYCI"], error)
            assert data["error"]["code"] == code and not data["results"]
            if error.retry_after:
                assert data["error"]["retry_after"] == "45"


def check_empty():
    from contextlib import redirect_stdout
    import io
    raw = (Path(__file__).resolve().parents[1] / "tests/fixtures/empty.json").read_bytes()
    report = json.loads(raw)
    args = ["EYCI", "--date", "1900-01-01"]
    index = json.dumps(SAMPLE["indicators"]).encode(), "application/json", cli.BASE + "/indicator/"
    for suffix, code in (("/?toDate=1900-01-01&fromDate=1900-01-01&indicatorID=0", 0),
                         ("?indicatorID=0", 6), ("", 6)):
        reply = raw, "application/json", cli.BASE + "/report/5" + suffix
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[index, reply]):
            result = cli.request(args)
            assert result.get("error", {}).get("code", 0) == code and result["results"] == []
    yards = json.dumps(SAMPLE["yards"]).encode(), "application/json", cli.BASE + "/saleyard"
    url = cli.BASE + "/report/6?indicatorID=0&fromDate=1900-01-01&toDate=1900-01-01"
    for final, code in ((url + "&saleyardID=HAM", 0), (url, 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[index, yards, (raw, "", final)]):
            result = cli.request([*args, "--saleyard", "Hamilton"])
            assert result.get("error", {}).get("code", 0) == code and result["results"] == []
    for bad in (dict(report, error="maintenance"), dict(report, next=2), dict(report, message="")):
        with patch.object(cli, "fetch_json", side_effect=[SAMPLE["indicators"], bad]):
            assert cli.request(args)["error"]["code"] == 6
    for flags in (["--json"], []):
        out = io.StringIO()
        with (patch.object(cli, "fetch_json", side_effect=[SAMPLE["indicators"], report]),
              redirect_stdout(out)):
            assert cli.main(args + flags) == 0, out.getvalue()
        text = out.getvalue()
        if flags:
            data = json.loads(text)
            assert data["results"] == [] and data["meta"]["source_url"]
        assert "No prices listed" in text


if __name__ == "__main__":
    check_empty()
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("Türkiye") == "turkiye" and not cli.plain(" ’ ")
    result = audit_skill(Path(__file__).resolve().parents[1])
    cases()
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
