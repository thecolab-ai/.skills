#!/usr/bin/env python3
"""Offline repository and Open Banking contracts."""
import json
import sys
from pathlib import Path

import cli
from smoke_test import fixtures, run
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def bank_names_and_status():
    for query, code in [("“ĀNZ”", "anz"), ("Australia and New Zealand Banking Group", "anz"),
                        ("CBA", "commbank"), ("Comm–Bank", "commbank"),
                        ("“Cōmmonwealth–Bank”", "commbank"), ("Commonwealth Bank of Australia", "commbank"),
                        ("National Australia Bank", "nab"), ("Westpac Banking Corporation", "westpac")]:
        owner, root = cli.BANKS[code]
        url = root + "/cds-au/v1/discovery/status"
        status = {"status": "OK", "updateTime": "2026-12-24T05:30:00Z"}
        reply = {"data": status, "links": {"self": url}}
        with patch.object(cli, "fetch_json", return_value=reply) as fetch:
            result, data = run(query)
            assert result == 0 and data["results"] == [status]
            assert data["meta"]["publisher"] == owner and fetch.call_args.args == (url,)
            for bad in (dict(reply, error="maintenance"), dict(reply, data=dict(status, outages=[]))):
                fetch.return_value = bad
                assert run(code)[0] == 6


def invalid_times():
    root = cli.BANKS["anz"][1] + "/cds-au/v1/discovery/"
    good = "2026-12-27T01:02:03+11:00"
    # fromisoformat accepts minute overflow and truncated times on some versions.
    for bad in ("2026-12-27T01:02:03+10:75", "2026-12-27T01Z"):
        status = {"status": "OK", "updateTime": bad}
        reply = {"links": {"self": root + "status"}, "data": status}
        with patch.object(cli, "fetch_json", return_value=reply):
            assert run("anz")[0] == 6
        rows = [{"duration": "PT1H", "outageTime": stamp} for stamp in (bad, good)]
        reply = {"links": {"self": root + "outages"}, "data": {"outages": rows}}
        with patch.object(cli, "fetch_json", return_value=reply):
            code, data = run("anz", "--outages")
            assert code == 0 and data["meta"]["skipped_notices"] == [1]
            assert data["meta"]["latest_start"] == good


if __name__ == "__main__":
    invalid_times()
    bank_names_and_status()
    result = audit_skill(Path(__file__).resolve().parents[1])
    body = (Path(__file__).resolve().parents[1] / "tests/fixtures/empty.json").read_bytes()
    reply = json.loads(body)
    url = reply["links"]["self"]
    conflict = body.replace(b'"outages":[]', b'"outages":[{}],"outages":[]')
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(conflict, "application/json", url)):
        assert run("commbank", "--outages")[0] == 6
    mixed = body.replace(b'"outages":[]', b'"outages":[{"duration":"PT1H","duration":"PT2H",'
                         b'"outageTime":"2026-12-23T12:00:00Z"},'
                         b'{"duration":"PT1H","outageTime":"2026-12-23T14:00:00Z"}]')
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(mixed, "application/json", url)):
        code, data = run("commbank", "--outages")
        assert code == 0 and data["meta"]["skipped_notices"] == [1]
        assert data["meta"]["skipped_count"] == 1 and data["meta"]["notices"] == 1
    for final, expected in ((url, 0), (url + "/", 0), (url.replace("outages", "status"), 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "application/json", final)):
            code, data = run("commbank", "--outages")
            assert code == expected and not data["results"]
            if not code:
                assert "No planned outages listed" in data["meta"]["notice"]
    for bad in (dict(reply, error="maintenance"), dict(reply, data={"outages": [], "next": "page2"})):
        with patch.object(cli, "fetch_json", return_value=bad):
            assert run("commbank", "--outages")[0] == 6
    fixtures()
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
