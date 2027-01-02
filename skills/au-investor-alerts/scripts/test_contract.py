#!/usr/bin/env python3
"""Offline CLI contract and source checks."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import check_fixtures


def invoke(args, source, expected, final=cli.BASE):
    if not isinstance(source, Exception) and source is not None:
        source = json.dumps(source).encode(), "application/json", final
    options = {"side_effect": source} if isinstance(source, Exception) else {"return_value": source}
    with patch.object(cli.nzfetch, "fetch_bytes", **options) as fetch:
        output = io.StringIO()
        with redirect_stdout(output):
            code = cli.main([*args, "--json"])
        result = json.loads(output.getvalue())
        assert code == expected, result
        assert result["meta"]["retrieved_at"].endswith("Z")
        assert result["meta"]["source_url"].startswith(cli.BASE)
        if expected:
            assert not result["results"] and result["error"]["code"] == code
        if source is None:
            fetch.assert_not_called()
        else:
            fetch.assert_called_once()
        return result


@patch.object(cli, "datetime", wraps=datetime)
def check(clock):
    clock.now.return_value = datetime(2026, 12, 23)
    alerts = check_fixtures()
    args = ["pty ltd"]
    invoke(args, [], 6)
    invoke(args + ["--offset", "1"], [], 6)
    invoke(args, alerts, 6, final=cli.BASE + "?page=2")
    invoke(args, alerts, 0, final=cli.BASE + "/")
    data = invoke(args, alerts, 0)
    assert data["meta"]["total"] == 2 and data["meta"]["complete"]
    assert data["meta"]["latest_data"] == "2024-07-05"
    assert data["meta"]["possibly_stale"] and "not exhaustive" in data["meta"]["notice"]
    assert "Moneysmart website" in data["meta"]["credit"]
    first = invoke(args + ["--limit", "1"], alerts, 0)
    assert first["meta"]["next_offset"] == 1 and not first["meta"]["complete"]
    more = invoke(args + ["--limit", "1", "--offset", "1"], alerts, 0)
    assert more["meta"]["next_offset"] is None and not more["meta"]["complete"]
    assert first["results"] + more["results"] == data["results"]
    assert invoke(["alaragroup.au"], alerts, 0)["results"][0]["matched_fields"] == ["website"]
    assert invoke(["unknown-xyz"], alerts, 2)["meta"]["total"] == 0
    invoke(args + ["--offset", "2"], alerts, 2)
    invoke([" "], None, 2)
    invoke(args + ["--offset", "-1"], None, 2)
    invoke(args + ["--limit", "51"], None, 2)
    for broken in ([None], {"results": alerts, "next": "page2"}, [dict(name="changed")]):
        invoke(args, broken, 6)
    for extra in (None, {}, alerts[0]):
        partial = invoke(args, alerts + [extra], 0)
        assert partial["results"] == data["results"]
        assert partial["meta"]["skipped_count"] == 1 and not partial["meta"]["complete"]
        assert partial["meta"]["skipped"][0]["index"] == len(alerts)
    for change in (dict(nameMandatory=""), dict(investorAlertCategoryMandatory="new"), dict(websites="bad"),
                   dict(dateUpdated="2039-12-03"), dict(dateAdded="2024-11-18"), dict(otherInformationAliases=[1])):
        damaged = [dict(alerts[0], **change)] + alerts[1:]
        meta = invoke(args, damaged, 0)["meta"]
        assert meta["partial"] and meta["skipped"][0]["alert_id"] == 64
        assert meta["skipped"][0]["listed_name"] == change.get("nameMandatory", alerts[0]["nameMandatory"])
        assert invoke(["aram"], damaged, 6)["meta"]["skipped"] == meta["skipped"]
    registered = dict(alerts[3], realCompany=[{"realCompanyName": "Hāwke’s Bay Group"}, {"realCompanyName": ""}])
    result, = invoke(["Hawkes-Bay"], [registered], 0)["results"]
    assert result["matched_fields"] == ["impersonated_business"]
    assert result["impersonated_businesses"] == ["Hāwke’s Bay Group"]
    assert result["alert_url"] == cli.PAGE + "#!impersonation-of-mercer-australia-pty-ltd-2000"
    assert invoke(["“app–mercer.com”"], alerts, 0)["results"][0]["matched_fields"] == ["website"]
    invoke(["appmercer.com"], alerts, 2)
    # A trailing dash in a website fragment is significant, even in a short search.
    sites = [dict(alerts[0], websites=["happy.example"]), alerts[3]]
    for query in ("app-", "app–"):
        hit, = invoke([query], sites, 0)["results"]
        assert hit["alert_id"] == 2000 and hit["matched_fields"] == ["website"]
    literal = dict(alerts[0], websites=["example.test/?x=1&copy=2"])
    assert invoke(["1&co"], [literal], 0)["results"][0]["matched_fields"] == ["website"]
    unnamed = dict(registered, realCompany=None)
    assert invoke(["Mercer"], [unnamed], 0)["results"][0]["impersonated_businesses"] == []
    corrupt = dict(registered, realCompany=[{"realCompanyName": "Bad\u0000Name"}])
    assert invoke(["Mercer"], [corrupt], 6)["meta"]["skipped_count"] == 1
    invoke(["Hawkes Bay"], [dict(registered, investorAlertCategoryMandatory="Unlicensed")], 2)
    damaged = [dict(registered, realCompany=[None]), registered]
    assert invoke(["Hawkes Bay"], damaged, 0)["results"] == [result]
    reply = json.dumps(damaged).encode(), "application/json", cli.BASE
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["Hawkes Bay"]) == 0
    assert "Skipped 1" in out.getvalue() and result["alert_url"] in out.getvalue()
    assert "Hāwke’s Bay Group" in out.getvalue() and "unconnected to the imposter" in out.getvalue()
    # The page sorts on the raw date even when it displays Pre 2023.
    tied = [dict(alerts[0], dateUpdated="2020-09-04"), dict(alerts[1], nameMandatory="Sample AM")]
    assert [r["alert_id"] for r in invoke(["am"], tied, 0)["results"]] == [64, 1250]
    older = dict(tied[1], dateUpdated="2019-01-01", dateAdded="2019-01-01")
    assert invoke(["am"], [older, tied[0]], 0)["results"][0]["alert_id"] == 64
    invoke(args, cli.nzfetch.Blocked("blocked"), 4)
    invoke(args, cli.nzfetch.FetchError("timeout"), 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert invoke(args, limited, 4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hāwke’s Bay 2026–27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check()
        report["checks"].extend(["au-investor-alerts", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
