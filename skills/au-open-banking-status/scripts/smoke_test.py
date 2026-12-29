#!/usr/bin/env python3
"""Offline status and maintenance contracts and one live CDR status read."""
import io
import json
from datetime import datetime
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli


def run(*args):
    with redirect_stdout(io.StringIO()) as buf:
        code = cli.main([*args, "--json"])
    data = json.loads(buf.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"]
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return code, data


class Python310DateTime(datetime):
    @classmethod
    def fromisoformat(cls, value):
        # Python 3.10 accepts exactly three or six fractional digits.
        seconds = value[11:19]
        if value[19:20] == "." and len(value[20:].split("+")[0].split("-")[0]) not in (3, 6):
            raise ValueError(f"Unsupported precision after {seconds}")
        return super().fromisoformat(value)


def fixtures():
    sample = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    status, outage = sample["status"], sample["outage"]
    with patch.object(cli, "fetch_json") as fetch:
        assert run("bad")[0] == 2
        fetch.assert_not_called()
        root = cli.BANKS["anz"][1] + "/cds-au/v1/discovery/"
        reply = {"links": {"self": root + "status"}, "data": status}
        fetch.return_value = reply
        code, data = run("anz")
        assert not code and data["results"] == [status] and data["meta"]["latest_data"] == status["updateTime"]
        fetch.return_value = dict(reply, data=dict(status, explanation=None, detectionTime=None,
                                                   expectedResolutionTime=None))
        assert run("anz")[0] == 0
        with patch.object(cli, "datetime", Python310DateTime):
            stamp = "2026-12-23T11:00:44.3256247Z"
            fetch.return_value = dict(reply, data={"status": "OK", "updateTime": stamp})
            code, data = run("anz")
            assert code == 0 and data["meta"]["latest_data"] == data["results"][0]["updateTime"] == stamp
            assert cli.timestamp(stamp).microsecond == 325624
            assert cli.timestamp("2026-12-23T11:00:44.2+11:00").microsecond == 200000
        fetch.return_value = dict(reply, data=dict(status, updateTime="2001-01-01T10:00:00Z"))
        assert run("anz")[1]["meta"]["time_warning"]
        for bad in (dict(reply, data={}), dict(reply, data=dict(status, status="NEW")),
                    dict(reply, data=dict(status, updateTime="2001-01-01T10:00:00")),
                    dict(reply, links={"self": root + "status", "next": "page2"})):
            fetch.return_value = bad
            assert run("anz")[0] == 6
        args = ("anz", "--outages")
        reply = {"links": {"self": root + "outages"}, "data": {"outages": [outage]}}
        fetch.return_value = reply
        code, data = run(*args)
        assert not code and data["results"][0]["outages"] == [outage] and data["meta"]["notices"] == 1
        optional = dict(outage, duration="P1W", explanation=None)
        optional.pop("isPartial", None)
        fetch.return_value = dict(reply, data={"outages": [
            optional, dict(optional, duration="PT1.5H", isPartial=None),
            dict(optional, duration="PT1H2.5M", isPartial=True)]})
        rows = run(*args)[1]["results"][0]["outages"]
        assert [row["isPartial"] for row in rows] == [False, False, True]
        for broken in (None, {}, dict(outage, duration=None), dict(outage, outageTime="bad")):
            fetch.return_value = dict(reply, data={"outages": [broken, outage]})
            code, data = run(*args)
            assert not code and data["results"][0]["outages"] == [outage]
            meta = data["meta"]
            assert meta["partial"] and meta["skipped_count"] == 1 and meta["skipped_notices"] == [1]
            assert "Skipped 1" in meta["notice"] and meta["notices"] == 1
        fetch.return_value = dict(reply, data={"outages": []})
        assert "unknown" in run(*args)[1]["meta"]["notice"]
        for bad in (None, [{}], [dict(outage, duration="PT")], [dict(outage, duration="0")],
                    [dict(outage, outageTime="yesterday")], [dict(outage, isPartial="FALSE")]):
            fetch.return_value = dict(reply, data={"outages": bad})
            assert run(*args)[0] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
        code, data = run("nab")
        assert code == 4 and data["error"]["retry_after"] == "60"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run("westpac")[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run("commbank")[0] == 5


def main():
    fixtures()
    print("[PASS] fixture timestamps, schedules and failures")
    code, data = run("commbank")
    if code:
        skip = code in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        return 0 if skip else 1
    assert data["results"][0]["updateTime"] == data["meta"]["latest_data"]
    print("[PASS] live CommBank status", data["results"][0]["status"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
