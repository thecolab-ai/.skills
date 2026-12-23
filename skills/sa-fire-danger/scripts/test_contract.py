#!/usr/bin/env python3
"""Build a synthetic statewide product from a trimmed CFS district."""
import io
import json
from contextlib import redirect_stdout
from copy import deepcopy
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from smoke_test import NOW, SAMPLE, cli, datetime, fixture_checks
from contract_test import audit_skill


def expand():
    tree = cli.ET.fromstring(SAMPLE)
    forecast = tree.find("forecast")
    area = forecast.find("area")
    for offset in range(2, 5):
        period = deepcopy(area.find("forecast-period"))
        period.set("index", str(offset + 1))
        for key in ("start-time-local", "end-time-local", "start-time-utc", "end-time-utc"):
            period.set(key, (cli.timestamp(period.get(key)) + timedelta(days=offset)).isoformat())
        area.append(period)
    for i in range(2, 16):
        copy = deepcopy(area)
        copy.set("description", f"Test {i}")
        copy.set("districtID", str(i))
        forecast.append(copy)
    return cli.ET.tostring(tree, encoding="unicode")


def check(code, *args, xml=None, failure=None):
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), patch.object(
            cli.nzfetch, "fetch_text", return_value=xml, side_effect=failure):
        clock.now.return_value = NOW
        assert cli.main([*args, "--json"]) == code
    result = json.loads(out.getvalue())
    assert result["meta"]["source_url"] == cli.SOURCE and result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and not result["results"]
    return result


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixture_checks()
    xml = expand()
    assert check(0, xml=xml)["meta"]["returned"] == 15
    match = check(0, "--district", "adelaide metropolitan", "--date", "2026-12-24", xml=xml)
    assert match["results"][0]["fire_danger"] == "No Rating" and match["meta"]["feed_total"] == 75
    assert check(0, xml=xml.replace(">false<", ">true<", 1))["results"][0]["total_fire_ban"] is True
    check(2, "--district", "unknown", xml=xml)
    check(2, "--date", "2026-12-31", xml=xml)
    check(2, "--date", "2026-02-29", xml=xml)
    for bad in ("", SAMPLE, xml[:-15], xml.replace("fire_ban", "flag"), xml.replace("false", "0"),
                xml.replace("16:29:07", "23:59:07"), xml.replace("23T16:", "20T16:"),
                xml.replace("13:30:00Z", "12:30:00Z"), xml.replace('index="2"', 'index="1"'),
                xml.replace(">true<", ">false<"), xml.replace("</product>", '<link rel="next"/></product>')):
        check(6, xml=bad)
    check(4, failure=cli.nzfetch.Blocked("403"))
    check(5, failure=cli.nzfetch.FetchError("timeout"))
    assert check(4, failure=cli.nzfetch.RateLimited("429", retry_after="120"))["error"]["retry_after"] == "120"
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
